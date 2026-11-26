"""Patch Hermes agent/turn_iteration_prep.py so fallback-chain hops aren't capped below chain length.

When ``agent.api_max_retries`` is low (e.g. 1 for fast failover with zero extra retry delay),
``apply_retry_restarts`` previously compared ``restart_count > max_retries`` for
``restart_with_rebuilt_messages``, aborting multi-hop chains (6-model main / 4-model cron)
after only ``max_retries`` fallback swaps with ``rebuilt_restart_limit_exceeded``.

Bounding rebuilt restarts by ``max(max_retries, len(agent._fallback_chain))`` keeps the
runaway-loop ceiling finite while letting every configured fallback entry execute in order.
"""
from __future__ import annotations

import pathlib
import sys

OLD = """    if _retry.restart_with_rebuilt_messages:
        restart_count += 1
        if restart_count > max_retries:
            # A stall/failure keeps re-escalating to the fallback chain: stop refunding the
            # iteration budget and re-issuing, or a runaway turn holds the turn lease
            # indefinitely (rebuilt restarts previously had no bound).
            _turn_exit_reason = "rebuilt_restart_limit_exceeded"
            logger.warning(
                "Rebuilt-message restart limit (%s) exceeded; ending turn instead of "
                "refunding the iteration budget indefinitely.",
                max_retries,
            )
            return _verdict("break")"""

NEW = """    if _retry.restart_with_rebuilt_messages:
        restart_count += 1
        _rebuilt_limit = max(max_retries, len(getattr(agent, "_fallback_chain", None) or ()))
        if restart_count > _rebuilt_limit:
            # A stall/failure keeps re-escalating to the fallback chain: stop refunding the
            # iteration budget and re-issuing, or a runaway turn holds the turn lease
            # indefinitely (rebuilt restarts previously had no bound).
            _turn_exit_reason = "rebuilt_restart_limit_exceeded"
            logger.warning(
                "Rebuilt-message restart limit (%s) exceeded; ending turn instead of "
                "refunding the iteration budget indefinitely.",
                _rebuilt_limit,
            )
            return _verdict("break")"""


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: apply_failover_hop_limit_patch.py <path/to/agent/turn_iteration_prep.py>")
    target = pathlib.Path(sys.argv[1])
    src = target.read_text(encoding="utf-8")
    if "_rebuilt_limit = max(max_retries" in src:
        print(f"{target}: failover hop limit patch already applied")
        return
    if OLD not in src:
        raise SystemExit(f"ERROR: expected rebuilt-restart block not found in {target}")
    target.write_text(src.replace(OLD, NEW, 1), encoding="utf-8")
    print(f"{target}: failover hop limit patch applied cleanly")


if __name__ == "__main__":
    main()
