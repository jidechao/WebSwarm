"""FastAPI + SSE server for live WebSwarm recursive tree visualization and replay."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from webswarm.config import WebSwarmConfig, load_config
from webswarm.engine.budget import BudgetManager
from webswarm.engine.orchestrator import WebSwarmEngine
from webswarm.events import EventBus
from webswarm.models import AblationConfig, SearchMode, new_id
from webswarm.persistence import RunStore

STATIC_DIR = Path(__file__).parent / "static"


class CreateRunRequest(BaseModel):
    query: str = Field(..., min_length=1)
    preset: str | None = None
    model: str | None = None
    enable_recursive: bool | None = None
    enable_web_probing: bool | None = None
    enable_experience: bool | None = None
    force_mode: str | None = None
    max_depth: int | None = None
    max_tool_calls: int | None = None
    max_concurrency: int | None = None


class ActiveRun:
    def __init__(self, run_id: str, bus: EventBus, budget: BudgetManager, task: asyncio.Task[Any]) -> None:
        self.run_id = run_id
        self.bus = bus
        self.budget = budget
        self.task = task


def create_app(
    base_config: WebSwarmConfig | None = None,
    *,
    engine_factory: Callable[[WebSwarmConfig, RunStore], WebSwarmEngine] | None = None,
) -> FastAPI:
    cfg = base_config or load_config()
    store = RunStore(cfg.runs_dir)
    active_runs: dict[str, ActiveRun] = {}

    app = FastAPI(title="WebSwarm", version="0.1.0")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        index_path = STATIC_DIR / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Frontend assets missing")
        return FileResponse(index_path)

    @app.get("/api/config")
    async def get_config() -> dict[str, Any]:
        """Return sanitized runtime config (never exposes API keys)."""
        return {
            "model": cfg.llm.model,
            "base_url": cfg.llm.base_url,
            "search_provider": cfg.web.resolved_search_provider(),
            "fetch_provider": cfg.web.resolved_fetch_provider(),
            "guardrails": cfg.guardrails.model_dump(),
            "ablations": cfg.ablations.model_dump(),
        }

    @app.get("/api/runs")
    async def list_runs(limit: int = 50) -> list[dict[str, Any]]:
        return store.list_runs(limit=limit)

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, Any]:
        snap = store.load_snapshot(run_id)
        if snap is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
        return snap.model_dump()

    @app.post("/api/runs")
    async def start_run(req: CreateRunRequest) -> dict[str, Any]:
        run_cfg = cfg.model_copy(deep=True)
        if req.preset:
            run_cfg.apply_preset(req.preset)
        if req.model:
            run_cfg.llm.model = req.model
        if req.max_depth is not None:
            run_cfg.guardrails.max_depth = max(1, min(req.max_depth, 8))
        if req.max_tool_calls is not None:
            run_cfg.guardrails.max_tool_calls = max(5, min(req.max_tool_calls, 2000))
        if req.max_concurrency is not None:
            run_cfg.guardrails.max_concurrency = max(1, min(req.max_concurrency, 20))

        ab = run_cfg.ablations
        run_cfg.ablations = AblationConfig(
            enable_recursive=ab.enable_recursive if req.enable_recursive is None else req.enable_recursive,
            enable_web_probing=ab.enable_web_probing if req.enable_web_probing is None else req.enable_web_probing,
            enable_experience=ab.enable_experience if req.enable_experience is None else req.enable_experience,
            force_mode=(
                SearchMode(req.force_mode)
                if req.force_mode in {m.value for m in SearchMode if m != SearchMode.ROOT}
                else (ab.force_mode if req.force_mode is None else None)
            ),
        )

        run_id = new_id("run")
        bus = EventBus(run_id)
        budget = BudgetManager(
            max_concurrency=run_cfg.guardrails.max_concurrency,
            max_tool_calls=run_cfg.guardrails.max_tool_calls,
            max_depth=run_cfg.guardrails.max_depth,
        )

        async def _worker() -> None:
            engine = (
                engine_factory(run_cfg, store)
                if engine_factory is not None
                else WebSwarmEngine(run_cfg, store=store)
            )
            try:
                await engine.run(req.query, run_id=run_id, bus=bus, budget=budget)
            finally:
                await engine.close()
                active_runs.pop(run_id, None)

        task = asyncio.create_task(_worker())
        active_runs[run_id] = ActiveRun(run_id, bus, budget, task)
        return {"run_id": run_id, "status": "running"}

    @app.post("/api/runs/{run_id}/cancel")
    async def cancel_run(run_id: str) -> dict[str, Any]:
        active = active_runs.get(run_id)
        if active is None:
            snap = store.load_snapshot(run_id)
            if snap is None:
                raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
            return {"run_id": run_id, "status": snap.status.value}
        active.budget.cancel()
        return {"run_id": run_id, "status": "cancelling"}

    @app.get("/api/runs/{run_id}/events")
    async def stream_events(run_id: str) -> StreamingResponse:
        active = active_runs.get(run_id)

        async def _generator():
            if active is not None:
                async for ev in active.bus.subscribe(replay_history=True):
                    yield f"event: {ev.type}\ndata: {ev.model_dump_json()}\n\n"
            else:
                events = store.load_events(run_id)
                if not events:
                    snap = store.load_snapshot(run_id)
                    if snap is None:
                        yield f"event: error\ndata: {{\"detail\": \"Run {run_id} not found\"}}\n\n"
                        return
                for ev in events:
                    yield f"event: {ev.type}\ndata: {ev.model_dump_json()}\n\n"

        return StreamingResponse(
            _generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return app
