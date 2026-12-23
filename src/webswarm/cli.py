"""Typer + Rich CLI for WebSwarm (`run`, `serve`, `list`, `inspect`)."""

from __future__ import annotations

import asyncio
import socket
from pathlib import Path
from typing import Optional

import typer
import uvicorn
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from webswarm.config import load_config
from webswarm.engine.orchestrator import WebSwarmEngine
from webswarm.events import EventBus
from webswarm.models import RunSnapshot, SearchMode, TraceEvent, new_id
from webswarm.persistence import RunStore

app = typer.Typer(
    name="webswarm",
    help="WebSwarm: Recursive Multi-Agent Orchestration for Deep-and-Wide Web Search.",
    no_args_is_help=True,
)
console = Console()

_MODE_COLORS = {
    "root": "bold white",
    "atom": "cyan",
    "deep": "magenta",
    "wide": "yellow",
    "entity_collect": "green",
}


def _render_tree(snapshot: RunSnapshot) -> Tree:
    root_id = snapshot.root_node_id
    if not root_id or root_id not in snapshot.nodes:
        return Tree("[dim]Empty run[/dim]")

    def _build(nid: str) -> Tree:
        rec = snapshot.nodes[nid]
        color = _MODE_COLORS.get(rec.mode.value, "white")
        scout_tag = " [bold blue][SCOUT][/bold blue]" if rec.is_scout else ""
        probe_tag = (
            f" [bold yellow][probe:{rec.web_structure_hint.topology.value}][/bold yellow]"
            if rec.web_structure_hint
            else ""
        )
        exp_tag = " [bold green][+exp][/bold green]" if rec.injected_experience else ""
        label = (
            f"[{color}]{rec.mode.value.upper()}[/{color}] {rec.label}{scout_tag}{probe_tag}{exp_tag} "
            f"[dim](status={rec.status.value}, tools={rec.tool_calls}, conf={rec.confidence})[/dim]"
        )
        branch = Tree(label)
        for cid in rec.children:
            if cid in snapshot.nodes:
                branch.add(_build(cid))
        return branch

    return _build(root_id)


