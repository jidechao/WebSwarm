"""Local JSON/JSONL persistence for WebSwarm runs and event replay."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from webswarm.models import RunSnapshot, TraceEvent


class RunStore:
    """Stores each run in `<runs_dir>/<run_id>/` with `events.jsonl` and `snapshot.json`."""

    def __init__(self, runs_dir: Path | str) -> None:
        self.runs_dir = Path(runs_dir)
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def run_dir(self, run_id: str) -> Path:
        path = self.runs_dir / run_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def append_event(self, event: TraceEvent) -> None:
        events_path = self.run_dir(event.run_id) / "events.jsonl"
        with events_path.open("a", encoding="utf-8") as f:
            f.write(event.model_dump_json() + "\n")

    def save_snapshot(self, snapshot: RunSnapshot) -> Path:
        snap_path = self.run_dir(snapshot.run_id) / "snapshot.json"
        snap_path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
        return snap_path

    def load_snapshot(self, run_id: str) -> RunSnapshot | None:
        snap_path = self.runs_dir / run_id / "snapshot.json"
        if not snap_path.exists():
            return None
        return RunSnapshot.model_validate_json(snap_path.read_text(encoding="utf-8"))

    def load_events(self, run_id: str) -> list[TraceEvent]:
        events_path = self.runs_dir / run_id / "events.jsonl"
        if not events_path.exists():
            return []
        events: list[TraceEvent] = []
        with events_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    events.append(TraceEvent.model_validate_json(line))
        return events

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.runs_dir.exists():
            return []
        items: list[dict[str, Any]] = []
        for entry in self.runs_dir.iterdir():
            if not entry.is_dir():
                continue
            snap_path = entry / "snapshot.json"
            if not snap_path.exists():
                continue
            try:
                data = json.loads(snap_path.read_text(encoding="utf-8"))
                items.append(
                    {
                        "run_id": data.get("run_id", entry.name),
                        "query": data.get("query", ""),
                        "status": data.get("status", "unknown"),
                        "model": data.get("model", ""),
                        "started_at": data.get("started_at", ""),
                        "finished_at": data.get("finished_at"),
                        "metrics": data.get("metrics", {}),
                        "ablations": data.get("ablations", {}),
                    }
                )
            except Exception:
                continue
        items.sort(key=lambda x: x.get("started_at", ""), reverse=True)
        return items[:limit]
