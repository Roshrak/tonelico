---
name: hermes-gateway-diagnostics
description: "Use when debugging Hermes gateway drops, streaming, auth."
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [hermes, gateway, telegram, discord, streaming, diagnostics]
    category: devops
---

# Hermes Gateway Diagnostics (Drops, Live Updates, Channel Gates)

Procedure for triaging dropped Hermes gateway turns, missing live-update bubbles on Telegram, and Discord slash-command authorization alerts without guesswork or disruptive restarts.

## 1. Triage Dropped Turns
1. Inspect `~/.hermes/logs/gateway.log` and `~/.hermes/logs/agent.log` around the inbound message timestamp before changing any configuration.
2. Distinguish the three common abort mechanisms in logs:
   - **Planned or systemd restart (`SIGTERM`)**: Look for `Received SIGTERM as a planned gateway stop` / `Drain timed out`. Any turn in flight during `systemctl --user restart hermes-gateway` is terminated and emits the retry notice.
   - **Explicit `/stop` interrupt**: Look for `Invalidated run generation ... (stop_command)` or `Interrupt requested (hard)`.
   - **Upstream failure before first emission**: Look for provider errors or timeouts in `agent.log` before any tool call or text delta is streamed.
3. Check `~/.hermes/logs/errors.log` for repeated proxy/WAF failures before escalating to live probe requests.

## 2. Verify Telegram Live Updates & Progress Bubbles
1. Inspect the active display and Telegram streaming keys in `~/.hermes/config.yaml`:
   - `display.gateway.telegram.tool_progress` (`all` vs `off`), `thinking_progress`, and `cleanup_progress`
   - `telegram.streaming`
2. Account for how `cleanup_progress` and upstream latency shape visible output:
   - **Pitfall:** With `cleanup_progress: true`, tool/thinking progress bubbles appear only while tools execute and are deleted as soon as the final reply is sent — checking chat history after a turn finishes makes it look as though no live updates ran.
   - **Pitfall:** Streaming drafts and progress bubbles start only after the upstream model emits its first text delta or tool call; if the primary endpoint stalls before first token (for example during retries or cooldowns), Telegram stays silent until failover succeeds.
3. Confirm the installed `python-telegram-bot` supports `Bot.send_message_draft` when verifying draft-streaming capability.

## 3. Triage Discord `"Unauthorized Discord slash attempt"` Alerts
1. Read the rejection `reason` in `~/.hermes/logs/gateway.log` (and the forwarded Telegram alert) before altering `DISCORD_ALLOWED_USERS`.
2. Distinguish user rejection from channel isolation:
   - If the user ID is already present in `DISCORD_ALLOWED_USERS` and the log shows `reason='channel not in DISCORD_ALLOWED_CHANNELS'`, the slash command was invoked in a channel/thread outside the gateway's allowlist (for example, a co-op channel managed by a separate bot service such as `claude-discord-coop`).
   - **Pitfall:** Never blindly add a shared or co-op channel ID to `DISCORD_ALLOWED_CHANNELS` in `~/.hermes/.env` — doing so causes `hermes-gateway` to process mentions and replies in that channel and collide with the other bot. Confirm whether channel isolation is intentional first, or direct slash commands to the gateway's dedicated channel.

## 4. Reloading or Restarting `hermes-gateway.service` Safely
1. **Graceful reload (preferred after config/plugin/prompt edits):** Run `systemctl --user reload hermes-gateway.service`, which sends `SIGUSR1` to arm a drain-and-restart. The gateway finishes active local sessions before exiting so systemd relaunches it onto the updated configuration without killing in-flight turns; verify the drain/reload lines in `journalctl --user -u hermes-gateway.service` and `~/.hermes/logs/gateway.log`.
2. **Immediate hard restart from inside the gateway:**
   - **Pitfall (Gateway self-protection guard):** Commands that restart or terminate `hermes-gateway.service` (`systemctl --user restart hermes-gateway.service`, `kill -TERM <pid>`, including deferred `systemd-run --user` timers) are blocked when invoked from inside a running gateway session. Do not loop trying alternate kill/timer workarounds — arm the graceful `reload` (`SIGUSR1`) or instruct the user to run `systemctl --user restart hermes-gateway.service` from a local terminal outside the gateway.
