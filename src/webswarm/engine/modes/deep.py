"""`deep` search mode: iterative Searcher -> conditional independent Verifier (Section 3.2, Fig 4 & 7)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from webswarm.engine.budget import ExecutionContext
from webswarm.models import DelegationSpec, NodeResult, SearchMode, TrajectoryStep
from webswarm.prompts.templates import DEEP_ORCHESTRATOR_PROMPT

DEEP_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_searcher",
            "description": (
                "Dispatch an `atom` Searcher node along a specific clue path to propose candidates "
                "or gather supporting evidence."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "strategy_label": {
                        "type": "string",
                        "description": "Short label describing this clue strategy (e.g. 'FA Cup + Wigan clue').",
                    },
                    "task": {
                        "type": "string",
                        "description": "Self-contained search instruction for the atom Searcher.",
                    },
                },
                "required": ["strategy_label", "task"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_verifier",
            "description": (
                "Dispatch an independent adversarial Verifier (`atom` node) to check whether a "
                "proposed candidate satisfies ALL constraints."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate": {
                        "type": "string",
                        "description": "The proposed candidate entity/answer to verify.",
                    },
                    "constraints_to_check": {
                        "type": "string",
                        "description": "Explicit checklist of constraints the verifier must independently verify.",
                    },
                },
                "required": ["candidate", "constraints_to_check"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish_deep",
            "description": "Finalize the deep search node once verified (or avenues exhausted).",
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {"type": "string", "description": "Verified final answer with concise evidence."},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "gaps": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Any constraints that remained unverified.",
                    },
                },
                "required": ["answer", "confidence"],
            },
        },
    },
]


async def run_deep_node(
    ctx: ExecutionContext,
    node_id: str,
    task: str,
    depth: int,
) -> NodeResult:
    """Serial iterative Searcher -> independent Verifier loop."""
    assert ctx.delegate is not None
    today = date.today().isoformat()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": DEEP_ORCHESTRATOR_PROMPT.format(current_date=today)},
        {"role": "user", "content": f"Deep Search Objective:\n{task}"},
    ]

    trajectory: list[TrajectoryStep] = []
    sources: list[str] = []
    child_results: list[NodeResult] = []
    prompt_tokens = 0
    completion_tokens = 0
    max_iters = ctx.config.guardrails.max_deep_iterations * 2

    final_answer = ""
    final_confidence: Literal["high", "medium", "low"] = "medium"
    final_gaps: list[str] = []
    searcher_idx = 0
    verifier_idx = 0

    for step_idx in range(1, max_iters + 1):
        ctx.budget.check_cancelled()
        if ctx.budget.is_exhausted and child_results:
            await ctx.bus.emit(
                "budget_short_circuit",
                {"scope": "deep", "step": step_idx, "tool_calls": ctx.budget.total_tool_calls},
                node_id=node_id,
            )
            messages.append(
                {
                    "role": "user",
                    "content": "Global web tool budget is exhausted. Synthesize your best verified candidate now without dispatching more searchers.",
                }
            )
            resp = await ctx.llm.complete(messages, role="deep")
            prompt_tokens += resp.prompt_tokens
            completion_tokens += resp.completion_tokens
            final_answer = resp.content.strip()
            final_confidence = "medium" if final_answer else "low"
            final_gaps.append("Global web tool budget exhausted before additional verification.")
            break
        resp = await ctx.llm.complete(
            messages,
            role="deep",
            tools=DEEP_TOOLS,
            tool_choice="required",
        )
        prompt_tokens += resp.prompt_tokens
        completion_tokens += resp.completion_tokens
        messages.append(resp.to_assistant_message())

        if not resp.tool_calls:
            final_answer = resp.content.strip()
            break

        tc = resp.tool_calls[0]
        if tc.name == "finish_deep":
            final_answer = str(tc.arguments.get("answer", "")).strip()
            raw_conf = str(tc.arguments.get("confidence", "medium")).lower()
            if raw_conf in ("high", "medium", "low"):
                final_confidence = raw_conf  # type: ignore[assignment]
            raw_gaps = tc.arguments.get("gaps") or []
            final_gaps = [str(g) for g in raw_gaps if g]
            trajectory.append(
                TrajectoryStep(
                    step=step_idx,
                    role="assistant",
                    thought=resp.reasoning_content,
                    action="finish_deep",
                    action_input=tc.arguments,
                    observation=final_answer[:500],
                )
            )
            break

        if tc.name == "dispatch_searcher":
            searcher_idx += 1
            s_label = str(tc.arguments.get("strategy_label", f"Searcher {searcher_idx}"))
            s_task = str(tc.arguments.get("task", task))
            child_res = await ctx.delegate(
                node_id,
                DelegationSpec(task=s_task, mode=SearchMode.ATOM, label=f"Searcher {searcher_idx}: {s_label}"),
                depth + 1,
                None,
            )
            child_results.append(child_res)
            for u in child_res.sources:
                if u not in sources:
                    sources.append(u)
            obs = f"[Searcher {searcher_idx} Result | confidence={child_res.confidence}]\n{child_res.answer}"
            trajectory.append(
                TrajectoryStep(
                    step=step_idx,
                    role="assistant",
                    thought=resp.reasoning_content,
                    action="dispatch_searcher",
                    action_input=tc.arguments,
                    observation=obs[:600],
                )
            )
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": obs})

        elif tc.name == "dispatch_verifier":
            verifier_idx += 1
            cand = str(tc.arguments.get("candidate", ""))
            constraints = str(tc.arguments.get("constraints_to_check", task))
            v_task = (
                f"Candidate to independently verify: {cand}\n\n"
                f"Constraints to check rigorously:\n{constraints}\n\n"
                "Search primary sources independently and report VERDICT: PASS | FAIL | PARTIAL."
            )
            # Mark verifier via label prefix so orchestrator invokes atom in verifier mode
            child_res = await ctx.delegate(
                node_id,
                DelegationSpec(
                    task=v_task,
                    mode=SearchMode.ATOM,
                    label=f"Verifier {verifier_idx}: {cand[:40]}",
                ),
                depth + 1,
                None,
            )
            child_results.append(child_res)
            for u in child_res.sources:
                if u not in sources:
                    sources.append(u)
            obs = f"[Verifier {verifier_idx} Report]\n{child_res.answer}"
            trajectory.append(
                TrajectoryStep(
                    step=step_idx,
                    role="assistant",
                    thought=resp.reasoning_content,
                    action="dispatch_verifier",
                    action_input=tc.arguments,
                    observation=obs[:600],
                )
            )
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": obs})
        else:
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": f"Unknown tool {tc.name}. Use dispatch_searcher, dispatch_verifier, or finish_deep.",
                }
            )
    else:
        # Step limit reached: summarize best available evidence
        messages.append(
            {
                "role": "user",
                "content": "Iteration limit reached. Provide your best candidate answer and note unverified gaps.",
            }
        )
        resp = await ctx.llm.complete(messages, role="deep")
        prompt_tokens += resp.prompt_tokens
        completion_tokens += resp.completion_tokens
        final_answer = resp.content.strip()
        final_confidence = "low"
        final_gaps.append("Reached max deep search iterations without full verification.")

    return NodeResult(
        node_id=node_id,
        mode=SearchMode.DEEP,
        task=task,
        answer=final_answer,
        confidence=final_confidence,
        gaps=final_gaps,
        sources=sources,
        trajectory=trajectory,
        tool_calls=sum(r.tool_calls for r in child_results),
        prompt_tokens=prompt_tokens + sum(r.prompt_tokens for r in child_results),
        completion_tokens=completion_tokens + sum(r.completion_tokens for r in child_results),
    )
