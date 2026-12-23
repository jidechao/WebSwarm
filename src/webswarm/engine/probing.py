"""Web-Probing Agent (Section 3.3, Figure 9) for web-structure-guided expansion."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from webswarm.engine.budget import ExecutionContext
from webswarm.models import TopologyType, ToolCallTrace, WebStructureHint
from webswarm.prompts.templates import format_web_probing_prompt


def parse_web_structure_hint(raw_text: str) -> WebStructureHint:
    """Parse Figure 9 structured markdown output into a WebStructureHint."""
    text = raw_text.strip()
    lower = text.lower()

    topology = TopologyType.UNKNOWN
    topo_match = re.search(r"##\s*topology\s*\n+\s*([a-z_]+)", lower)
    if topo_match:
        val = topo_match.group(1).strip()
        if val == "centralized_with_gaps":
            topology = TopologyType.CENTRALIZED_WITH_GAPS
        elif val == "centralized":
            topology = TopologyType.CENTRALIZED
        elif val == "distributed":
            topology = TopologyType.DISTRIBUTED
    else:
        if "centralized_with_gaps" in lower:
            topology = TopologyType.CENTRALIZED_WITH_GAPS
        elif "distributed" in lower:
            topology = TopologyType.DISTRIBUTED
        elif "centralized" in lower:
            topology = TopologyType.CENTRALIZED

    def _extract_section(header: str) -> str | None:
        m = re.search(rf"##\s*{header}\s*\n+(.*?)(?=\n##\s+|\Z)", text, re.IGNORECASE | re.DOTALL)
        return m.group(1).strip() if m else None

    hub_block = _extract_section("Hub Sources") or _extract_section("Key Source Pattern") or ""
    hub_sources = re.findall(r"https?://[^\s\)\]>]+", hub_block)
    if not hub_sources:
        hub_sources = re.findall(r"https?://[^\s\)\]>]+", text)[:5]

    org_dim = _extract_section("Organization Dimension")
    gaps = _extract_section("Gaps")
    coverage = _extract_section("Estimated Coverage")

    return WebStructureHint(
        topology=topology,
        raw_report=text,
        organization_dimension=org_dim,
        hub_sources=hub_sources,
        gaps=gaps,
        estimated_coverage=coverage,
    )


async def run_web_probing(
    ctx: ExecutionContext,
    node_id: str,
    local_task: str,
    *,
    max_probe_steps: int | None = None,
) -> WebStructureHint:
    """Run lightweight pre-expansion probing to infer web information topology."""
    steps = max_probe_steps or ctx.config.guardrails.max_probe_steps
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": format_web_probing_prompt()},
        {
            "role": "user",
            "content": (
                f"Research Task to Probe:\n{local_task}\n\n"
                "Keep probing VERY lightweight: run 1-2 quick searches (and at most 1 fetch_url if "
                "needed), then immediately output the required topology report."
            ),
        },
    ]

    final_text = ""
    for _ in range(steps):
        ctx.budget.check_cancelled()
        resp = await ctx.llm.complete(
            messages,
            role="probing",
            tools=ctx.toolkit.schemas,
        )
        messages.append(resp.to_assistant_message())

        if not resp.tool_calls:
            final_text = resp.content
            break

        async def _exec_probe(tc: Any) -> tuple[Any, str, int]:
            allowed = await ctx.budget.consume_tool_call(tc.name)
            if not allowed:
                return tc, "[budget_exhausted] Global tool-call budget reached. Submit topology judgment now.", 0
            if tc.name == "search":
                out, _, d_ms = await ctx.toolkit.search(
                    query=str(tc.arguments.get("query", "")),
                    date_range=tc.arguments.get("date_range"),
                )
                return tc, out, d_ms
            if tc.name == "fetch_url":
                out, _, d_ms = await ctx.toolkit.fetch_url(
                    url=str(tc.arguments.get("url", "")),
                    goal=str(tc.arguments.get("goal", "Check page table columns and row coverage")),
                )
                return tc, out, d_ms
            return tc, f"[unknown tool] {tc.name}", 0

        probe_results = await asyncio.gather(*(_exec_probe(tc) for tc in resp.tool_calls))
        for tc, tool_out, dur in probe_results:

            node = ctx.nodes.get(node_id)
            if node is not None:
                node.tool_calls += 1
                node.tool_traces.append(
                    ToolCallTrace(
                        tool_name=f"probe:{tc.name}",
                        arguments=tc.arguments,
                        output_preview=tool_out[:300],
                        output_length=len(tool_out),
                        duration_ms=dur,
                    )
                )
            await ctx.bus.emit(
                "node_tool_call",
                {
                    "tool_name": f"probe:{tc.name}",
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
        # Force final judgment if probe hit step limit
        messages.append(
            {
                "role": "user",
                "content": "Stop probing now and output your final topology judgment in the required format.",
            }
        )
        resp = await ctx.llm.complete(messages, role="probing")
        final_text = resp.content

    return parse_web_structure_hint(final_text)
