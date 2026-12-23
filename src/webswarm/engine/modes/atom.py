"""`atom` search mode: focused ReAct web searcher (and verifier worker)."""

from __future__ import annotations

import asyncio
import re
from datetime import date
from typing import Any, Literal

from webswarm.engine.budget import ExecutionContext
from webswarm.models import NodeResult, SearchMode, ToolCallTrace, TrajectoryStep
from webswarm.prompts.templates import ATOM_SYSTEM_PROMPT, DEEP_VERIFIER_PROMPT

_CONFIDENCE_RE = re.compile(r"CONFIDENCE\s*:\s*(high|medium|low)", re.IGNORECASE)
_GAPS_RE = re.compile(r"GAPS\s*:\s*(.+)", re.IGNORECASE)


def _parse_confidence_and_gaps(text: str) -> tuple[Literal["high", "medium", "low"], list[str]]:
    conf: Literal["high", "medium", "low"] = "high"
    m = _CONFIDENCE_RE.search(text)
    if m:
        val = m.group(1).lower()
        if val in ("high", "medium", "low"):
            conf = val  # type: ignore[assignment]
    gaps: list[str] = []
    gm = _GAPS_RE.search(text)
    if gm:
        raw = gm.group(1).strip()
        if raw and raw.lower() not in {"none", "n/a", "无"}:
            gaps = [g.strip() for g in re.split(r"[;；]", raw) if g.strip()]
    return conf, gaps


async def run_atom_node(
    ctx: ExecutionContext,
    node_id: str,
    task: str,
    *,
    injected_experience: str | None = None,
    is_verifier: bool = False,
) -> NodeResult:
    """Execute a focused ReAct loop with `search` and `fetch_url`."""
    today = date.today().isoformat()
    sys_prompt = (DEEP_VERIFIER_PROMPT if is_verifier else ATOM_SYSTEM_PROMPT).format(
        current_date=today
    )
    role = "verifier" if is_verifier else "atom"

    user_brief = task
    if injected_experience:
        user_brief = (
            f"[Sibling Scout Experience - tactical advice from earlier sibling nodes]:\n"
            f"{injected_experience}\n\n"
            f"[Your Local Objective]:\n{task}"
        )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_brief},
    ]

    trajectory: list[TrajectoryStep] = []
    sources: list[str] = []
    tool_calls_count = 0
    prompt_tokens = 0
    completion_tokens = 0
    final_answer = ""
    max_steps = ctx.config.guardrails.max_steps_per_node

    async with ctx.budget.semaphore:
        for step_idx in range(1, max_steps + 1):
            ctx.budget.check_cancelled()
            resp = await ctx.llm.complete(
                messages,
                role=role,
                tools=ctx.toolkit.schemas,
            )
            prompt_tokens += resp.prompt_tokens
            completion_tokens += resp.completion_tokens
            messages.append(resp.to_assistant_message())

            if not resp.tool_calls:
                final_answer = resp.content.strip()
                trajectory.append(
                    TrajectoryStep(
                        step=step_idx,
                        role="assistant",
                        thought=resp.reasoning_content,
                        observation=final_answer[:500],
                    )
                )
                break

            async def _exec_one(tc: Any) -> tuple[Any, str, list[str], int]:
                allowed = await ctx.budget.consume_tool_call(tc.name)
                if not allowed:
                    return (
                        tc,
                        "[budget_exhausted] Global web tool budget reached. "
                        "Synthesize your best answer from gathered evidence now.",
                        [],
                        0,
                    )
                if tc.name == "search":
                    out, u_list, d_ms = await ctx.toolkit.search(
                        query=str(tc.arguments.get("query", "")),
                        date_range=tc.arguments.get("date_range"),
                    )
                    return tc, out, u_list, d_ms
                if tc.name == "fetch_url":
                    out, u_list, d_ms = await ctx.toolkit.fetch_url(
                        url=str(tc.arguments.get("url", "")),
                        goal=str(tc.arguments.get("goal", task)),
                    )
                    return tc, out, u_list, d_ms
                return tc, f"[unknown tool] {tc.name}", [], 0

            tool_results = await asyncio.gather(*(_exec_one(tc) for tc in resp.tool_calls))
            for tc, tool_out, urls, dur in tool_results:
                tool_calls_count += 1
                for u in urls:
                    if u and u not in sources:
                        sources.append(u)

                trace = ToolCallTrace(
                    tool_name=tc.name,
                    arguments=tc.arguments,
                    output_preview=tool_out[:350],
                    output_length=len(tool_out),
                    duration_ms=dur,
                )
                node = ctx.nodes.get(node_id)
                if node is not None:
                    node.tool_calls += 1
                    node.tool_traces.append(trace)

                trajectory.append(
                    TrajectoryStep(
                        step=step_idx,
                        role="assistant",
                        thought=resp.reasoning_content,
                        action=tc.name,
                        action_input=tc.arguments,
                        observation=tool_out[:800],
                    )
                )
                await ctx.bus.emit(
                    "node_tool_call",
                    {
                        "tool_name": tc.name,
                        "arguments": tc.arguments,
                        "duration_ms": dur,
                        "output_preview": tool_out[:200],
                    },
                    node_id=node_id,
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_out,
                    }
                )
        else:
            messages.append(
                {
                    "role": "user",
                    "content": "Maximum reasoning steps reached. Provide your best grounded final answer now.",
                }
            )
            resp = await ctx.llm.complete(messages, role=role)
            prompt_tokens += resp.prompt_tokens
            completion_tokens += resp.completion_tokens
            final_answer = resp.content.strip()

    confidence, gaps = _parse_confidence_and_gaps(final_answer)
    return NodeResult(
        node_id=node_id,
        mode=SearchMode.ATOM,
        task=task,
        answer=final_answer or "Unable to determine answer from retrieved sources.",
        confidence=confidence,
        gaps=gaps,
        sources=sources,
        trajectory=trajectory,
        tool_calls=tool_calls_count,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
