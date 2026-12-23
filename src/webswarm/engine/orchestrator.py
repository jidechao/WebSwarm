"""WebSwarmEngine: Root Orchestrator (Figure 8) & Recursive SolveNode Dispatcher (Algorithm 1)."""

from __future__ import annotations

import time
from typing import Any

from webswarm.config import WebSwarmConfig
from webswarm.engine.budget import BudgetManager, ExecutionContext, RunCancelledError
from webswarm.engine.modes import (
    run_atom_node,
    run_deep_node,
    run_entity_collect_node,
    run_wide_node,
)
from webswarm.events import EventBus
from webswarm.llm.client import LLMClient
from webswarm.models import (
    DelegationSpec,
    NodeResult,
    NodeStatus,
    RunMetrics,
    RunSnapshot,
    SearchMode,
    SearchNodeRecord,
    TrajectoryStep,
    new_id,
    utc_now_iso,
)
from webswarm.persistence import RunStore
from webswarm.prompts.templates import format_root_prompt
from webswarm.tools.base import WebToolkit, build_web_toolkit

# Exact Root Agent tools matching Paper Figure 8
ROOT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "solve_subtask",
            "description": (
                "Delegate a self-contained subtask to a specialized verb search node "
                "(atom, deep, wide, or entity_collect)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": (
                            "Fully self-contained subtask description including all dates, scopes, "
                            "exclusions, and requested output format."
                        ),
                    },
                    "verb": {
                        "type": "string",
                        "enum": ["atom", "deep", "wide", "entity_collect"],
                        "description": "Search mode for the child node.",
                    },
                },
                "required": ["task", "verb"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_answer",
            "description": "Submit the final answer once the original user task is fully answered.",
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {
                        "type": "string",
                        "description": (
                            "The complete final answer. If a table was requested, wrap it in "
                            "```markdown\\n...\\n```."
                        ),
                    }
                },
                "required": ["answer"],
            },
        },
    },
]


