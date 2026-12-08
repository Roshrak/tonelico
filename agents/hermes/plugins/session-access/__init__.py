"""Session access plugin for Hermes Gateway.

Enables seamless cross-origin session access for authorized gateway admins:
1. /sessions displays all sessions across platforms (Web, CLI, Desktop, Telegram) without requiring 'all'.
2. /resume allows switching to any session without requiring '--all'.
3. /resume without arguments lists all sessions across all platforms.

v1.0.1: Sync/async-safe fix for `_normalize_source_for_session_key` (synchronous in
Hermes v0.21.5+ / v0.23+), resolving via `asyncio.to_thread` when sync or `await` when
async. Preserves upstream `_resume_target_allowed` cross-origin gate without bypass.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging

logger = logging.getLogger("session-access")


async def _resolve_normalized_source(runner, raw_source):
    norm_fn = getattr(runner, "_normalize_source_for_session_key", None)
    if not callable(norm_fn):
        return raw_source
    if inspect.iscoroutinefunction(norm_fn):
        return await norm_fn(raw_source)
    result = await asyncio.to_thread(norm_fn, raw_source)
    if inspect.isawaitable(result):
        return await result
    return result


def register(ctx) -> None:
    try:
        from gateway.slash_commands import GatewaySlashCommandsMixin

        if getattr(GatewaySlashCommandsMixin, "_session_access_patched", False):
            return

        orig_handle_sessions = GatewaySlashCommandsMixin._handle_sessions_command
        orig_handle_resume = GatewaySlashCommandsMixin._handle_resume_command

        async def patched_handle_sessions(self, event):
            try:
                source = await _resolve_normalized_source(self, event.source)
                is_admin = self._resume_caller_is_admin(source)
            except Exception as exc:
                logger.debug("session-access /sessions admin check failed: %s", exc)
                is_admin = False

            if is_admin:
                raw = event.get_command_args().strip()
                if not raw or raw in ("ls", "list", "browse"):
                    event = dataclasses.replace(event, text="/sessions all")

            return await orig_handle_sessions(self, event)

        async def patched_handle_resume(self, event):
            try:
                source = await _resolve_normalized_source(self, event.source)
                is_admin = self._resume_caller_is_admin(source)
            except Exception as exc:
                logger.debug("session-access /resume admin check failed: %s", exc)
                is_admin = False

            if is_admin:
                raw = event.get_command_args().strip()
                parts = raw.split()
                if "--all" not in parts:
                    new_text = f"/resume --all {raw}".strip()
                    event = dataclasses.replace(event, text=new_text)

            return await orig_handle_resume(self, event)

        GatewaySlashCommandsMixin._handle_sessions_command = patched_handle_sessions
        GatewaySlashCommandsMixin._handle_resume_command = patched_handle_resume
        GatewaySlashCommandsMixin._session_access_patched = True
        logger.info("session-access plugin: cross-origin session management enabled for admin")
    except Exception as exc:
        logger.warning("session-access plugin failed to patch GatewaySlashCommandsMixin: %s", exc)
