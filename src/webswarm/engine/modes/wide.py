"""`wide` search mode: Web-Probing + multi-round progressive loop + Scout experience transfer + aggregation."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from typing import Any, Literal

from webswarm.engine.budget import ExecutionContext
from webswarm.engine.experience import extract_sibling_experience
from webswarm.engine.probing import run_web_probing
from webswarm.models import (
    DelegationSpec,
    NodeResult,
    NodeStatus,
    SearchMode,
    TrajectoryStep,
    WebStructureHint,
)
from webswarm.prompts.templates import WIDE_AGGREGATOR_PROMPT, WIDE_ROUND_PLANNER_PROMPT

_META_RE = re.compile(r"<!--\s*WEBSWARM_META:\s*(\{.*?\})\s*-->", re.DOTALL)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}


def _parse_mode(raw: str) -> SearchMode:
    val = (raw or "atom").strip().lower()
    for m in (SearchMode.ATOM, SearchMode.DEEP, SearchMode.WIDE, SearchMode.ENTITY_COLLECT):
        if m.value == val:
            return m
    return SearchMode.ATOM


async def run_wide_node(
    ctx: ExecutionContext,
    node_id: str,
    task: str,
    depth: int,
    inherited_experience: str | None = None,
) -> NodeResult:
    """Progressive `while not Ready(q_v, R_v)` loop with Web-Probing and Scout Experience Transfer."""
    assert ctx.delegate is not None
    today = date.today().isoformat()
    node = ctx.nodes.get(node_id)
    prompt_tokens = 0
    completion_tokens = 0
    trajectory: list[TrajectoryStep] = []
    all_child_results: list[NodeResult] = []
    sources: list[str] = []

    # 1. Lightweight Web-Probing (Section 3.3, Eq. 5) when enabled
    hint: WebStructureHint | None = None
    if ctx.config.ablations.enable_web_probing:
        if node is not None:
            node.status = NodeStatus.PROBING
        await ctx.bus.emit("node_probing", {"task": task}, node_id=node_id)
        hint = await run_web_probing(ctx, node_id, task)
        if node is not None:
            node.web_structure_hint = hint
            node.status = NodeStatus.RUNNING
        await ctx.bus.emit(
            "node_probed",
            {
                "topology": hint.topology.value,
                "organization_dimension": hint.organization_dimension,
                "hub_sources": hint.hub_sources,
                "gaps": hint.gaps,
                "raw_report": hint.raw_report[:1200],
            },
            node_id=node_id,
        )

    # 2. Multi-round progressive loop: while not Ready(q_v, R_v)
    can_nest = ctx.config.ablations.enable_recursive and (depth + 1 < ctx.config.guardrails.max_depth)
    allowed_modes = "atom, deep, wide, entity_collect" if can_nest else "atom"
    max_rounds = ctx.config.guardrails.max_wide_rounds
    max_children = ctx.config.guardrails.max_wide_children
    scout_count = max(1, ctx.config.guardrails.scout_count)

    circuit_breaker_note = ""
    for round_idx in range(1, max_rounds + 1):
        ctx.budget.check_cancelled()
        # Short-circuit: if global web tool budget is already exhausted, stop expanding and aggregate.
        if ctx.budget.is_exhausted and all_child_results:
            await ctx.bus.emit(
                "budget_short_circuit",
                {"scope": "wide", "round": round_idx, "tool_calls": ctx.budget.total_tool_calls},
                node_id=node_id,
            )
            break
        rv_summary = (
            "\n\n".join(
                f"### Child {i} [{r.mode.value} | confidence={r.confidence}]\n"
                f"Task: {r.task}\nResult:\n{r.answer[:2500]}"
                for i, r in enumerate(all_child_results, 1)
            )
            if all_child_results
            else "(None yet — Round 1)"
        )
        hint_block = (
            f"Topology: {hint.topology.value}\n{hint.raw_report}"
            if hint is not None
            else "(Web-Probing disabled)"
        )

        planner_user = (
            f"Wide Local Objective:\n{task}\n\n"
            f"Web-Structure Hint:\n{hint_block}\n\n"
            f"Current Round: {round_idx}/{max_rounds} | Depth: {depth}\n"
            f"Collected Child Results R_v ({len(all_child_results)} items):\n{rv_summary}"
            + (f"\n\n[Scout Circuit-Breaker Warning]: {circuit_breaker_note}" if circuit_breaker_note else "")
        )
        circuit_breaker_note = ""

        plan_resp = await ctx.llm.complete(
            [
                {
                    "role": "system",
                    "content": WIDE_ROUND_PLANNER_PROMPT.format(
                        current_date=today,
                        max_children=max_children,
                        allowed_modes=allowed_modes,
                    ),
                },
                {"role": "user", "content": planner_user},
            ],
            role="wide",
            temperature=0.3,
        )
        prompt_tokens += plan_resp.prompt_tokens
        completion_tokens += plan_resp.completion_tokens
        plan = _extract_json(plan_resp.content)
        action = str(plan.get("action", "finalize")).strip().lower()

        trajectory.append(
            TrajectoryStep(
                step=round_idx,
                role="assistant",
                thought=plan_resp.reasoning_content or str(plan.get("reasoning", "")),
                action=f"wide_round_{action}",
                action_input={
                    "homogeneous": bool(plan.get("homogeneous", False)),
                    "num_subtasks": len(plan.get("subtasks") or []),
                },
                observation=str(plan.get("reasoning", ""))[:400],
            )
        )

        # Routing error recovery: abort early before wasting fan-out budget
        if action == "abort_routing":
            raw_fb = plan.get("suggested_fallback_mode")
            fb_mode = _parse_mode(str(raw_fb)) if raw_fb else SearchMode.DEEP
            gaps = [str(g) for g in (plan.get("gaps") or []) if g] or [
                str(plan.get("reasoning", "Anchor entity unresolved before wide fan-out."))
            ]
            return NodeResult(
                node_id=node_id,
                mode=SearchMode.WIDE,
                task=task,
                answer=(
                    f"Aborted wide expansion early because prerequisite resolution is needed first: "
                    f"{plan.get('reasoning', '')}"
                ),
                confidence="low",
                gaps=gaps,
                suggested_fallback_mode=fb_mode,
                sources=sources,
                trajectory=trajectory,
                tool_calls=sum(r.tool_calls for r in all_child_results),
                prompt_tokens=prompt_tokens + sum(r.prompt_tokens for r in all_child_results),
                completion_tokens=completion_tokens + sum(r.completion_tokens for r in all_child_results),
            )

        if action == "finalize" or not (plan.get("subtasks") or []):
            break

        raw_subtasks = (plan.get("subtasks") or [])[:max_children]
        specs: list[DelegationSpec] = []
        for idx, item in enumerate(raw_subtasks, 1):
            if not isinstance(item, dict) or not item.get("task"):
                continue
            mode = _parse_mode(str(item.get("mode", "atom")))
            if not can_nest:
                mode = SearchMode.ATOM
            specs.append(
                DelegationSpec(
                    task=str(item["task"]),
                    mode=mode,
                    label=str(item.get("label", f"Subtask {idx}"))[:48],
                )
            )

        if not specs:
            break

        homogeneous = bool(plan.get("homogeneous", False))
        # Algorithm 1 ScoutExperience: run small scout subset when homogeneous & len > scout_count
        use_scout = (
            ctx.config.ablations.enable_experience
            and homogeneous
            and len(specs) > scout_count
        )

        if use_scout:
            scouts = specs[:scout_count]
            remaining = specs[scout_count:]
            for s in scouts:
                s.is_scout = True

            scout_results = list(
                await asyncio.gather(
                    *(ctx.delegate(node_id, s, depth + 1, inherited_experience) for s in scouts)
                )
            )
            all_child_results.extend(scout_results)
            for r in scout_results:
                for u in r.sources:
                    if u not in sources:
                        sources.append(u)

            # Scout failure circuit-breaker: halt remaining fan-out if ALL scouts failed/low-confidence
            all_scouts_bad = all(
                (r.error is not None) or (r.confidence == "low") for r in scout_results
            )
            if all_scouts_bad:
                circuit_breaker_note = (
                    f"All {len(scout_results)} scout nodes failed or returned low confidence. "
                    f"Remaining {len(remaining)} sibling tasks were halted to avoid wasted fan-out. "
                    "Revise decomposition or abort_routing if the premise is unresolved."
                )
                await ctx.bus.emit(
                    "scout_circuit_breaker",
                    {"scouts": len(scout_results), "halted_siblings": len(remaining)},
                    node_id=node_id,
                )
                continue

            # Short-circuit if scouts already exhausted global web tool budget
            if ctx.budget.is_exhausted:
                await ctx.bus.emit(
                    "budget_short_circuit",
                    {"scope": "wide_post_scout", "halted_siblings": len(remaining)},
                    node_id=node_id,
                )
                break

            # Extract transferable process-level experience (Figure 10)
            extracted_exp = await extract_sibling_experience(ctx, task, scout_results, remaining)
            if extracted_exp:
                if node is not None:
                    node.extracted_experience = extracted_exp
                await ctx.bus.emit(
                    "experience_extracted",
                    {
                        "experience": extracted_exp,
                        "scout_count": len(scouts),
                        "sibling_count": len(remaining),
                    },
                    node_id=node_id,
                )

            sibling_exp = extracted_exp or inherited_experience
            sibling_results = list(
                await asyncio.gather(
                    *(ctx.delegate(node_id, s, depth + 1, sibling_exp) for s in remaining)
                )
            )
            all_child_results.extend(sibling_results)
            for r in sibling_results:
                for u in r.sources:
                    if u not in sources:
                        sources.append(u)
        else:
            batch_results = list(
                await asyncio.gather(
                    *(ctx.delegate(node_id, s, depth + 1, inherited_experience) for s in specs)
                )
            )
            all_child_results.extend(batch_results)
            for r in batch_results:
                for u in r.sources:
                    if u not in sources:
                        sources.append(u)

    # 3. Aggregate all collected child results R_v (Eq. 4)
    if not all_child_results:
        return NodeResult(
            node_id=node_id,
            mode=SearchMode.WIDE,
            task=task,
            answer="No child evidence collected for wide task.",
            confidence="low",
            gaps=["Wide node produced no child results."],
            sources=sources,
            trajectory=trajectory,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    evidence_text = "\n\n".join(
        f"### Evidence {i} ({r.mode.value} | confidence={r.confidence})\n"
        f"Subtask: {r.task}\n{r.answer}"
        for i, r in enumerate(all_child_results, 1)
    )
    agg_resp = await ctx.llm.complete(
        [
            {"role": "system", "content": WIDE_AGGREGATOR_PROMPT},
            {
                "role": "user",
                "content": f"Wide Objective:\n{task}\n\nCollected Child Results:\n{evidence_text}",
            },
        ],
        role="wide",
        temperature=0.2,
    )
    prompt_tokens += agg_resp.prompt_tokens
    completion_tokens += agg_resp.completion_tokens

    raw_answer = agg_resp.content.strip()
    confidence: Literal["high", "medium", "low"] = "high"
    gaps: list[str] = []
    meta_match = _META_RE.search(raw_answer)
    if meta_match:
        try:
            meta = json.loads(meta_match.group(1))
            c = str(meta.get("confidence", "high")).lower()
            if c in ("high", "medium", "low"):
                confidence = c  # type: ignore[assignment]
            gaps = [str(g) for g in (meta.get("gaps") or []) if g]
        except json.JSONDecodeError:
            pass
        raw_answer = _META_RE.sub("", raw_answer).strip()

    return NodeResult(
        node_id=node_id,
        mode=SearchMode.WIDE,
        task=task,
        answer=raw_answer,
        confidence=confidence,
        gaps=gaps,
        sources=sources,
        trajectory=trajectory,
        tool_calls=sum(r.tool_calls for r in all_child_results),
        prompt_tokens=prompt_tokens + sum(r.prompt_tokens for r in all_child_results),
        completion_tokens=completion_tokens + sum(r.completion_tokens for r in all_child_results),
    )
