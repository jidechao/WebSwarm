"""Core Pydantic data models for WebSwarm recursive delegation and tracing."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str = "node") -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class SearchMode(str, Enum):
    """Four search modes defined in WebSwarm (Section 3.2, Eq. 2)."""

    ATOM = "atom"
    DEEP = "deep"
    WIDE = "wide"
    ENTITY_COLLECT = "entity_collect"
    ROOT = "root"


class NodeStatus(str, Enum):
    PENDING = "pending"
    PROBING = "probing"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TopologyType(str, Enum):
    """Information topology classes returned by Web-Probing Agent (Figure 9)."""

    CENTRALIZED = "centralized"
    CENTRALIZED_WITH_GAPS = "centralized_with_gaps"
    DISTRIBUTED = "distributed"
    UNKNOWN = "unknown"


class WebStructureHint(BaseModel):
    """Structured output of Web-Probing Agent (h_v in Eq. 5)."""

    topology: TopologyType = TopologyType.UNKNOWN
    raw_report: str = ""
    organization_dimension: str | None = None
    hub_sources: list[str] = Field(default_factory=list)
    gaps: str | None = None
    estimated_coverage: str | None = None


class DelegationSpec(BaseModel):
    """A child delegation pair (q_i, m_i) in Eq. 1."""

    task: str
    mode: SearchMode
    label: str = ""
    is_scout: bool = False


class ToolCallTrace(BaseModel):
    """Record of a single tool invocation inside a node."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    output_preview: str = ""
    output_length: int = 0
    duration_ms: int = 0
    timestamp: str = Field(default_factory=utc_now_iso)


class TrajectoryStep(BaseModel):
    """A single reasoning/action step in a node's trajectory tau_v."""

    step: int
    role: str = "assistant"
    thought: str = ""
    action: str | None = None
    action_input: dict[str, Any] | None = None
    observation: str = ""
    timestamp: str = Field(default_factory=utc_now_iso)


class NodeResult(BaseModel):
    """Result returned upward from a child node to its parent (r_v in Eq. 3-4).

    Includes engineering guardrails: `confidence` and `gaps` allow parent nodes
    to detect mode-routing mistakes or incomplete evidence and re-delegate.
    """

    node_id: str
    mode: SearchMode
    task: str
    answer: str
    confidence: Literal["high", "medium", "low"] = "high"
    gaps: list[str] = Field(default_factory=list)
    suggested_fallback_mode: SearchMode | None = None
    sources: list[str] = Field(default_factory=list)
    trajectory: list[TrajectoryStep] = Field(default_factory=list)
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str | None = None


class SearchNodeRecord(BaseModel):
    """Persistent state of a node in the recursive delegation tree T = (V, E)."""

    node_id: str
    parent_id: str | None = None
    depth: int = 0
    mode: SearchMode
    task: str
    label: str = ""
    status: NodeStatus = NodeStatus.PENDING
    is_scout: bool = False
    injected_experience: str | None = None
    extracted_experience: str | None = None
    web_structure_hint: WebStructureHint | None = None
    children: list[str] = Field(default_factory=list)
    tool_traces: list[ToolCallTrace] = Field(default_factory=list)
    trajectory: list[TrajectoryStep] = Field(default_factory=list)
    answer: str = ""
    confidence: str = "high"
    gaps: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str | None = None
    started_at: str = Field(default_factory=utc_now_iso)
    finished_at: str | None = None


class TraceEvent(BaseModel):
    """Real-time event emitted during execution for SSE, CLI, and JSONL logs."""

    event_id: str = Field(default_factory=lambda: new_id("evt"))
    run_id: str
    type: str
    node_id: str | None = None
    parent_id: str | None = None
    timestamp: str = Field(default_factory=utc_now_iso)
    payload: dict[str, Any] = Field(default_factory=dict)


class AblationConfig(BaseModel):
    """Paper Section 4.3 ablation toggles."""

    enable_recursive: bool = True
    enable_web_probing: bool = True
    enable_experience: bool = True
    force_mode: SearchMode | None = None


class RunMetrics(BaseModel):
    """Aggregate resource and execution metrics for a run."""

    total_nodes: int = 0
    nodes_by_mode: dict[str, int] = Field(default_factory=dict)
    max_depth_reached: int = 0
    total_tool_calls: int = 0
    search_calls: int = 0
    fetch_calls: int = 0
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_seconds: float = 0.0


class RunSnapshot(BaseModel):
    """Complete serializable snapshot of a WebSwarm run."""

    run_id: str
    query: str
    status: NodeStatus = NodeStatus.PENDING
    root_node_id: str | None = None
    final_answer: str = ""
    error: str | None = None
    model: str = ""
    search_provider: str = ""
    fetch_provider: str = ""
    ablations: AblationConfig = Field(default_factory=AblationConfig)
    metrics: RunMetrics = Field(default_factory=RunMetrics)
    nodes: dict[str, SearchNodeRecord] = Field(default_factory=dict)
    started_at: str = Field(default_factory=utc_now_iso)
    finished_at: str | None = None
