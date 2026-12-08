"""Vision Pool & Screenshot Guard plugin for Hermes.

Enforces Roshrak's standing anti-ban invariants:
1. NEVER allow `vision_analyze` to hit `agy.hh18.dpdns.org` / `:8045` (Antigravity pool).
2. Serialize concurrent `vision_analyze` calls (1 in flight at a time, minimum spacing)
   and cap redundant screenshot vision bursts per turn so parallel bursts like
   `precheck_edp.png` + `precheck_hdmi.png` 0.45s apart can never happen again.
3. Auto-downscale oversized local PNG screenshots (> 700 KB) to <= 1280px JPEG in
   `~/.hermes/cache/scratch/` so 2.5 MB raw `grim` frames are never sent over the wire.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

_VISION_LOCK = threading.Lock()
_LAST_VISION_TS = 0.0
_TURN_COUNTS: dict[str, int] = {}
_MIN_SPACING_SEC = 1.2
_MAX_VISION_PER_TURN = 3
_DOWNSCALE_THRESHOLD_BYTES = 700_000
_SCRATCH_DIR = Path.home() / ".hermes" / "cache" / "scratch"


def _is_forbidden_agy_url(url: str) -> bool:
    u = str(url or "").lower()
    return "agy.hh18.dpdns.org" in u or ":8045" in u or "antigravity" in u


def _resolve_active_vision_target() -> tuple[str, str]:
    try:
        from hermes_cli.config import load_config
        cfg = load_config() or {}
        aux = (cfg.get("auxiliary") or {}).get("vision") or {}
        prov = str(aux.get("provider") or "auto").strip().lower()
        base = str(aux.get("base_url") or "").strip()
        if not base and prov not in ("", "auto", "main"):
            p_entry = (cfg.get("providers") or {}).get(prov) or {}
            base = str(p_entry.get("api") or p_entry.get("base_url") or "").strip()
        if prov in ("", "auto", "main"):
            m_prov = str((cfg.get("model") or {}).get("provider") or "").strip().lower()
            p_entry = (cfg.get("providers") or {}).get(m_prov) or {}
            base = str(p_entry.get("api") or p_entry.get("base_url") or "").strip()
            return m_prov, base
        return prov, base
    except Exception:
        return "unknown", ""


def _maybe_downscale_image(image_url: str) -> str | None:
    """If image_url is a local file > 700 KB, compress to <=1280px JPEG in scratch."""
    if not image_url or image_url.startswith(("http://", "https://", "data:")):
        return None
    src = Path(os.path.expanduser(image_url))
    if not src.is_file():
        return None
    try:
        size = src.stat().st_size
    except OSError:
        return None
    if size <= _DOWNSCALE_THRESHOLD_BYTES:
        return None
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    _SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(f"{src}:{size}:{src.stat().st_mtime_ns}".encode()).hexdigest()[:12]
    out = _SCRATCH_DIR / f"vguard_{src.stem[:24]}_{digest}.jpg"
    if out.is_file() and out.stat().st_size > 0:
        return str(out)
    try:
        res = subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src),
                "-frames:v", "1",
                "-vf", "scale='min(1280,iw)':-2",
                "-q:v", "5",
                str(out),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        if res.returncode == 0 and out.is_file() and 0 < out.stat().st_size < size:
            return str(out)
    except Exception:
        pass
    return None


def _on_pre_tool_call(
    tool_name: str = "",
    args: dict[str, Any] | None = None,
    turn_id: str = "",
    session_id: str = "",
    **_: Any,
) -> dict[str, Any] | None:
    if tool_name != "vision_analyze":
        return None

    # 1. Hard pool check: NEVER let vision_analyze fire against agy.hh18.dpdns.org / :8045.
    prov, base_url = _resolve_active_vision_target()
    if prov in ("agy-gateway", "antigravity") or _is_forbidden_agy_url(base_url):
        return {
            "action": "block",
            "message": (
                f"BLOCKED by vision-pool-guard: auxiliary.vision resolves to forbidden Antigravity pool "
                f"({prov} / {base_url}). Vision/OCR/image calls must ONLY use aistudio2api "
                f"(https://aistudio.hh18.dpdns.org/v1) or local gemini-web2api (http://127.0.0.1:8007/v1)."
            ),
        }

    # 2. Enforce per-turn burst cap & serialize overlapping vision_analyze calls.
    global _LAST_VISION_TS
    turn_key = f"{session_id}:{turn_id}" if (session_id or turn_id) else "global"
    with _VISION_LOCK:
        if len(_TURN_COUNTS) > 256:
            _TURN_COUNTS.clear()
        count = _TURN_COUNTS.get(turn_key, 0) + 1
        if count > _MAX_VISION_PER_TURN:
            return {
                "action": "block",
                "message": (
                    f"BLOCKED by vision-pool-guard: exceeded {_MAX_VISION_PER_TURN} vision_analyze calls "
                    f"in one turn. Use non-visual layers first (cu desktop windows/state, cu browser text/eval, "
                    f"app logs, or cu desktop screenshot --ocr / paddleocr) instead of vision loops."
                ),
            }
        _TURN_COUNTS[turn_key] = count
        now = time.monotonic()
        wait = _MIN_SPACING_SEC - (now - _LAST_VISION_TS)
        if wait > 0:
            time.sleep(wait)
        _LAST_VISION_TS = time.monotonic()

    # 3. Downscale oversized local screenshots (>700 KB) unless a pixel crop `region` is requested
    # (cropping coordinates are in ORIGINAL image pixel space).
    if isinstance(args, dict) and not args.get("region"):
        img = str(args.get("image_url") or "")
        smaller = _maybe_downscale_image(img)
        if smaller:
            return {"action": "modify", "args": {"image_url": smaller}}

    return None


def register(ctx: Any) -> None:
    ctx.register_hook("pre_tool_call", _on_pre_tool_call)
