"""Patch Hermes 0.23.4 cron/scheduler.py for cron-only fallback_providers."""
from __future__ import annotations

import pathlib
import sys

TARGET_OLD = '''def _job_fallback_chain(job: dict, cfg: Any) -> Optional[list]:
    """The fallback chain this job may walk, at credential resolution AND mid-run (#100437).

    A pinned job never borrows the global ``fallback_providers`` chain, the same rule a pinned
    ``delegate_task`` child follows (``scoped_fallback_chain``): a chain entry is a different
    provider and usually a different model, which is exactly what the pin ruled out. Same-provider
    credential-pool rotation is not the chain and still applies. Unpinned jobs inherit the chain.
    """
    return scoped_fallback_chain(
        get_fallback_chain(cfg), None, pinned=_job_route_pinned(job), owner="cron job")'''

TARGET_NEW = '''def _cron_fallback_chain_from_cfg(cfg: Any) -> list:
    """Resolve cron-specific ``cron.fallback_providers`` when configured, else global chain."""
    if isinstance(cfg, dict):
        cron_cfg = cfg.get("cron")
        if isinstance(cron_cfg, dict) and "fallback_providers" in cron_cfg:
            cron_raw = cron_cfg.get("fallback_providers")
            if cron_raw is not None:
                return get_fallback_chain({"fallback_providers": cron_raw})
    return get_fallback_chain(cfg)


def _job_fallback_chain(job: dict, cfg: Any) -> Optional[list]:
    """The fallback chain this job may walk, at credential resolution AND mid-run (#100437).

    A pinned job never borrows the global ``fallback_providers`` chain, the same rule a pinned
    ``delegate_task`` child follows (``scoped_fallback_chain``): a chain entry is a different
    provider and usually a different model, which is exactly what the pin ruled out. Same-provider
    credential-pool rotation is not the chain and still applies. Unpinned jobs use
    ``cron.fallback_providers`` when configured, otherwise inherit the global chain.
    """
    return scoped_fallback_chain(
        _cron_fallback_chain_from_cfg(cfg), None, pinned=_job_route_pinned(job), owner="cron job")'''

PHRASE_OLD = '''    try:
        cfg = load_config() or {}
        chain = get_fallback_chain(cfg)'''

PHRASE_NEW = '''    try:
        cfg = load_config() or {}
        chain = _cron_fallback_chain_from_cfg(cfg)'''


def patch_file(path: pathlib.Path) -> None:
    text = path.read_text(encoding="utf-8")
    if TARGET_OLD not in text:
        raise SystemExit(f"Expected _job_fallback_chain snippet not found in {path}")
    if PHRASE_OLD not in text:
        raise SystemExit(f"Expected _fallback_chain_phrase snippet not found in {path}")
    updated = text.replace(TARGET_OLD, TARGET_NEW, 1).replace(PHRASE_OLD, PHRASE_NEW, 1)
    path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: apply_cron_fallback_patch.py <path/to/cron/scheduler.py>")
    patch_file(pathlib.Path(sys.argv[1]))
