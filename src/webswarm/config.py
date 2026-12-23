"""Configuration loading for WebSwarm (.env, YAML, and CLI overrides)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from webswarm.models import AblationConfig, SearchMode


class RoleModels(BaseModel):
    """Optional per-role model overrides; None falls back to main LLM model."""

    root: str | None = None
    deep: str | None = None
    wide: str | None = None
    atom: str | None = None
    entity_collect: str | None = None
    verifier: str | None = None
    probing: str | None = None
    experience: str | None = None
    summarizer: str | None = None

    def for_role(self, role: str, default_model: str) -> str:
        value = getattr(self, role, None)
        return value if value else default_model


class LLMConfig(BaseModel):
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o"
    temperature: float = 0.6
    top_p: float = 0.95
    max_tokens: int = 8192
    timeout_seconds: float = 120.0
    max_retries: int = 3
    extra_body: dict[str, Any] = Field(default_factory=dict)
    role_models: RoleModels = Field(default_factory=RoleModels)


class WebToolsConfig(BaseModel):
    search_provider: Literal["auto", "serper", "tavily", "duckduckgo"] = "auto"
    fetch_provider: Literal["auto", "jina", "tavily", "local"] = "auto"
    serper_api_key: str = ""
    tavily_api_key: str = ""
    jina_api_key: str = ""
    search_top_k: int = 5
    max_page_chars: int = 32_000
    request_timeout_seconds: float = 12.0
    summarize_fetched_pages: bool = True

    def resolved_search_provider(self) -> str:
        if self.search_provider != "auto":
            return self.search_provider
        if self.serper_api_key:
            return "serper"
        if self.tavily_api_key:
            return "tavily"
        return "duckduckgo"

    def resolved_fetch_provider(self) -> str:
        if self.fetch_provider != "auto":
            return self.fetch_provider
        if self.jina_api_key:
            return "jina"
        if self.tavily_api_key:
            return "tavily"
        return "local"


class GuardrailsConfig(BaseModel):
    max_depth: int = 4
    max_concurrency: int = 6
    max_tool_calls: int = 120
    max_steps_per_node: int = 8
    max_probe_steps: int = 3
    max_deep_iterations: int = 6
    max_wide_rounds: int = 4
    entity_collect_paths: int = 3
    scout_count: int = 2
    max_root_turns: int = 15
    max_wide_children: int = 24
    node_timeout_seconds: float = 300.0


class WebSwarmConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    web: WebToolsConfig = Field(default_factory=WebToolsConfig)
    guardrails: GuardrailsConfig = Field(default_factory=GuardrailsConfig)
    ablations: AblationConfig = Field(default_factory=AblationConfig)
    runs_dir: Path = Field(default=Path("runs"))
    host: str = "127.0.0.1"
    port: int = 8080

    def apply_preset(self, preset: str) -> "WebSwarmConfig":
        """Apply named execution presets (e.g. 'paper' for Section 4.1 / Appendix settings)."""
        if preset == "paper":
            self.llm.temperature = 0.6
            self.llm.top_p = 0.95
            self.llm.max_tokens = 32768
            self.web.search_top_k = 5
            self.web.max_page_chars = 240_000
            self.guardrails.max_steps_per_node = 200
            self.guardrails.max_tool_calls = 1500
            self.guardrails.entity_collect_paths = 3
            self.guardrails.scout_count = 2
            self.guardrails.max_wide_rounds = 6
            self.guardrails.max_deep_iterations = 10
        return self


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def _first_env(*names: str, default: str = "") -> str:
    for name in names:
        val = os.getenv(name)
        if val is not None and val.strip() != "":
            return val.strip()
    return default


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        elif v is not None:
            merged[k] = v
    return merged


def load_config(
    env_file: str | Path | None = ".env",
    yaml_file: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> WebSwarmConfig:
    """Load WebSwarmConfig from .env, optional YAML file, and explicit overrides.

    LLM credentials auto-detect in priority order:
      1. WEBSWARM_LLM_*
      2. DEEPSEEK_*
      3. OPENAI_*
    """
    if env_file is not None:
        env_path = Path(env_file)
        if env_path.exists():
            load_dotenv(env_path, override=False)

    base_url = _first_env(
        "WEBSWARM_LLM_BASE_URL",
        "DEEPSEEK_BASE_URL",
        "OPENAI_BASE_URL",
        default="https://api.openai.com/v1",
    ).rstrip("/")
    api_key = _first_env(
        "WEBSWARM_LLM_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        default="",
    )
    model = _first_env(
        "WEBSWARM_LLM_MODEL",
        "DEEPSEEK_MODEL",
        "OPENAI_MODEL",
        default="gpt-4o",
    )

    force_mode_raw = _first_env("WEBSWARM_FORCE_MODE", default="")
    force_mode = (
        SearchMode(force_mode_raw)
        if force_mode_raw in {m.value for m in SearchMode if m != SearchMode.ROOT}
        else None
    )

    env_data: dict[str, Any] = {
        "llm": {
            "base_url": base_url,
            "api_key": api_key,
            "model": model,
            "temperature": _env_float("WEBSWARM_LLM_TEMPERATURE", 0.6),
            "top_p": _env_float("WEBSWARM_LLM_TOP_P", 0.95),
            "max_tokens": _env_int("WEBSWARM_LLM_MAX_TOKENS", 8192),
            "timeout_seconds": _env_float("WEBSWARM_LLM_TIMEOUT", 120.0),
            "role_models": {
                "root": _first_env("WEBSWARM_MODEL_ROOT") or None,
                "deep": _first_env("WEBSWARM_MODEL_DEEP") or None,
                "wide": _first_env("WEBSWARM_MODEL_WIDE") or None,
                "atom": _first_env("WEBSWARM_MODEL_ATOM") or None,
                "entity_collect": _first_env("WEBSWARM_MODEL_ENTITY_COLLECT") or None,
                "verifier": _first_env("WEBSWARM_MODEL_VERIFIER") or None,
                "probing": _first_env("WEBSWARM_MODEL_PROBING") or None,
                "experience": _first_env("WEBSWARM_MODEL_EXPERIENCE") or None,
                "summarizer": _first_env("WEBSWARM_MODEL_SUMMARIZER") or None,
            },
        },
        "web": {
            "search_provider": _first_env("WEBSWARM_SEARCH_PROVIDER", default="auto"),
            "fetch_provider": _first_env("WEBSWARM_FETCH_PROVIDER", default="auto"),
            "serper_api_key": _first_env("SERPER_API_KEY", default=""),
            "tavily_api_key": _first_env("TAVILY_API_KEY", default=""),
            "jina_api_key": _first_env("JINA_API_KEY", default=""),
            "search_top_k": _env_int("WEBSWARM_SEARCH_TOP_K", 5),
        },
        "guardrails": {
            "max_depth": _env_int("WEBSWARM_MAX_DEPTH", 4),
            "max_concurrency": _env_int("WEBSWARM_MAX_CONCURRENCY", 6),
            "max_tool_calls": _env_int("WEBSWARM_MAX_TOOL_CALLS", 120),
            "max_steps_per_node": _env_int("WEBSWARM_MAX_STEPS_PER_NODE", 8),
            "max_probe_steps": _env_int("WEBSWARM_MAX_PROBE_STEPS", 3),
            "max_wide_rounds": _env_int("WEBSWARM_MAX_WIDE_ROUNDS", 4),
            "entity_collect_paths": _env_int("WEBSWARM_ENTITY_COLLECT_PATHS", 3),
            "scout_count": _env_int("WEBSWARM_SCOUT_COUNT", 2),
        },
        "ablations": {
            "enable_recursive": _env_bool("WEBSWARM_ENABLE_RECURSIVE", True),
            "enable_web_probing": _env_bool("WEBSWARM_ENABLE_WEB_PROBING", True),
            "enable_experience": _env_bool("WEBSWARM_ENABLE_EXPERIENCE", True),
            "force_mode": force_mode,
        },
        "runs_dir": Path(_first_env("WEBSWARM_RUNS_DIR", default="runs")),
        "host": _first_env("WEBSWARM_HOST", default="127.0.0.1"),
        "port": _env_int("WEBSWARM_PORT", 8080),
    }

    if yaml_file is not None:
        yp = Path(yaml_file)
        if yp.exists():
            with yp.open("r", encoding="utf-8") as f:
                yaml_data = yaml.safe_load(f) or {}
            if isinstance(yaml_data, dict):
                env_data = _deep_merge(env_data, yaml_data)

    if overrides:
        env_data = _deep_merge(env_data, overrides)

    return WebSwarmConfig.model_validate(env_data)
