"""Tests for configuration loading (.env auto-detection, YAML, presets, role routing)."""

from __future__ import annotations

from pathlib import Path

from webswarm.config import load_config
from webswarm.models import SearchMode


def test_env_auto_detects_deepseek(tmp_path: Path, monkeypatch) -> None:
    for var in (
        "WEBSWARM_LLM_BASE_URL",
        "WEBSWARM_LLM_API_KEY",
        "WEBSWARM_LLM_MODEL",
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_MODEL",
        "OPENAI_BASE_URL",
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "SERPER_API_KEY",
        "TAVILY_API_KEY",
        "JINA_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "DEEPSEEK_BASE_URL=https://api.deepseek.com/\n"
        "DEEPSEEK_API_KEY=sk-test-123\n"
        "DEEPSEEK_MODEL=deepseek-flash\n",
        encoding="utf-8",
    )

    cfg = load_config(env_file=env_file)
    assert cfg.llm.base_url == "https://api.deepseek.com"
    assert cfg.llm.api_key == "sk-test-123"
    assert cfg.llm.model == "deepseek-flash"
    assert cfg.web.resolved_search_provider() == "duckduckgo"
    assert cfg.web.resolved_fetch_provider() == "local"


def test_yaml_and_preset_paper_and_role_routing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("WEBSWARM_LLM_MODEL", raising=False)
    yaml_file = tmp_path / "custom.yaml"
    yaml_file.write_text(
        "llm:\n"
        "  model: main-model\n"
        "  role_models:\n"
        "    root: strong-root\n"
        "    summarizer: fast-sum\n"
        "ablations:\n"
        "  force_mode: wide\n",
        encoding="utf-8",
    )

    cfg = load_config(env_file=None, yaml_file=yaml_file)
    assert cfg.llm.role_models.for_role("root", cfg.llm.model) == "strong-root"
    assert cfg.llm.role_models.for_role("summarizer", cfg.llm.model) == "fast-sum"
    assert cfg.llm.role_models.for_role("atom", cfg.llm.model) == "main-model"
    assert cfg.ablations.force_mode == SearchMode.WIDE

    cfg.apply_preset("paper")
    assert cfg.guardrails.max_steps_per_node == 200
    assert cfg.guardrails.entity_collect_paths == 3
    assert cfg.guardrails.scout_count == 2
    assert cfg.llm.temperature == 0.6
    assert cfg.llm.top_p == 0.95
