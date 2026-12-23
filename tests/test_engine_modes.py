"""End-to-end mocked tests for all 4 WebSwarm search modes + Web-Probing + Scout Experience."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeLLMClient, make_fake_toolkit
from webswarm.config import WebSwarmConfig
from webswarm.engine.orchestrator import WebSwarmEngine
from webswarm.llm.client import LLMResponse, ToolCallSpec
from webswarm.models import NodeStatus, SearchMode, TopologyType
from webswarm.persistence import RunStore


@pytest.mark.asyncio
async def test_deep_mode_searcher_verifier_reject_and_pass(tmp_path: Path) -> None:
    """Reproduces paper Figure 4 flow: Searcher misses -> finds candidate -> Verifier rejects -> pivots -> Verifier passes."""
    deep_turn = 0
    root_turn = 0

    def handler(role, messages, tools):
        nonlocal deep_turn, root_turn
        if role == "root":
            root_turn += 1
            if root_turn == 1:
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(
                            id="r1",
                            name="solve_subtask",
                            arguments={"task": "Identify the hidden 1910s photography studio partner", "verb": "deep"},
                        )
                    ]
                )
            return LLMResponse(
                tool_calls=[ToolCallSpec(id="r2", name="submit_answer", arguments={"answer": "Walter Allen"})]
            )

        if role == "deep":
            deep_turn += 1
            if deep_turn == 1:
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(
                            id="d1",
                            name="dispatch_searcher",
                            arguments={"strategy_label": "Clue path 1", "task": "Search initials G.F.P. 1910s"},
                        )
                    ]
                )
            if deep_turn == 2:
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(
                            id="d2",
                            name="dispatch_searcher",
                            arguments={"strategy_label": "Clue path 2", "task": "Search photography studio partnership Seattle 1916"},
                        )
                    ]
                )
            if deep_turn == 3:
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(
                            id="d3",
                            name="dispatch_verifier",
                            arguments={"candidate": "Walter Allen", "constraints_to_check": "All 1900-1920 constraints"},
                        )
                    ]
                )
            return LLMResponse(
                tool_calls=[
                    ToolCallSpec(
                        id="d4",
                        name="finish_deep",
                        arguments={"answer": "Walter Allen", "confidence": "high", "gaps": []},
                    )
                ]
            )

        if role == "verifier":
            # Verifier uses search once, then returns PASS
            if len(messages) == 2:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="v1", name="search", arguments={"query": "Walter Allen Frank Perkins Seattle"})]
                )
            return LLMResponse(content="VERDICT: PASS\nAll constraints confirmed.")

        # atom searcher
        user_msg = messages[1]["content"]
        if len(messages) == 2:
            return LLMResponse(
                tool_calls=[ToolCallSpec(id="a1", name="search", arguments={"query": user_msg[:40]})]
            )
        if "G.F.P." in user_msg:
            return LLMResponse(content="Unknown. CONFIDENCE: low")
        return LLMResponse(content="Candidate found: Walter Allen (partner of Frank Perkins).")

    cfg = WebSwarmConfig(runs_dir=tmp_path)
    engine = WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap = await engine.run("Who was the former partner in the 1910s Seattle studio?")

    assert snap.status == NodeStatus.COMPLETED
    assert snap.final_answer == "Walter Allen"
    modes = [n.mode for n in snap.nodes.values()]
    assert SearchMode.DEEP in modes
    assert modes.count(SearchMode.ATOM) == 3  # 2 searchers + 1 verifier
    assert snap.metrics.search_calls == 3


@pytest.mark.asyncio
async def test_wide_nested_entity_collect_probing_and_scout_experience(tmp_path: Path) -> None:
    """Reproduces paper Figure 2 & 7: Wide -> Web-Probing -> Round 1 entity_collect (3 paths + verify) -> Round 2 Scout (2) -> Experience -> Sibling (2) -> Table."""
    root_turn = 0
    wide_round = 0
    injected_experiences: list[str] = []

    def handler(role, messages, tools):
        nonlocal root_turn, wide_round
        if role == "root":
            root_turn += 1
            if root_turn == 1:
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(
                            id="r1",
                            name="solve_subtask",
                            arguments={"task": "Build transfer table for Amr Zaki", "verb": "wide"},
                        )
                    ]
                )
            return LLMResponse(
                tool_calls=[
                    ToolCallSpec(
                        id="r2",
                        name="submit_answer",
                        arguments={"answer": "| Club | Type |\n|---|---|\n| Wigan | Loan |\n| Hull | Loan |"},
                    )
                ]
            )

        if role == "probing":
            if len(messages) == 2:
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="p1", name="search", arguments={"query": "Amr Zaki transfer history"})]
                )
            return LLMResponse(
                content=(
                    "## Topology\ndistributed\n"
                    "## Organization Dimension\nclub transfer event\n"
                    "## Evidence\nTransfer dates are scattered across club pages.\n"
                    "## Key Source Pattern\n- https://transfermarkt.com/amr-zaki - overview"
                )
            )

        if role == "wide":
            sys_txt = messages[0]["content"]
            if "structured evidence aggregator" in sys_txt:
                return LLMResponse(content="| Club | Type |\n|---|---|\n| Wigan | Loan |\n| Hull | Loan |")
            wide_round += 1
            if wide_round == 1:
                return LLMResponse(
                    content=json.dumps(
                        {
                            "action": "delegate",
                            "reasoning": "Need to enumerate transfer events first.",
                            "homogeneous": False,
                            "subtasks": [
                                {"label": "Collect transfers", "mode": "entity_collect", "task": "List all Amr Zaki club transfers"}
                            ],
                        }
                    )
                )
            if wide_round == 2:
                return LLMResponse(
                    content=json.dumps(
                        {
                            "action": "delegate",
                            "reasoning": "Fan out 4 homogeneous atom tasks per club.",
                            "homogeneous": True,
                            "subtasks": [
                                {"label": "Wigan", "mode": "atom", "task": "Get Amr Zaki transfer details for Wigan"},
                                {"label": "Hull", "mode": "atom", "task": "Get Amr Zaki transfer details for Hull"},
                                {"label": "Zamalek", "mode": "atom", "task": "Get Amr Zaki transfer details for Zamalek"},
                                {"label": "ENPPI", "mode": "atom", "task": "Get Amr Zaki transfer details for ENPPI"},
                            ],
                        }
                    )
                )
            return LLMResponse(content=json.dumps({"action": "finalize", "reasoning": "All transfers collected."}))

        if role == "entity_collect":
            sys_txt = messages[0]["content"]
            if "recall planner" in sys_txt:
                return LLMResponse(
                    content=json.dumps(
                        {
                            "paths": [
                                {"label": "Transfermarkt", "task": "Recall Amr Zaki clubs from Transfermarkt"},
                                {"label": "Wikipedia", "task": "Recall Amr Zaki clubs from Wikipedia"},
                                {"label": "Soccerway", "task": "Recall Amr Zaki clubs from Soccerway"},
                            ]
                        }
                    )
                )
            return LLMResponse(
                content=json.dumps(
                    {
                        "high_confidence": ["Wigan", "Hull", "Zamalek"],
                        "low_confidence": [
                            {"entity": "ENPPI", "reason": "single source", "verify_task": "Verify Amr Zaki played for ENPPI"}
                        ],
                        "notes": "Merged 3 recall paths.",
                    }
                )
            )

        if role == "experience":
            # Verify all 5 Figure 10 fields were supplied
            user_txt = messages[1]["content"]
            assert "ROOT_TASK:" in user_txt
            assert "WIDE_TASK:" in user_txt
            assert "SCOUT_TASKS:" in user_txt
            assert "REMAINING_TASKS:" in user_txt
            assert "SCOUT_TRACES:" in user_txt
            return LLMResponse(content="Query Transfermarkt player transfer page first for exact contract dates.")

        if role == "verifier":
            return LLMResponse(content="VERDICT: PASS\nENPPI confirmed.")

        # atom worker
        user_txt = messages[1]["content"]
        if "Sibling Scout Experience" in user_txt:
            injected_experiences.append(user_txt)
        if len(messages) == 2:
            return LLMResponse(
                tool_calls=[ToolCallSpec(id="at1", name="search", arguments={"query": user_txt[:40]})]
            )
        return LLMResponse(content="Club transfer details retrieved.")

    cfg = WebSwarmConfig(runs_dir=tmp_path)
    engine = WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=RunStore(tmp_path))
    snap = await engine.run("Compile Amr Zaki's transfer history table.")

    assert snap.status == NodeStatus.COMPLETED
    wide_nodes = [n for n in snap.nodes.values() if n.mode == SearchMode.WIDE]
    assert len(wide_nodes) == 1
    assert wide_nodes[0].web_structure_hint is not None
    assert wide_nodes[0].web_structure_hint.topology == TopologyType.DISTRIBUTED
    assert wide_nodes[0].extracted_experience == "Query Transfermarkt player transfer page first for exact contract dates."

    # 2 scouts + 2 experience-injected siblings
    scouts = [n for n in snap.nodes.values() if n.is_scout]
    assert len(scouts) == 2
    assert len(set(injected_experiences)) == 2
    assert sum(1 for n in snap.nodes.values() if n.injected_experience) == 2
    assert any(n.mode == SearchMode.ENTITY_COLLECT for n in snap.nodes.values())
