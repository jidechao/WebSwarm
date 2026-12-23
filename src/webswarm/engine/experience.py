"""Within-instance sibling-node experience extraction (Section 3.3, Figure 10)."""

from __future__ import annotations

from webswarm.engine.budget import ExecutionContext
from webswarm.models import DelegationSpec, NodeResult
from webswarm.prompts.templates import EXPERIENCE_EXTRACTION_PROMPT


def _format_scout_traces(scout_results: list[NodeResult]) -> str:
    blocks: list[str] = []
    for idx, res in enumerate(scout_results, 1):
        lines = [f"### Scout {idx} (mode={res.mode.value}, confidence={res.confidence})"]
        lines.append(f"Task: {res.task}")
        for step in res.trajectory:
            if step.action:
                lines.append(
                    f"  - Step {step.step}: {step.action}({step.action_input}) -> "
                    f"{step.observation[:400]}"
                )
        lines.append(f"Answer Preview: {res.answer[:500]}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


async def extract_sibling_experience(
    ctx: ExecutionContext,
    wide_task: str,
    scout_results: list[NodeResult],
    remaining_specs: list[DelegationSpec],
) -> str | None:
    """Extract transferable <=150w process-level skill from completed scout trajectories.

    Passes all 5 exact inputs specified in Paper Figure 10:
    ROOT_TASK, WIDE_TASK, SCOUT_TASKS, REMAINING_TASKS, SCOUT_TRACES.
    """
    if not scout_results or not remaining_specs:
        return None

    scout_tasks_str = "\n".join(
        f"{i}. Task: {r.task}\n   Answer: {r.answer[:400]}"
        for i, r in enumerate(scout_results, 1)
    )
    remaining_tasks_str = "\n".join(
        f"{i}. [{s.mode.value}] {s.task}" for i, s in enumerate(remaining_specs, 1)
    )
    scout_traces_str = _format_scout_traces(scout_results)

    user_content = (
        f"ROOT_TASK:\n{ctx.root_task}\n\n"
        f"WIDE_TASK:\n{wide_task}\n\n"
        f"SCOUT_TASKS:\n{scout_tasks_str}\n\n"
        f"REMAINING_TASKS:\n{remaining_tasks_str}\n\n"
        f"SCOUT_TRACES:\n{scout_traces_str}"
    )

    resp = await ctx.llm.complete(
        [
            {"role": "system", "content": EXPERIENCE_EXTRACTION_PROMPT},
            {"role": "user", "content": user_content},
        ],
        role="experience",
        temperature=0.3,
        max_tokens=512,
    )
    skill = resp.content.strip()
    if not skill or skill.upper() == "NONE":
        return None
    # Strip accidental markdown fences if any
    skill = skill.replace("```", "").strip()
    return skill if skill.upper() != "NONE" else None
