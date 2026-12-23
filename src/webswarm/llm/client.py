"""Async OpenAI-compatible LLM client with role-based routing and reasoning support."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any

from openai import APIConnectionError, APITimeoutError, AsyncOpenAI, BadRequestError, RateLimitError

from webswarm.config import LLMConfig


@dataclass
class ToolCallSpec:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str = ""


@dataclass
class LLMResponse:
    content: str = ""
    reasoning_content: str = ""
    tool_calls: list[ToolCallSpec] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    finish_reason: str | None = None

    def to_assistant_message(self) -> dict[str, Any]:
        """Serialize back into OpenAI-compatible message history.

        Preserves `reasoning_content` when present (required by DeepSeek multi-turn tool calling).
        """
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.reasoning_content:
            msg["reasoning_content"] = self.reasoning_content
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": tc.raw_arguments or json.dumps(tc.arguments, ensure_ascii=False),
                    },
                }
                for tc in self.tool_calls
            ]
        return msg


_THINK_BLOCK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


def _split_think_tags(text: str) -> tuple[str, str]:
    """Extract <think>...</think> blocks if a model embeds reasoning inline."""
    if not text or "<think>" not in text:
        return text, ""
    thoughts = _THINK_BLOCK_RE.findall(text)
    cleaned = _THINK_BLOCK_RE.sub("", text).strip()
    return cleaned, "\n".join(t.strip() for t in thoughts if t.strip())


def _safe_parse_json_args(raw: str) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        # Attempt recovery if model wrapped JSON in markdown fences or trailing text
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else {"value": parsed}
            except json.JSONDecodeError:
                pass
        return {"_raw": raw}


class LLMClient:
    """Unified async OpenAI-compatible client with per-role model routing & token accounting."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self._client = AsyncOpenAI(
            base_url=config.base_url,
            api_key=config.api_key or "EMPTY",
            timeout=config.timeout_seconds,
        )
        self.total_calls: int = 0
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0

    def model_for_role(self, role: str) -> str:
        return self.config.role_models.for_role(role, self.config.model)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        role: str = "atom",
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        model = self.model_for_role(role)
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens or self.config.max_tokens,
        }
        temp = self.config.temperature if temperature is None else temperature
        if temp is not None:
            kwargs["temperature"] = temp
        if self.config.top_p is not None:
            kwargs["top_p"] = self.config.top_p
        if tools:
            kwargs["tools"] = tools
            if tool_choice is not None:
                kwargs["tool_choice"] = tool_choice
        if response_format is not None:
            kwargs["response_format"] = response_format
        if self.config.extra_body:
            kwargs["extra_body"] = dict(self.config.extra_body)

        last_err: Exception | None = None
        for attempt in range(self.config.max_retries):
            try:
                resp = await self._client.chat.completions.create(**kwargs)
                return self._parse_response(resp, model)
            except BadRequestError as exc:
                # Some reasoning endpoints reject temperature / top_p / response_format.
                err_msg = str(exc).lower()
                adjusted = False
                for opt in ("temperature", "top_p", "response_format", "extra_body"):
                    if opt in kwargs and (opt in err_msg or "unsupported" in err_msg or "invalid" in err_msg):
                        kwargs.pop(opt, None)
                        adjusted = True
                if adjusted and attempt < self.config.max_retries - 1:
                    continue
                raise
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                last_err = exc
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(min(2.0 ** attempt, 8.0))
                    continue
                raise
        raise RuntimeError(f"LLM completion failed after retries: {last_err}")

    def _parse_response(self, resp: Any, requested_model: str) -> LLMResponse:
        choice = resp.choices[0]
        message = choice.message
        raw_content = message.content or ""
        reasoning = getattr(message, "reasoning_content", None) or ""
        cleaned_content, inline_think = _split_think_tags(raw_content)
        if inline_think and not reasoning:
            reasoning = inline_think

        parsed_tool_calls: list[ToolCallSpec] = []
        if getattr(message, "tool_calls", None):
            for tc in message.tool_calls:
                raw_args = tc.function.arguments or "{}"
                parsed_tool_calls.append(
                    ToolCallSpec(
                        id=tc.id,
                        name=tc.function.name,
                        arguments=_safe_parse_json_args(raw_args),
                        raw_arguments=raw_args,
                    )
                )

        usage = getattr(resp, "usage", None)
        p_tok = getattr(usage, "prompt_tokens", 0) or 0
        c_tok = getattr(usage, "completion_tokens", 0) or 0
        self.total_calls += 1
        self.total_prompt_tokens += p_tok
        self.total_completion_tokens += c_tok

        return LLMResponse(
            content=cleaned_content,
            reasoning_content=reasoning,
            tool_calls=parsed_tool_calls,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            model=getattr(resp, "model", None) or requested_model,
            finish_reason=getattr(choice, "finish_reason", None),
        )

    async def close(self) -> None:
        await self._client.close()
