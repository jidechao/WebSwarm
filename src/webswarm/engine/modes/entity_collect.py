"""`entity_collect` search mode: multi-path recall (default 3) + merge/dedup + low-confidence verification."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from typing import Any

from webswarm.engine.budget import ExecutionContext
from webswarm.models import DelegationSpec, NodeResult, SearchMode, TrajectoryStep
from webswarm.prompts.templates import (
    ENTITY_COLLECT_MERGER_PROMPT,
    ENTITY_COLLECT_PLANNER_PROMPT,
)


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


async def run_entity_collect_node(
    ctx: ExecutionContext,
    node_id: str,
    task: str,
    depth: int,
) -> NodeResult:
    """Concurrently dispatch N complementary recall atom paths, merge/dedup, and verify low-confidence items."""
    assert ctx.delegate is not None
    num_paths = max(1, ctx.config.guardrails.entity_collect_paths)
    today = date.today().isoformat()
    prompt_tokens = 0
    completion_tokens = 0
    trajectory: list[TrajectoryStep] = []
    all_children: list[NodeResult] = []
    sources: list[str] = []

    # Step 1: Plan complementary recall paths
    plan_resp = await ctx.llm.complete(
        [
            {
                "role": "system",
                "content": ENTITY_COLLECT_PLANNER_PROMPT.format(
                    current_date=today, num_paths=num_paths
                ),
            },
            {"role": "user", "content": f"Entity Collection Objective:\n{task}"},
        ],
        role="entity_collect",
        temperature=0.4,
    )
    prompt_tokens += plan_resp.prompt_tokens
    completion_tokens += plan_resp.completion_tokens
    plan_data = _extract_json(plan_resp.content)
    raw_paths = plan_data.get("paths") or []
    if not isinstance(raw_paths, list) or not raw_paths:
        raw_paths = [
            {"label": f"Recall Path {i + 1}", "task": f"{task} (Recall perspective #{i + 1})"}
            for i in range(num_paths)
        ]
    raw_paths = raw_paths[:num_paths]

    trajectory.append(
        TrajectoryStep(
            step=1,
            role="assistant",
            thought=plan_resp.reasoning_content,
            action="plan_recall_paths",
            action_input={"num_paths": len(raw_paths)},
            observation="; ".join(str(p.get("label", "")) for p in raw_paths),
        )
    )

    # Step 2: Execute complementary atom recall paths concurrently
    recall_coros = [
        ctx.delegate(
            node_id,
            DelegationSpec(
                task=str(p.get("task", task)),
                mode=SearchMode.ATOM,
                label=f"Recall {idx}: {str(p.get('label', ''))[:35]}",
            ),
            depth + 1,
            None,
        )
        for idx, p in enumerate(raw_paths, 1)
    ]
    recall_results = await asyncio.gather(*recall_coros)
    all_children.extend(recall_results)
    for r in recall_results:
        for u in r.sources:
            if u not in sources:
                sources.append(u)

    # Step 3: Merge, deduplicate, and triage high vs low confidence candidates
    recall_summary = "\n\n".join(
        f"--- Recall Path {idx} ---\n{r.answer}" for idx, r in enumerate(recall_results, 1)
    )
    merge_resp = await ctx.llm.complete(
        [
            {"role": "system", "content": ENTITY_COLLECT_MERGER_PROMPT},
            {
                "role": "user",
                "content": f"Objective:\n{task}\n\nParallel Recall Outputs:\n{recall_summary}",
            },
        ],
        role="entity_collect",
        temperature=0.2,
    )
    prompt_tokens += merge_resp.prompt_tokens
    completion_tokens += merge_resp.completion_tokens
    merge_data = _extract_json(merge_resp.content)

    high_conf: list[str] = [str(x).strip() for x in (merge_data.get("high_confidence") or []) if str(x).strip()]
    low_conf_items: list[dict[str, Any]] = [
        x for x in (merge_data.get("low_confidence") or []) if isinstance(x, dict) and x.get("entity")
    ][:8]

    trajectory.append(
        TrajectoryStep(
            step=2,
            role="assistant",
            action="merge_and_dedup",
            action_input={"high_count": len(high_conf), "low_count": len(low_conf_items)},
            observation=str(merge_data.get("notes", ""))[:400],
        )
    )

    # Step 4: Independently verify low-confidence candidates in parallel
    verified_extra: list[str] = []
    rejected_items: list[str] = []
    if low_conf_items:
        verify_coros = [
            ctx.delegate(
                node_id,
                DelegationSpec(
                    task=str(
                        item.get(
                            "verify_task",
                            f"Verify whether '{item['entity']}' strictly meets the criteria: {task}",
                        )
                    ),
                    mode=SearchMode.ATOM,
                    label=f"Verifier: {str(item['entity'])[:35]}",
                ),
                depth + 1,
                None,
            )
            for item in low_conf_items
        ]
        verify_results = await asyncio.gather(*verify_coros)
        all_children.extend(verify_results)
        for item, vr in zip(low_conf_items, verify_results):
            for u in vr.sources:
                if u not in sources:
                    sources.append(u)
            ent = str(item["entity"]).strip()
            upper = vr.answer.upper()
            if "VERDICT: PASS" in upper or ("VERDICT: FAIL" not in upper and vr.confidence == "high"):
                if ent not in high_conf and ent not in verified_extra:
                    verified_extra.append(ent)
            else:
                rejected_items.append(ent)

    final_entities = high_conf + verified_extra
    if final_entities:
        bullet_list = "\n".join(f"- {e}" for e in final_entities)
        answer = (
            f"Collected {len(final_entities)} verified entities:\n{bullet_list}"
            + (f"\n\nExcluded after verification ({len(rejected_items)}): {', '.join(rejected_items)}" if rejected_items else "")
        )
        confidence = "high"
        gaps: list[str] = []
    else:
        # Fallback if JSON parsing failed completely
        answer = merge_resp.content.strip() or recall_summary
        confidence = "medium"
        gaps = ["Could not parse structured entity list; returning merged recall summary."]

    return NodeResult(
        node_id=node_id,
        mode=SearchMode.ENTITY_COLLECT,
        task=task,
        answer=answer,
        confidence=confidence,  # type: ignore[arg-type]
        gaps=gaps,
        sources=sources,
        trajectory=trajectory,
        tool_calls=sum(r.tool_calls for r in all_children),
        prompt_tokens=prompt_tokens + sum(r.prompt_tokens for r in all_children),
        completion_tokens=completion_tokens + sum(r.completion_tokens for r in all_children),
    )
