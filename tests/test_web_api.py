"""Tests for FastAPI REST + SSE endpoints and local RunStore replay."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from tests.conftest import FakeLLMClient, make_fake_toolkit
from webswarm.config import WebSwarmConfig
from webswarm.engine.orchestrator import WebSwarmEngine
from webswarm.llm.client import LLMResponse, ToolCallSpec
from webswarm.web.app import create_app


@pytest.mark.asyncio
async def test_web_api_run_sse_and_history_replay(tmp_path: Path) -> None:
    def make_engine(cfg, store):
        turn = 0

        def handler(role, messages, tools):
            nonlocal turn
            if role == "root":
                turn += 1
                if turn == 1:
                    return LLMResponse(
                        tool_calls=[ToolCallSpec(id="r1", name="solve_subtask", arguments={"task": "Lookup fact", "verb": "atom"})]
                    )
                return LLMResponse(
                    tool_calls=[ToolCallSpec(id="r2", name="submit_answer", arguments={"answer": "42"})]
                )
            return LLMResponse(content="The answer is 42.")

        return WebSwarmEngine(cfg, llm=FakeLLMClient(handler), toolkit=make_fake_toolkit(), store=store)

    cfg = WebSwarmConfig(runs_dir=tmp_path)
    app = create_app(cfg, engine_factory=make_engine)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Index & config
        r_idx = await client.get("/")
        assert r_idx.status_code == 200
        assert "WebSwarm" in r_idx.text
        assert "递归委派树" in r_idx.text
        assert "lang-toggle-btn" in r_idx.text

        r_cfg = await client.get("/api/config")
        assert r_cfg.status_code == 200
        assert "api_key" not in r_cfg.text

        # Start run
        r_post = await client.post("/api/runs", json={"query": "What is the answer?", "enable_web_probing": False})
        assert r_post.status_code == 200
        run_id = r_post.json()["run_id"]

        # Stream SSE until completion
        r_sse = await client.get(f"/api/runs/{run_id}/events")
        assert r_sse.status_code == 200
        assert "event: run_started" in r_sse.text
        assert "event: node_created" in r_sse.text
        assert "event: run_completed" in r_sse.text

        # Wait briefly for background cleanup then inspect snapshot & history
        await asyncio.sleep(0.05)
        r_snap = await client.get(f"/api/runs/{run_id}")
        assert r_snap.status_code == 200
        snap_data = r_snap.json()
        assert snap_data["status"] == "completed"
        assert snap_data["final_answer"] == "42"

        r_hist = await client.get("/api/runs")
        assert r_hist.status_code == 200
        assert any(item["run_id"] == run_id for item in r_hist.json())