class WebSwarmEngine:
    """Runs a complete WebSwarm recursive delegation session with live tracing & persistence."""

    def __init__(
        self,
        config: WebSwarmConfig,
        *,
        llm: LLMClient | None = None,
        toolkit: WebToolkit | None = None,
        store: RunStore | None = None,
    ) -> None:
        self.config = config
        self._owns_llm = llm is None
        self.llm = llm or LLMClient(config.llm)
        self.toolkit = toolkit or build_web_toolkit(config.web, self.llm)
        self.store = store if store is not None else RunStore(config.runs_dir)

    async def run(
        self,
        query: str,
        *,
        run_id: str | None = None,
        bus: EventBus | None = None,
        budget: BudgetManager | None = None,
    ) -> RunSnapshot:
        rid = run_id or new_id("run")
        event_bus = bus or EventBus(rid)
        event_bus.add_listener(self.store.append_event)

        run_budget = budget or BudgetManager(
            max_concurrency=self.config.guardrails.max_concurrency,
            max_tool_calls=self.config.guardrails.max_tool_calls,
            max_depth=self.config.guardrails.max_depth,
        )

        ctx = ExecutionContext(
            run_id=rid,
            root_task=query,
            config=self.config,
            llm=self.llm,
            toolkit=self.toolkit,
            bus=event_bus,
            budget=run_budget,
        )
        ctx.delegate = lambda parent_id, spec, depth, exp: self._solve_node(
            ctx, parent_id, spec, depth, exp
        )

        root_id = new_id("root")
        root_record = SearchNodeRecord(
            node_id=root_id,
            parent_id=None,
            depth=0,
            mode=SearchMode.ROOT,
            task=query,
            label="Root Orchestrator",
            status=NodeStatus.RUNNING,
        )
        ctx.nodes[root_id] = root_record

        snapshot = RunSnapshot(
            run_id=rid,
            query=query,
            status=NodeStatus.RUNNING,
            root_node_id=root_id,
            model=self.config.llm.model,
            search_provider=self.toolkit.search_provider.name,
            fetch_provider=self.toolkit.fetch_provider.name,
            ablations=self.config.ablations,
            nodes=ctx.nodes,
        )
        self.store.save_snapshot(snapshot)

        await event_bus.emit(
            "run_started",
            {
                "query": query,
                "root_node_id": root_id,
                "model": self.config.llm.model,
                "search_provider": self.toolkit.search_provider.name,
                "fetch_provider": self.toolkit.fetch_provider.name,
                "ablations": self.config.ablations.model_dump(),
            },
            node_id=root_id,
        )
        await event_bus.emit(
            "node_created",
            root_record.model_dump(),
            node_id=root_id,
        )

        t0 = time.perf_counter()
        try:
            final_answer = await self._run_root_loop(ctx, root_id, query)
            root_record.answer = final_answer
            root_record.status = NodeStatus.COMPLETED
            root_record.finished_at = utc_now_iso()
            snapshot.final_answer = final_answer
            snapshot.status = NodeStatus.COMPLETED
        except RunCancelledError as exc:
            root_record.status = NodeStatus.CANCELLED
            root_record.error = str(exc)
            root_record.finished_at = utc_now_iso()
            snapshot.status = NodeStatus.CANCELLED
            snapshot.error = str(exc)
        except Exception as exc:
            root_record.status = NodeStatus.FAILED
            root_record.error = str(exc)
            root_record.finished_at = utc_now_iso()
            snapshot.status = NodeStatus.FAILED
            snapshot.error = str(exc)
        finally:
            duration = round(time.perf_counter() - t0, 2)
            snapshot.finished_at = utc_now_iso()
            snapshot.nodes = ctx.nodes
            snapshot.metrics = self._build_metrics(ctx, duration)
            self.store.save_snapshot(snapshot)
            await event_bus.emit(
                "run_completed",
                {
                    "status": snapshot.status.value,
                    "final_answer": snapshot.final_answer,
                    "error": snapshot.error,
                    "metrics": snapshot.metrics.model_dump(),
                },
                node_id=root_id,
            )
            await event_bus.close()

        return snapshot

    async def _run_root_loop(self, ctx: ExecutionContext, root_id: str, query: str) -> str:
        root_record = ctx.nodes[root_id]
        sys_prompt = format_root_prompt(enable_recursive=self.config.ablations.enable_recursive)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": query},
        ]
        max_turns = self.config.guardrails.max_root_turns
        last_subtask_answer = ""

        for turn in range(1, max_turns + 1):
            ctx.budget.check_cancelled()
            # Short-circuit: if web tool budget is exhausted after at least one subtask,
            # synthesize final answer immediately instead of spawning zero-budget subtasks.
            if ctx.budget.is_exhausted and last_subtask_answer:
                await ctx.bus.emit(
                    "budget_short_circuit",
                    {"scope": "root", "turn": turn, "tool_calls": ctx.budget.total_tool_calls},
                    node_id=root_id,
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Global web tool budget is now exhausted; no further web searches can run. "
                            "Call `submit_answer` immediately using the best evidence gathered so far."
                        ),
                    }
                )
                resp = await self.llm.complete(
                    messages,
                    role="root",
                    tools=[ROOT_TOOLS[1]],  # Only submit_answer allowed
                    tool_choice="required",
                )
                root_record.prompt_tokens += resp.prompt_tokens
                root_record.completion_tokens += resp.completion_tokens
                if resp.tool_calls and resp.tool_calls[0].name == "submit_answer":
                    return str(resp.tool_calls[0].arguments.get("answer", "")).strip() or last_subtask_answer
                return resp.content.strip() or last_subtask_answer

            resp = await self.llm.complete(
                messages,
                role="root",
                tools=ROOT_TOOLS,
                tool_choice="required",
            )
            root_record.prompt_tokens += resp.prompt_tokens
            root_record.completion_tokens += resp.completion_tokens
            messages.append(resp.to_assistant_message())

            if not resp.tool_calls:
                return resp.content.strip()

            # Paper Figure 8 rule: one tool call per turn
            tc = resp.tool_calls[0]
            if tc.name == "submit_answer":
                answer = str(tc.arguments.get("answer", "")).strip()
                root_record.trajectory.append(
                    TrajectoryStep(
                        step=turn,
                        role="assistant",
                        thought=resp.reasoning_content,
                        action="submit_answer",
                        action_input={"answer_preview": answer[:200]},
                        observation="Submitted final answer.",
                    )
                )
                return answer

            if tc.name == "solve_subtask":
                sub_task = str(tc.arguments.get("task", query))
                raw_verb = str(tc.arguments.get("verb", "atom")).strip().lower()
                try:
                    mode = SearchMode(raw_verb)
                except ValueError:
                    mode = SearchMode.ATOM
                if mode == SearchMode.ROOT:
                    mode = SearchMode.ATOM

                child_res = await self._solve_node(
                    ctx,
                    parent_id=root_id,
                    spec=DelegationSpec(task=sub_task, mode=mode, label=f"Subtask {turn} ({mode.value})"),
                    depth=1,
                    inherited_experience=None,
                )
                last_subtask_answer = child_res.answer

                feedback_lines = [
                    f"[Subtask {turn} Result | mode={child_res.mode.value} | confidence={child_res.confidence}]",
                    child_res.answer,
                ]
                if child_res.gaps:
                    feedback_lines.append("UNRESOLVED_GAPS: " + "; ".join(child_res.gaps))
                if child_res.suggested_fallback_mode:
                    feedback_lines.append(
                        f"ROUTING_HINT: Suggested fallback mode is `{child_res.suggested_fallback_mode.value}`."
                    )
                tool_feedback = "\n".join(feedback_lines)

                root_record.trajectory.append(
                    TrajectoryStep(
                        step=turn,
                        role="assistant",
                        thought=resp.reasoning_content,
                        action="solve_subtask",
                        action_input={"verb": mode.value, "task": sub_task[:300]},
                        observation=tool_feedback[:600],
                    )
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_feedback,
                    }
                )
            else:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": f"Unknown tool `{tc.name}`. Call `solve_subtask` or `submit_answer`.",
                    }
                )

        # Fallback if max_root_turns reached
        messages.append(
            {
                "role": "user",
                "content": "Maximum orchestration turns reached. Synthesize the final answer now from all gathered results.",
            }
        )
        resp = await self.llm.complete(messages, role="root")
        root_record.prompt_tokens += resp.prompt_tokens
        root_record.completion_tokens += resp.completion_tokens
        return resp.content.strip() or last_subtask_answer

    def _resolve_effective_mode(self, requested: SearchMode, depth: int) -> SearchMode:
        """Apply paper Section 4.3 ablations and max_depth guardrails cleanly."""
        # Guardrail: max_depth reached -> leaf atom
        if depth >= self.config.guardrails.max_depth:
            return SearchMode.ATOM

        # Ablation: w/o Recursive Delegation — root (depth 0) creates children (depth 1),
        # but depth 1 children cannot sub-delegate further, so they solve directly as atom.
        if not self.config.ablations.enable_recursive and depth >= 1:
            return SearchMode.ATOM

        # Ablation: All-to-wide / All-to-deep — force all NON-ATOM nodes to use a single mode,
        # preserving leaf atom workers to prevent infinite recursion.
        forced = self.config.ablations.force_mode
        if forced is not None:
            if forced == SearchMode.ATOM:
                return SearchMode.ATOM
            if requested != SearchMode.ATOM:
                return forced

        return requested

    async def _solve_node(
        self,
        ctx: ExecutionContext,
        parent_id: str,
        spec: DelegationSpec,
        depth: int,
        inherited_experience: str | None,
    ) -> NodeResult:
        ctx.budget.check_cancelled()
        ctx.budget.record_depth(depth)

        effective_mode = self._resolve_effective_mode(spec.mode, depth)
        node_id = new_id(effective_mode.value)
        record = SearchNodeRecord(
            node_id=node_id,
            parent_id=parent_id,
            depth=depth,
            mode=effective_mode,
            task=spec.task,
            label=spec.label or f"{effective_mode.value} (d={depth})",
            status=NodeStatus.RUNNING,
            is_scout=spec.is_scout,
            injected_experience=inherited_experience,
        )
        ctx.nodes[node_id] = record
        parent_rec = ctx.nodes.get(parent_id)
        if parent_rec is not None:
            parent_rec.children.append(node_id)

        await ctx.bus.emit(
            "node_created",
            record.model_dump(),
            node_id=node_id,
            parent_id=parent_id,
        )

        is_verifier = record.label.lower().startswith("verifier")
        try:
            if effective_mode == SearchMode.ATOM:
                res = await run_atom_node(
                    ctx,
                    node_id,
                    spec.task,
                    injected_experience=inherited_experience,
                    is_verifier=is_verifier,
                )
            elif effective_mode == SearchMode.DEEP:
                res = await run_deep_node(ctx, node_id, spec.task, depth)
            elif effective_mode == SearchMode.ENTITY_COLLECT:
                res = await run_entity_collect_node(ctx, node_id, spec.task, depth)
            elif effective_mode == SearchMode.WIDE:
                res = await run_wide_node(
                    ctx,
                    node_id,
                    spec.task,
                    depth,
                    inherited_experience=inherited_experience,
                )
            else:
                res = await run_atom_node(ctx, node_id, spec.task, injected_experience=inherited_experience)

            record.answer = res.answer
            record.confidence = res.confidence
            record.gaps = res.gaps
            record.sources = res.sources
            record.trajectory = res.trajectory
            record.prompt_tokens = res.prompt_tokens
            record.completion_tokens = res.completion_tokens
            record.status = NodeStatus.COMPLETED
            record.finished_at = utc_now_iso()

            await ctx.bus.emit(
                "node_completed",
                {
                    "node_id": node_id,
                    "mode": effective_mode.value,
                    "status": record.status.value,
                    "confidence": res.confidence,
                    "gaps": res.gaps,
                    "tool_calls": record.tool_calls,
                    "answer_preview": res.answer[:400],
                },
                node_id=node_id,
                parent_id=parent_id,
            )
            return res

        except RunCancelledError:
            record.status = NodeStatus.CANCELLED
            record.finished_at = utc_now_iso()
            raise
        except Exception as exc:
            record.status = NodeStatus.FAILED
            record.error = str(exc)
            record.finished_at = utc_now_iso()
            await ctx.bus.emit(
                "node_completed",
                {
                    "node_id": node_id,
                    "mode": effective_mode.value,
                    "status": record.status.value,
                    "error": str(exc),
                },
                node_id=node_id,
                parent_id=parent_id,
            )
            return NodeResult(
                node_id=node_id,
                mode=effective_mode,
                task=spec.task,
                answer=f"[node error] {exc}",
                confidence="low",
                gaps=[str(exc)],
                error=str(exc),
            )

    def _build_metrics(self, ctx: ExecutionContext, duration_seconds: float) -> RunMetrics:
        by_mode: dict[str, int] = {}
        for rec in ctx.nodes.values():
            key = rec.mode.value
            by_mode[key] = by_mode.get(key, 0) + 1
        return RunMetrics(
            total_nodes=len(ctx.nodes),
            nodes_by_mode=by_mode,
            max_depth_reached=ctx.budget.max_depth_reached,
            total_tool_calls=ctx.budget.total_tool_calls,
            search_calls=ctx.budget.search_calls,
            fetch_calls=ctx.budget.fetch_calls,
            llm_calls=self.llm.total_calls,
            prompt_tokens=self.llm.total_prompt_tokens,
            completion_tokens=self.llm.total_completion_tokens,
            duration_seconds=duration_seconds,
        )

    async def close(self) -> None:
        if self._owns_llm:
            await self.llm.close()
