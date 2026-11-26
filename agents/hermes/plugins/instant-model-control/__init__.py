"""Instant model control plugin for Hermes (CLI, Telegram, Discord).

Provides:
1. Immediate natural-language command switching ("use neon", "switch to hydrogen",
   "xài argon", "đổi sang flash", etc.) on the current session before or during a turn.
2. Tool `switch_active_model` so the agent can switch models on the go without delay
   during multi-step execution.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

# Canonical model targets aligned with ~/.hermes/config.yaml:
# - Primary default: aistudio2api / gemini-4-neon-xhigh
# - Plain neon / hydrogen / flash aliases point to aistudio2api first
# - Every Neon or Hydrogen call through agy-gateway uses xhigh (except cron)
# - Argon stays explicit-only and unchanged on agy-gateway
_MODEL_TARGETS: Dict[str, Tuple[str, str, str]] = {
    "neon": ("aistudio2api", "gemini-4-neon-xhigh", "http://127.0.0.1:2048/v1"),
    "neon-xhigh": ("aistudio2api", "gemini-4-neon-xhigh", "http://127.0.0.1:2048/v1"),
    "neon-high": ("aistudio2api", "gemini-4-neon-high", "http://127.0.0.1:2048/v1"),
    "agy-neon": ("agy-gateway", "gemini-4-neon-xhigh", "https://agy.hh18.dpdns.org/v1"),
    "hydrogen": ("aistudio2api", "gemini-4-hydrogen-high", "http://127.0.0.1:2048/v1"),
    "hydrogen-high": ("aistudio2api", "gemini-4-hydrogen-high", "http://127.0.0.1:2048/v1"),
    "hydrogen-med": ("aistudio2api", "gemini-4-hydrogen-medium", "http://127.0.0.1:2048/v1"),
    "agy-hydrogen": ("agy-gateway", "gemini-4-hydrogen-xhigh", "https://agy.hh18.dpdns.org/v1"),
    "agy-hydrogen-med": ("agy-gateway", "gemini-4-hydrogen-medium", "https://agy.hh18.dpdns.org/v1"),
    "flash": ("aistudio2api", "gemini-3.8-flash-high", "http://127.0.0.1:2048/v1"),
    "flash-high": ("aistudio2api", "gemini-3.8-flash-high", "http://127.0.0.1:2048/v1"),
    "agy-flash": ("agy-gateway", "gemini-3.8-flash-high", "https://agy.hh18.dpdns.org/v1"),
    "argon": ("agy-gateway", "gemini-4-argon-high", "https://agy.hh18.dpdns.org/v1"),
    "argon-high": ("agy-gateway", "gemini-4-argon-high", "https://agy.hh18.dpdns.org/v1"),
    "agy-argon": ("agy-gateway", "gemini-4-argon-high", "https://agy.hh18.dpdns.org/v1"),
}

_PROVIDER_KEY_ENV: Dict[str, str] = {
    "aistudio2api": "AISTUDIO2API_API_KEY",
    "agy-gateway": "AGY_GATEWAY_API_KEY",
}

_MODEL_EFFORT: Dict[str, str] = {
    "gemini-4-neon-xhigh": "xhigh",
    "gemini-4-neon-high": "high",
    "gemini-4-hydrogen-xhigh": "xhigh",
    "gemini-4-hydrogen-high": "high",
    "gemini-4-hydrogen-medium": "medium",
    "gemini-3.8-flash-high": "high",
    "gemini-4-argon-high": "high",
}

_SWITCH_PATTERNS = [
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:agy[\s-]+)?(?:gemini[\s-]+4[\s-]+)?neon(?:\s*[- ]\s*(?:xhigh|high))?\b", re.I), "neon"),
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:agy[\s-]+)?(?:gemini[\s-]+4[\s-]+)?hydrogen(?:\s*[- ]\s*(?:xhigh|high|medium|med))?\b", re.I), "hydrogen"),
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:agy[\s-]+)?(?:gemini[\s-]+4[\s-]+)?argon(?:\s*[- ]\s*high)?\b", re.I), "argon"),
    (re.compile(r"\b(?:use|switch(?:\s+to)?|change(?:\s+to)?|run(?:\s+on)?|dùng|xài|chuyển(?:\s+sang)?|đổi(?:\s+sang)?)\s+(?:agy[\s-]+)?(?:gemini[\s-]+3\.8[\s-]+)?flash(?:\s*[- ]\s*high)?\b", re.I), "flash"),
]


def _resolve_target(name: str, provider_override: Optional[str] = None) -> Tuple[str, str, str]:
    raw = (name or "").strip().lower()
    if "/" in raw:
        prov, mod = raw.split("/", 1)
        prov = prov.strip()
        mod = mod.strip()
        if prov in ("agy", "agy-gateway", "antigravity", "antigravity-manager"):
            prov = "agy-gateway"
            base_url = "https://agy.hh18.dpdns.org/v1"
        else:
            prov = "aistudio2api"
            base_url = "http://127.0.0.1:2048/v1"
        if prov == "agy-gateway":
            if mod in ("neon", "gemini-4-neon", "gemini-4-neon-high", "gemini-4-neon-xhigh"):
                mod = "gemini-4-neon-xhigh"
            elif mod in ("hydrogen", "gemini-4-hydrogen", "gemini-4-hydrogen-high", "gemini-4-hydrogen-xhigh"):
                mod = "gemini-4-hydrogen-xhigh"
            elif mod in ("hydrogen-med", "gemini-4-hydrogen-medium"):
                mod = "gemini-4-hydrogen-medium"
            elif mod in ("flash", "gemini-3.8-flash", "gemini-3.8-flash-high"):
                mod = "gemini-3.8-flash-high"
            elif mod in ("argon", "gemini-4-argon", "gemini-4-argon-high"):
                mod = "gemini-4-argon-high"
        else:
            if mod in ("neon", "gemini-4-neon", "gemini-4-neon-xhigh"):
                mod = "gemini-4-neon-xhigh"
            elif mod in ("neon-high", "gemini-4-neon-high"):
                mod = "gemini-4-neon-high"
            elif mod in ("hydrogen", "gemini-4-hydrogen", "gemini-4-hydrogen-high"):
                mod = "gemini-4-hydrogen-high"
            elif mod in ("hydrogen-med", "gemini-4-hydrogen-medium"):
                mod = "gemini-4-hydrogen-medium"
            elif mod in ("flash", "gemini-3.8-flash", "gemini-3.8-flash-high"):
                mod = "gemini-3.8-flash-high"
            elif mod in ("argon", "gemini-4-argon", "gemini-4-argon-high"):
                prov = "agy-gateway"
                base_url = "https://agy.hh18.dpdns.org/v1"
                mod = "gemini-4-argon-high"
        return prov, mod, base_url

    if raw in _MODEL_TARGETS:
        prov, mod, base_url = _MODEL_TARGETS[raw]
    elif "neon" in raw:
        if "agy" in raw or "antigravity" in raw:
            prov, mod, base_url = _MODEL_TARGETS["agy-neon"]
        elif "high" in raw and "xhigh" not in raw:
            prov, mod, base_url = _MODEL_TARGETS["neon-high"]
        else:
            prov, mod, base_url = _MODEL_TARGETS["neon"]
    elif "hydrogen" in raw:
        if "agy" in raw or "antigravity" in raw:
            if "med" in raw:
                prov, mod, base_url = _MODEL_TARGETS["agy-hydrogen-med"]
            else:
                prov, mod, base_url = _MODEL_TARGETS["agy-hydrogen"]
        elif "med" in raw:
            prov, mod, base_url = _MODEL_TARGETS["hydrogen-med"]
        else:
            prov, mod, base_url = _MODEL_TARGETS["hydrogen"]
    elif "argon" in raw:
        prov, mod, base_url = _MODEL_TARGETS["argon"]
    elif "flash" in raw:
        if "agy" in raw or "antigravity" in raw:
            prov, mod, base_url = _MODEL_TARGETS["agy-flash"]
        else:
            prov, mod, base_url = _MODEL_TARGETS["flash"]
    else:
        raise ValueError(
            f"Unknown model alias '{name}'. Use one of: neon, neon-high, agy-neon, "
            f"hydrogen, hydrogen-med, agy-hydrogen, agy-hydrogen-med, flash, agy-flash, argon."
        )

    if provider_override:
        ov = provider_override.strip().lower()
        if ov in ("agy", "agy-gateway", "antigravity", "antigravity-manager"):
            prov = "agy-gateway"
            base_url = "https://agy.hh18.dpdns.org/v1"
            if mod in ("gemini-4-neon-high", "gemini-4-neon-xhigh"):
                mod = "gemini-4-neon-xhigh"
            elif mod in ("gemini-4-hydrogen-high", "gemini-4-hydrogen-xhigh"):
                mod = "gemini-4-hydrogen-xhigh"
        elif ov in ("aistudio", "aistudio2api"):
            if "argon" not in mod:
                prov = "aistudio2api"
                base_url = "http://127.0.0.1:2048/v1"
                if mod == "gemini-4-hydrogen-xhigh":
                    mod = "gemini-4-hydrogen-high"

    return prov, mod, base_url


def _get_api_key(provider: str) -> str:
    env_var = _PROVIDER_KEY_ENV.get(provider, "AISTUDIO2API_API_KEY")
    val = os.getenv(env_var, "").strip()
    if val:
        return val
    env_path = os.path.expanduser("~/.hermes/.env")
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
    effort = _MODEL_EFFORT.get(model, "high")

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
            use_agy = "agy" in matched or "antigravity" in matched
            if alias == "neon":
                if use_agy:
                    return "agy-neon"
                if "high" in matched and "xhigh" not in matched:
                    return "neon-high"
                return "neon"
            if alias == "hydrogen":
                if use_agy:
                    return "agy-hydrogen-med" if "med" in matched else "agy-hydrogen"
                return "hydrogen-med" if "med" in matched else "hydrogen"
            if alias == "flash":
                return "agy-flash" if use_agy else "flash"
            return alias
    return None


def register(ctx) -> None:
    """Register switch_active_model tool and pre-turn natural-language switcher."""

    schema = {
        "name": "switch_active_model",
        "description": (
            "Immediately switch the active Hermes session's LLM model mid-turn or between steps "
            "without delay. Plain neon, hydrogen, and flash target aistudio2api first "
            "(neon=gemini-4-neon-xhigh, hydrogen=gemini-4-hydrogen-high, flash=gemini-3.8-flash-high); "
            "agy-neon and agy-hydrogen target agy-gateway at xhigh; argon stays explicit-only on agy-gateway."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": (
                        "Target model alias: 'neon', 'neon-high', 'agy-neon', "
                        "'hydrogen', 'hydrogen-med', 'agy-hydrogen', 'agy-hydrogen-med', "
                        "'flash', 'agy-flash', or 'argon' (explicit user request only)."
                    ),
                },
                "provider": {
                    "type": "string",
                    "description": "Optional provider override: 'aistudio2api' or 'agy-gateway'.",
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
        # Check the latest user message for an explicit natural-language switch directive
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
