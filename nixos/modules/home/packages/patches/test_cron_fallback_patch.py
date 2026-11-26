"""Unit test for Hermes 0.23.4 cron.fallback_providers patch."""
from __future__ import annotations

import cron.scheduler as sched


def test_unpinned_uses_cron_fallback_providers() -> None:
    cfg = {
        "fallback_providers": [
            {"provider": "agy-gateway", "model": "gemini-4-neon-xhigh"},
        ],
        "cron": {
            "model": "gemini-4-hydrogen-medium",
            "model_provider": "aistudio2api",
            "fallback_providers": [
                {"provider": "agy-gateway", "model": "gemini-4-hydrogen-medium"},
                {"provider": "aistudio2api", "model": "gemini-3.8-flash-high"},
                {"provider": "agy-gateway", "model": "gemini-3.8-flash-high"},
            ],
        },
    }
    unpinned_job = {"id": "j1", "name": "cleanup"}
    chain = sched._job_fallback_chain(unpinned_job, cfg)
    assert chain is not None, "Expected cron fallback chain for unpinned job"
    got = [(e["provider"], e["model"]) for e in chain]
    expected = [
        ("agy-gateway", "gemini-4-hydrogen-medium"),
        ("aistudio2api", "gemini-3.8-flash-high"),
        ("agy-gateway", "gemini-3.8-flash-high"),
    ]
    assert got == expected, f"Expected {expected}, got {got}"


def test_pinned_job_gets_no_fallback() -> None:
    cfg = {
        "fallback_providers": [
            {"provider": "agy-gateway", "model": "gemini-4-neon-xhigh"},
        ],
        "cron": {
            "fallback_providers": [
                {"provider": "agy-gateway", "model": "gemini-4-hydrogen-medium"},
            ],
        },
    }
    pinned_job = {"id": "j2", "name": "pinned", "model": "gemini-4-argon-high"}
    chain = sched._job_fallback_chain(pinned_job, cfg)
    assert not chain, f"Pinned job must receive no fallback chain, got {chain!r}"


def test_unpinned_falls_back_to_global_when_cron_list_omitted() -> None:
    cfg = {
        "fallback_providers": [
            {"provider": "agy-gateway", "model": "gemini-4-neon-xhigh"},
        ],
        "cron": {"model": "gemini-4-hydrogen-medium"},
    }
    unpinned_job = {"id": "j3", "name": "global"}
    chain = sched._job_fallback_chain(unpinned_job, cfg)
    got = [(e["provider"], e["model"]) for e in (chain or [])]
    assert got == [("agy-gateway", "gemini-4-neon-xhigh")], f"Unexpected fallback: {got}"


def test_explicit_empty_cron_fallback_disables_global_fallback() -> None:
    cfg = {
        "fallback_providers": [
            {"provider": "agy-gateway", "model": "gemini-4-neon-xhigh"},
        ],
        "cron": {"fallback_providers": []},
    }
    unpinned_job = {"id": "j4", "name": "empty"}
    chain = sched._job_fallback_chain(unpinned_job, cfg)
    assert not chain, f"Expected no fallback chain, got {chain!r}"


def test_rebuilt_restart_allows_full_fallback_chain() -> None:
    from types import SimpleNamespace
    from agent.turn_iteration_prep import apply_retry_restarts

    class _DummyBudget:
        def __init__(self) -> None:
            self.refunds = 0

        def refund(self) -> None:
            self.refunds += 1

    agent = SimpleNamespace(
        _fallback_chain=[{"provider": "p", "model": f"m{i}"} for i in range(5)],
        iteration_budget=_DummyBudget(),
    )
    retry = SimpleNamespace(
        restart_with_redirected_messages=False,
        restart_with_compressed_messages=False,
        restart_with_rebuilt_messages=True,
        restart_with_length_continuation=False,
    )
    # With max_retries=1 and 5 fallback entries, hops 1..5 must continue and hop 6 must break.
    for hop in range(5):
        retry.restart_with_rebuilt_messages = True
        verdict = apply_retry_restarts(
            agent,
            _retry=retry,
            response=None,
            interrupted=False,
            messages=[],
            conversation_history=[],
            user_message="ping",
            api_kwargs={},
            current_turn_user_idx=0,
            final_response=None,
            retry_count=0,
            max_retries=1,
            api_call_count=1,
            restart_count=hop,
            length_continue_retries=0,
            _preflight_compression_blocked=True,
            _turn_exit_reason=None,
        )
        assert verdict.action == "continue", f"Expected continue at hop {hop + 1}, got {verdict.action}"
    retry.restart_with_rebuilt_messages = True
    verdict_end = apply_retry_restarts(
        agent,
        _retry=retry,
        response=None,
        interrupted=False,
        messages=[],
        conversation_history=[],
        user_message="ping",
        api_kwargs={},
        current_turn_user_idx=0,
        final_response=None,
        retry_count=0,
        max_retries=1,
        api_call_count=1,
        restart_count=5,
        length_continue_retries=0,
        _preflight_compression_blocked=False,
        _turn_exit_reason=None,
    )
    assert verdict_end.action == "break" and verdict_end._turn_exit_reason == "rebuilt_restart_limit_exceeded"


if __name__ == "__main__":
    test_unpinned_uses_cron_fallback_providers()
    test_pinned_job_gets_no_fallback()
    test_unpinned_falls_back_to_global_when_cron_list_omitted()
    test_explicit_empty_cron_fallback_disables_global_fallback()
    test_rebuilt_restart_allows_full_fallback_chain()
    print("ALL cron.fallback_providers + failover hop limit TESTS PASSED")