@app.command("run")
def run_cmd(
    query: str = typer.Argument(..., help="The web research query to solve."),
    config_file: Optional[Path] = typer.Option(None, "--config", "-c", help="Optional YAML config file."),
    preset: Optional[str] = typer.Option(None, "--preset", help="Optional preset: 'paper'."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Override main LLM model."),
    search_provider: Optional[str] = typer.Option(None, "--search-provider", help="auto|serper|tavily|duckduckgo"),
    fetch_provider: Optional[str] = typer.Option(None, "--fetch-provider", help="auto|jina|tavily|local"),
    no_recursive: bool = typer.Option(False, "--no-recursive", help="Ablation: disable recursive child delegation."),
    no_probing: bool = typer.Option(False, "--no-probing", help="Ablation: disable Web-Probing."),
    no_experience: bool = typer.Option(False, "--no-experience", help="Ablation: disable Scout experience reuse."),
    force_mode: Optional[str] = typer.Option(None, "--force-mode", help="Ablation: wide|deep|entity_collect|atom."),
    max_depth: Optional[int] = typer.Option(None, "--max-depth", help="Max recursion depth."),
    max_tool_calls: Optional[int] = typer.Option(None, "--max-tool-calls", help="Global web tool call budget."),
) -> None:
    """Execute a WebSwarm recursive search task in the terminal."""
    overrides: dict[str, object] = {}
    if model:
        overrides["llm"] = {"model": model}
    web_ov: dict[str, object] = {}
    if search_provider:
        web_ov["search_provider"] = search_provider
    if fetch_provider:
        web_ov["fetch_provider"] = fetch_provider
    if web_ov:
        overrides["web"] = web_ov

    guard_ov: dict[str, object] = {}
    if max_depth is not None:
        guard_ov["max_depth"] = max_depth
    if max_tool_calls is not None:
        guard_ov["max_tool_calls"] = max_tool_calls
    if guard_ov:
        overrides["guardrails"] = guard_ov

    abl_ov: dict[str, object] = {}
    if no_recursive:
        abl_ov["enable_recursive"] = False
    if no_probing:
        abl_ov["enable_web_probing"] = False
    if no_experience:
        abl_ov["enable_experience"] = False
    if force_mode:
        abl_ov["force_mode"] = SearchMode(force_mode)
    if abl_ov:
        overrides["ablations"] = abl_ov

    cfg = load_config(yaml_file=config_file, overrides=overrides)
    if preset:
        cfg.apply_preset(preset)

    console.print(
        Panel.fit(
            f"[bold]Query:[/bold] {query}\n"
            f"[dim]Model: {cfg.llm.model} | Search: {cfg.web.resolved_search_provider()} | "
            f"Fetch: {cfg.web.resolved_fetch_provider()} | "
            f"Ablations: rec={cfg.ablations.enable_recursive}, probe={cfg.ablations.enable_web_probing}, "
            f"exp={cfg.ablations.enable_experience}, force={cfg.ablations.force_mode}[/dim]",
            title="WebSwarm Run",
            border_style="cyan",
        )
    )

    rid = new_id("run")
    bus = EventBus(rid)

    def _on_event(ev: TraceEvent) -> None:
        if ev.type == "node_created":
            mode = ev.payload.get("mode", "")
            color = _MODE_COLORS.get(mode, "white")
            depth = ev.payload.get("depth", 0)
            indent = "  " * depth
            scout = " [SCOUT]" if ev.payload.get("is_scout") else ""
            console.print(f"{indent}[{color}]+ {mode.upper()}{scout}[/{color}] {ev.payload.get('label', '')}")
        elif ev.type == "node_probed":
            console.print(
                f"  [yellow]~ Web-Probing[/yellow] topology={ev.payload.get('topology')} "
                f"dim={ev.payload.get('organization_dimension')}"
            )
        elif ev.type == "experience_extracted":
            console.print(
                f"  [green]* Scout Experience Extracted[/green] -> injecting into "
                f"{ev.payload.get('sibling_count')} sibling nodes"
            )
        elif ev.type == "scout_circuit_breaker":
            console.print(
                f"  [red]! Scout Circuit-Breaker[/red] halted {ev.payload.get('halted_siblings')} sibling nodes"
            )

    bus.add_listener(_on_event)

    async def _exec() -> RunSnapshot:
        engine = WebSwarmEngine(cfg)
        try:
            return await engine.run(query, run_id=rid, bus=bus)
        finally:
            await engine.close()

    snapshot = asyncio.run(_exec())

    console.print()
    console.print(_render_tree(snapshot))
    console.print()
    console.print(
        Panel(
            Markdown(snapshot.final_answer or snapshot.error or "(empty answer)"),
            title=f"Final Answer ({snapshot.status.value})",
            border_style="green" if snapshot.status.value == "completed" else "red",
        )
    )
    m = snapshot.metrics
    console.print(
        f"[dim]Run ID: {snapshot.run_id} | Nodes: {m.total_nodes} | Max Depth: {m.max_depth_reached} | "
        f"Web Tools: {m.total_tool_calls} (search={m.search_calls}, fetch={m.fetch_calls}) | "
        f"LLM Calls: {m.llm_calls} | Tokens: {m.prompt_tokens}+{m.completion_tokens} | "
        f"Duration: {m.duration_seconds}s[/dim]"
    )


def _find_available_port(host: str, start_port: int, max_tries: int = 20) -> int:
    for p in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return start_port


@app.command("serve")
def serve_cmd(
    host: Optional[str] = typer.Option(None, "--host", help="Bind host."),
    port: Optional[int] = typer.Option(None, "--port", help="Bind port."),
    config_file: Optional[Path] = typer.Option(None, "--config", "-c", help="Optional YAML config file."),
) -> None:
    """Launch the FastAPI + SSE live WebSwarm visualization server."""
    cfg = load_config(yaml_file=config_file)
    bind_host = host or cfg.host
    requested_port = port or cfg.port
    bind_port = _find_available_port(bind_host, requested_port)
    if bind_port != requested_port:
        console.print(f"[yellow]Port {requested_port} is in use; switching to {bind_port}.[/yellow]")
    from webswarm.web.app import create_app

    console.print(f"[bold cyan]WebSwarm Web UI[/bold cyan] running at http://{bind_host}:{bind_port}")
    uvicorn.run(create_app(cfg), host=bind_host, port=bind_port, log_level="info")


@app.command("list")
def list_cmd(limit: int = typer.Option(20, "--limit", "-n", help="Max runs to display.")) -> None:
    """List persisted WebSwarm runs from local storage."""
    cfg = load_config()
    store = RunStore(cfg.runs_dir)
    runs = store.list_runs(limit=limit)
    if not runs:
        console.print("[dim]No runs found.[/dim]")
        return

    table = Table(title="WebSwarm Runs")
    table.add_column("Run ID", style="cyan")
    table.add_column("Status")
    table.add_column("Nodes", justify="right")
    table.add_column("Tools", justify="right")
    table.add_column("Duration", justify="right")
    table.add_column("Query")
    for r in runs:
        m = r.get("metrics") or {}
        table.add_row(
            r["run_id"],
            str(r["status"]),
            str(m.get("total_nodes", 0)),
            str(m.get("total_tool_calls", 0)),
            f"{m.get('duration_seconds', 0)}s",
            str(r["query"])[:70],
        )
    console.print(table)


@app.command("inspect")
def inspect_cmd(run_id: str = typer.Argument(..., help="Run ID to inspect.")) -> None:
    """Inspect a saved run's recursive delegation tree and final answer."""
    cfg = load_config()
    store = RunStore(cfg.runs_dir)
    snap = store.load_snapshot(run_id)
    if not snap:
        console.print(f"[red]Run not found: {run_id}[/red]")
        raise typer.Exit(code=1)
    console.print(_render_tree(snap))
    console.print(Panel(Markdown(snap.final_answer or snap.error or ""), title=f"Run {run_id}"))


if __name__ == "__main__":
    app()
