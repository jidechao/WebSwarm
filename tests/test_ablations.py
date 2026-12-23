"""Tests for paper Section 4.3 ablations and routing-error / Scout circuit-breaker recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeLLMClient, make_fake_toolkit
from webswarm.config import WebSwarmConfig
from webswarm.engine.orchestrator import WebSwarmEngine
from webswarm.llm.client import LLMResponse, ToolCallSpec
from webswarm.models import AblationConfig, NodeStatus, SearchMode
from webswarm.persistence import RunStore


@pytest.mark.asyncio
async def test_ablation_disable_probing_and_experience(tmp_path: Path) -> None:
    """When enable_web_probing=False and enable_experience=False, neither probing nor experience LLM roles run."""
    roles_called: list[str] = []
    root_turn = 0
    wide_round = 0

    def handler(role, messages, tools):
        nonlocal root_turn, wide_round
        roles_called.append(role)
        if role == "root":
            root_turn += 1
            if root_turn == 1:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r1", name="solve_subtask", arguments={"task": "Wide table", "verb": "wide"})]
                )
            return LLMResponse(tool_calls=[ToolCallSpec(id="r2", name="submit_answer", arguments={"answer": "Done"})])
        if role == "wide":
            if "aggregator" in messages[0]["content"].lower():
                return LLMResponse(content="Aggregated table")
            wide_round += 1
            if wide_round == 1:
                return LLMResponse(
                    content=json.dumps(
                        {
                            "action": "delegate",
                            "homogeneous": True,
                            "subtasks": [
                                {"label": f"Item {i}", "mode": "atom", "task": f"Fetch item {i}"} for i in range(4)
                            ],
                        }
                    )
                )
            return LLMResponse(content=json.dumps({"action": "finalize"}))
        return LLMResponse(content="Item answer")

    cfg = WebSwarmConfig(
        runs_dir=tmp_path,
        ablations=AblationConfig(enable_web_probing=False, enable_experience=False),
    )
    engine = WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap = await engine.run("Test ablations")

    assert snap.status == NodeStatus.COMPLETED
    assert "probing" not in roles_called
    assert "experience" not in roles_called
    assert all(not n.is_scout for n in snap.nodes.values())


@pytest.mark.asyncio
async def test_ablation_no_recursive_and_force_mode_non_atom_only(tmp_path: Path) -> None:
    """Verify w/o recursive flattens depth>=1 to atom, and All-to-wide converts non-atom without recursing leaf atoms."""
    # 1) w/o recursive
    root_turn = 0

    def handler_no_rec(role, messages, tools):
        nonlocal root_turn
        if role == "root":
            root_turn += 1
            if root_turn == 1:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r1", name="solve_subtask", arguments={"task": "Complex wide", "verb": "wide"})]
                )
            return LLMResponse(tool_calls=[ToolCallSpec(id="r2", name="submit_answer", arguments={"answer": "Flat answer"})])
        return LLMResponse(content="Direct atom result")

    cfg_no_rec = WebSwarmConfig(runs_dir=tmp_path, ablations=AblationConfig(enable_recursive=False))
    engine1 = WebSwarmEngine(cfg_no_rec, llm=FakeLLMClient(handler_no_rec), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap1 = await engine1.run("Test no recursive")
    assert snap1.metrics.max_depth_reached == 1
    non_root = [n for n in snap1.nodes.values() if n.mode != SearchMode.ROOT]
    assert all(n.mode == SearchMode.ATOM for n in non_root)

    # 2) All-to-wide: Root asks for `deep`, coerced to `wide`, but `wide`'s `atom` children stay `atom` (no infinite loop!)
    root_turn2 = 0
    wide_round2 = 0

    def handler_force_wide(role, messages, tools):
        nonlocal root_turn2, wide_round2
        if role == "root":
            root_turn2 += 1
            if root_turn2 == 1:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r1", name="solve_subtask", arguments={"task": "Hidden entity", "verb": "deep"})]
                )
            return LLMResponse(tool_calls=[ToolCallSpec(id="r2", name="submit_answer", arguments={"answer": "Coerced ok"})])
        if role == "wide":
            if "aggregator" in messages[0]["content"].lower():
                return LLMResponse(content="Wide agg")
            wide_round2 += 1
            if wide_round2 == 1:
                return LLMResponse(
                    content=json.dumps(
                        {"action": "delegate", "homogeneous": False, "subtasks": [{"label": "Leaf", "mode": "atom", "task": "Leaf lookup"}]}
                    )
                )
            return LLMResponse(content=json.dumps({"action": "finalize"}))
        return LLMResponse(content="Leaf ok")

    cfg_fw = WebSwarmConfig(
        runs_dir=tmp_path,
        ablations=AblationConfig(enable_web_probing=False, enable_experience=False, force_mode=SearchMode.WIDE),
    )
    engine2 = WebSwarmEngine(cfg_fw, llm=FakeLLMClient(handler_force_wide), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap2 = await engine2.run("Test force wide")
    assert snap2.status == NodeStatus.COMPLETED
    modes = [n.mode for n in snap2.nodes.values()]
    assert SearchMode.WIDE in modes
    assert SearchMode.DEEP not in modes
    assert SearchMode.ATOM in modes


@pytest.mark.asyncio
async def test_scout_circuit_breaker_and_routing_recovery(tmp_path: Path) -> None:
    """When both scouts fail/low-confidence, remaining siblings are halted and wide aborts back to Root with fallback=deep."""
    root_turn = 0
    wide_round = 0
    atom_calls = 0

    def handler(role, messages, tools):
        nonlocal root_turn, wide_round, atom_calls
        if role == "root":
            root_turn += 1
            if root_turn == 1:
                # Root mistakenly routes to wide first
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r1", name="solve_subtask", arguments={"task": "Table for mystery player", "verb": "wide"})]
                )
            if root_turn == 2:
                # Verify ROUTING_HINT was delivered to Root!
                assert "ROUTING_HINT" in messages[-1]["content"]
                assert "deep" in messages[-1]["content"]
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r2", name="solve_subtask", arguments={"task": "Identify mystery player", "verb": "deep"})]
                )
            return LLMResponse(tool_calls=[ToolCallSpec(id="r3", name="submit_answer", arguments={"answer": "Recovered via deep!"})])

        if role == "wide":
            wide_round += 1
            if wide_round == 1:
                return LLMResponse(
                    content=json.dumps(
                        {
                            "action": "delegate",
                            "homogeneous": True,
                            "subtasks": [{"label": f"S{i}", "mode": "atom", "task": f"Row {i}"} for i in range(6)],
                        }
                    )
                )
            # Round 2 sees Scout Circuit-Breaker warning and aborts routing back to deep
            assert "Scout Circuit-Breaker Warning" in messages[1]["content"]
            return LLMResponse(
                content=json.dumps(
                    {
                        "action": "abort_routing",
                        "reasoning": "Player identity is still unknown.",
                        "suggested_fallback_mode": "deep",
                        "gaps": ["Unknown anchor entity"],
                    }
                )
            )

        if role == "deep":
            return LLMResponse(
                tool_calls=[
                    ToolCallSpec(id="d1", name="finish_deep", arguments={"answer": "Amr Zaki", "confidence": "high"})
                ]
            )

        # Scout atoms return low confidence
        atom_calls += 1
        return LLMResponse(content="Cannot find entity. CONFIDENCE: low\nGAPS: Entity unnamed")

    cfg = WebSwarmConfig(
        runs_dir=tmp_path,
        ablations=AblationConfig(enable_web_probing=False, enable_experience=True),
    )
    engine = WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap = await engine.run("Mystery player table")

    assert snap.status == NodeStatus.COMPLETED
    assert snap.final_answer == "Recovered via deep!"
    # Crucial: only 2 scouts ran, the other 4 siblings were halted by the circuit breaker!
    assert atom_calls == 2


@pytest.mark.asyncio
async def test_budget_exhausted_short_circuits_wide_and_root(tmp_path: Path) -> None:
    """Once max_tool_calls is exhausted, Wide skips extra rounds and Root goes straight to submit_answer."""
    root_subtask_calls = 0
    wide_planner_calls = 0

    def handler(role, messages, tools):
        nonlocal root_subtask_calls, wide_planner_calls
        if role == "root":
            # If only submit_answer tool is provided (budget short-circuit), submit immediately
            tool_names = [t["function"]["name"] for t in (tools or [])]
            if tool_names == ["submit_answer"]:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="rs", name="submit_answer", arguments={"answer": "Short-circuited final table"})]
                )
            root_subtask_calls += 1
            return LLMResponse(
                tool_calls=[ToolCallSpec(id=f"r{root_subtask_calls}", name="solve_subtask", arguments={"task": "Wide table", "verb": "wide"})]
            )

        if role == "wide":
            if "aggregator" in messages[0]["content"].lower():
                return LLMResponse(content="Partial aggregated table")
            wide_planner_calls += 1
            return LLMResponse(
                content=json.dumps(
                    {
                        "action": "delegate",
                        "homogeneous": False,
                        "subtasks": [
                            {"label": "Child 1", "mode": "atom", "task": "Search item 1"},
                            {"label": "Child 2", "mode": "atom", "task": "Search item 2"},
                        ],
                    }
                )
            )

        # atom consumes 1 search call each (budget=2 gets exhausted on Round 1)
        if len(messages) == 2:
            return LLMResponse(tool_calls=[ToolCallSpec(id="a1", name="search", arguments={"query": "item"})])
        return LLMResponse(content="Item result. CONFIDENCE: low")

    cfg = WebSwarmConfig(
        runs_dir=tmp_path,
        ablations=AblationConfig(enable_web_probing=False, enable_experience=False),
    )
    cfg.guardrails.max_tool_calls = 2
    engine = WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap = await engine.run("Budget short-circuit test")

    assert snap.status == NodeStatus.COMPLETED
    assert snap.final_answer == "Short-circuited final table"
    # Wide did NOT run a 2nd planning round after budget exhausted
    assert wide_planner_calls == 1
    # Root did NOT spawn a 2nd subtask after budget exhausted
    assert root_subtask_calls == 1

