"""Instant model control plugin for Hermes (CLI, Telegram, Discord).

Provides:
1. Immediate natural-language command switching ("use neon", "switch to hydrogen",
   "xài argon", etc.) on the current session before or during a turn.
2. Tool `switch_active_model` so the agent can switch models on the go without delay
   during multi-step execution.

All model aliases route exclusively through aistudio2api (https://aistudio.hh18.dpdns.org/v1).
Default model: gemini-4-neon-medium.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_AISTUDIO_BASE_URL = "https://aistudio.hh18.dpdns.org/v1"

# Canonical model targets aligned with ~/.hermes/config.yaml (aistudio2api only):
# - Primary default: aistudio2api / gemini-4-neon-medium
_MODEL_TARGETS: Dict[str, Tuple[str, str, str]] = {
    "neon": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "neon-med": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "neon-medium": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "neon-high": ("aistudio2api", "gemini-4-neon-high", _AISTUDIO_BASE_URL),
    "neon-xhigh": ("aistudio2api", "gemini-4-neon-xhigh", _AISTUDIO_BASE_URL),
    "neon-low": ("aistudio2api", "gemini-4-neon-low", _AISTUDIO_BASE_URL),
    "aistudio": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "aistudio-neon": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "aistudio-neon-med": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "aistudio-neon-medium": ("aistudio2api", "gemini-4-neon-medium", _AISTUDIO_BASE_URL),
    "aistudio-neon-high": ("aistudio2api", "gemini-4-neon-high", _AISTUDIO_BASE_URL),
    "hydrogen": ("aistudio2api", "gemini-4-hydrogen-medium", _AISTUDIO_BASE_URL),
    "hydrogen-med": ("aistudio2api", "gemini-4-hydrogen-medium", _AISTUDIO_BASE_URL),
    "hydrogen-medium": ("aistudio2api", "gemini-4-hydrogen-medium", _AISTUDIO_BASE_URL),
    "hydrogen-high": ("aistudio2api", "gemini-4-hydrogen-high", _AISTUDIO_BASE_URL),
    "hydrogen-xhigh": ("aistudio2api", "gemini-4-hydrogen-xhigh", _AISTUDIO_BASE_URL),
    "hydrogen-low": ("aistudio2api", "gemini-4-hydrogen-low", _AISTUDIO_BASE_URL),
    "aistudio-hydrogen": ("aistudio2api", "gemini-4-hydrogen-high", _AISTUDIO_BASE_URL),
    "aistudio-hydrogen-med": ("aistudio2api", "gemini-4-hydrogen-medium", _AISTUDIO_BASE_URL),
    "argon": ("aistudio2api", "gemini-4-argon-high", _AISTUDIO_BASE_URL),
    "argon-high": ("aistudio2api", "gemini-4-argon-high", _AISTUDIO_BASE_URL),
    "argon-med": ("aistudio2api", "gemini-4-argon-medium", _AISTUDIO_BASE_URL),
    "argon-medium": ("aistudio2api", "gemini-4-argon-medium", _AISTUDIO_BASE_URL),
    "argon-low": ("aistudio2api", "gemini-4-argon-low", _AISTUDIO_BASE_URL),
    "flash": ("aistudio2api", "gemini-3.8-flash-high", _AISTUDIO_BASE_URL),
}

_PROVIDER_KEY_ENV: Dict[str, str] = {
    "aistudio2api": "AISTUDIO2API_API_KEY",
}

_MODEL_EFFORT: Dict[str, str] = {
    "gemini-4-neon-medium": "medium",
    "gemini-4-neon": "medium",
    "gemini-4-neon-low": "low",
    "gemini-4-neon-high": "high",
    "gemini-4-neon-xhigh": "xhigh",
    "gemini-4-hydrogen-medium": "medium",
    "gemini-4-hydrogen-high": "high",
    "gemini-4-hydrogen-xhigh": "xhigh",
    "gemini-4-hydrogen-low": "low",
    "gemini-4-argon-high": "high",
    "gemini-4-argon-medium": "medium",
    "gemini-4-argon-low": "low",
    "gemini-3.8-flash-high": "high",
}

_SWITCH_PATTERNS = [
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:(?:aistudio|studio)[\s-]+)?(?:gemini[\s-]+4[\s-]+)?neon(?:\s*[- ]\s*(?:xhigh|high|medium|med|low))?\b", re.I), "neon"),
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:(?:aistudio|studio)[\s-]+)?(?:gemini[\s-]+4[\s-]+)?hydrogen(?:\s*[- ]\s*(?:xhigh|high|medium|med|low))?\b", re.I), "hydrogen"),
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:(?:aistudio|studio)[\s-]+)?(?:gemini[\s-]+4[\s-]+)?argon(?:\s*[- ]\s*(?:high|medium|med|low))?\b", re.I), "argon"),
]


def _resolve_target(name: str, provider_override: Optional[str] = None) -> Tuple[str, str, str]:
    raw = (name or "").strip().lower()
    if "/" in raw:
        _, mod = raw.split("/", 1)
        raw = mod.strip()

    if raw in _MODEL_TARGETS:
        return _MODEL_TARGETS[raw]

    if "neon" in raw:
        if "xhigh" in raw:
            return _MODEL_TARGETS["neon-xhigh"]
        if "high" in raw:
            return _MODEL_TARGETS["neon-high"]
        if "low" in raw:
            return _MODEL_TARGETS["neon-low"]
        return _MODEL_TARGETS["neon"]

    if "hydrogen" in raw:
        if "xhigh" in raw:
            return _MODEL_TARGETS["hydrogen-xhigh"]
        if "high" in raw:
            return _MODEL_TARGETS["hydrogen-high"]
        if "low" in raw:
            return _MODEL_TARGETS["hydrogen-low"]
        return _MODEL_TARGETS["hydrogen"]

    if "argon" in raw:
        if "low" in raw:
            return _MODEL_TARGETS["argon-low"]
        if "med" in raw:
            return _MODEL_TARGETS["argon-med"]
        return _MODEL_TARGETS["argon"]

    if "flash" in raw:
        return _MODEL_TARGETS["flash"]

    raise ValueError(
        f"Unknown model alias '{name}'. Use one of: neon, neon-medium, neon-high, neon-xhigh, "
        f"hydrogen, hydrogen-medium, hydrogen-high, argon, argon-high, argon-medium, flash."
    )


def _get_api_key(provider: str) -> str:
    env_var = _PROVIDER_KEY_ENV.get(provider, "AISTUDIO2API_API_KEY")
    val = os.getenv(env_var, "").strip()
    if val:
        return val
    hermes_home = os.getenv("HERMES_HOME", "").strip() or os.path.expanduser("~/.hermes")
    env_path = os.path.join(hermes_home, ".env")
    if os.path.exists(env_path):
        try:
            for line in open(env_path, encoding="utf-8"):
                line = line.strip()
                if line.startswith(f"{env_var}="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return "dummy-key"


def _apply_live_switch(agent_obj: Any, target_name: str, provider_override: Optional[str] = None) -> Dict[str, Any]:
    prov, model, base_url = _resolve_target(target_name, provider_override)
    api_key = _get_api_key(prov)
    effort = _MODEL_EFFORT.get(model, "medium")

    if agent_obj is None:
        return {
            "switched": False,
            "error": "No active agent instance bound to this call.",
            "provider": prov,
            "model": model,
            "base_url": base_url,
            "reasoning_effort": effort,
        }

    # Live in-memory hot-swap of AIAgent client, model, provider, base_url, and effort
    agent_obj.provider = prov
    agent_obj.model = model
    agent_obj.base_url = base_url
    agent_obj.api_key = api_key
    if hasattr(agent_obj, "reasoning_config"):
        agent_obj.reasoning_config = {"enabled": True, "effort": effort}

    # Recreate OpenAI client with the target endpoint + key so next LLM call uses it immediately
    try:
        from openai import OpenAI
        timeout = 300.0
        agent_obj.client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
    except Exception as exc:
        logger.warning("instant-model-control: failed to rebuild OpenAI client: %s", exc)

    # Also update cached session model metadata if present
    if hasattr(agent_obj, "_primary_provider"):
        agent_obj._primary_provider = prov
    if hasattr(agent_obj, "_primary_model"):
        agent_obj._primary_model = model
    if hasattr(agent_obj, "_primary_base_url"):
        agent_obj._primary_base_url = base_url

    logger.info(
        "instant-model-control: hot-switched active session to %s/%s (effort=%s, %s)",
        prov,
        model,
        effort,
        base_url,
    )
    return {
        "switched": True,
        "provider": prov,
        "model": model,
        "base_url": base_url,
        "reasoning_effort": effort,
        "note": f"Active model switched immediately to {model} via {prov} (effort={effort}).",
    }


def _detect_natural_switch(message: str) -> Optional[str]:
    if not message or len(message) > 500:
        return None
    for pat, alias in _SWITCH_PATTERNS:
        m = pat.search(message)
        if m:
            matched = m.group(0).lower()
            if alias == "neon":
                if "xhigh" in matched:
                    return "neon-xhigh"
                if "high" in matched:
                    return "neon-high"
                if "low" in matched:
                    return "neon-low"
                return "neon"
            if alias == "hydrogen":
                if "xhigh" in matched:
                    return "hydrogen-xhigh"
                if "high" in matched:
                    return "hydrogen-high"
                if "low" in matched:
                    return "hydrogen-low"
                return "hydrogen"
            if alias == "argon":
                if "low" in matched:
                    return "argon-low"
                if "med" in matched:
                    return "argon-med"
                return "argon"
            return alias
    return None


def register(ctx) -> None:
    """Register switch_active_model tool and pre-turn natural-language switcher."""

    schema = {
        "name": "switch_active_model",
        "description": (
            "Immediately switch the active Hermes session's LLM model mid-turn or between steps "
            "without delay. All models route through aistudio2api (https://aistudio.hh18.dpdns.org/v1): "
            "neon=gemini-4-neon-medium (default), neon-high=gemini-4-neon-high, neon-xhigh=gemini-4-neon-xhigh, "
            "hydrogen=gemini-4-hydrogen-medium, hydrogen-high=gemini-4-hydrogen-high, "
            "argon=gemini-4-argon-high, argon-med=gemini-4-argon-medium."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": (
                        "Target model alias: 'neon', 'neon-medium', 'neon-high', 'neon-xhigh', 'neon-low', "
                        "'hydrogen', 'hydrogen-medium', 'hydrogen-high', 'argon', 'argon-high', 'argon-medium', or 'flash'."
                    ),
                },
                "provider": {
                    "type": "string",
                    "description": "Optional provider (aistudio2api).",
                },
                "reason": {
                    "type": "string",
                    "description": "Brief reason for switching (e.g. 'user command').",
                },
            },
            "required": ["model"],
        },
    }

    def _tool_handler(args: Dict[str, Any], **kwargs: Any) -> str:
        import json

        model = args.get("model", "")
        provider = args.get("provider")
        agent_obj = kwargs.get("agent")
        if agent_obj is None:
            agent_obj = _CURRENT_AGENT.get("agent")
        try:
            res = _apply_live_switch(agent_obj, model, provider)
        except Exception as exc:
            res = {"switched": False, "error": str(exc)}
        return json.dumps(res, ensure_ascii=False)

    _CURRENT_AGENT: Dict[str, Any] = {"agent": None}

    def _on_pre_llm_call(*, agent: Any = None, messages: Any = None, **kwargs: Any) -> None:
        if agent is not None:
            _CURRENT_AGENT["agent"] = agent
        if not messages or agent is None:
            return
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, list):
                    content = " ".join(
                        p.get("text", "") for p in content if isinstance(p, dict)
                    )
                if isinstance(content, str):
                    target = _detect_natural_switch(content)
                    if target:
                        prov, mod, _ = _resolve_target(target)
                        if getattr(agent, "model", None) != mod or getattr(agent, "provider", None) != prov:
                            _apply_live_switch(agent, target)
                break

    ctx.register_tool(
        name="switch_active_model",
        toolset="model_control",
        schema=schema,
        handler=_tool_handler,
    )
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
