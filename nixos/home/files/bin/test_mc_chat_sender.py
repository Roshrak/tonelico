import atexit
import io
import json
import logging
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from unittest import mock

_TEST_STATE_DIR = tempfile.TemporaryDirectory(prefix="mc-sender-test-state-")
os.environ.setdefault("MC_CHAT_RESPONDER_LOG", os.path.join(_TEST_STATE_DIR.name, "mc_chat_responder.log"))
os.environ.setdefault("MC_CHAT_RESPONDER_DEBUG_DIR", os.path.join(_TEST_STATE_DIR.name, "debug"))


def _cleanup_test_state_dir() -> None:
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        base = getattr(handler, "baseFilename", "")
        if base and base.startswith(_TEST_STATE_DIR.name):
            root_logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
    _TEST_STATE_DIR.cleanup()


atexit.register(_cleanup_test_state_dir)

BIN_DIR = os.path.dirname(os.path.abspath(__file__))
if BIN_DIR not in sys.path:
    sys.path.insert(0, BIN_DIR)

import mc_chat_responder as mcr


def _make_rgb_canvas(width: int, height: int, fill=(140, 160, 180)) -> bytearray:
    r, g, b = fill
    row = bytes((r, g, b)) * width
    return bytearray(row * height)


def _draw_chat_bar(buf: bytearray, width: int, height: int, scale: int = 2, cursor: bool = True) -> None:
    """Paint Minecraft's ChatScreen bottom input bar (4*scale..w-4*scale, h-14*s..h-2*s) and optional '_' cursor."""
    y_top = height - 14 * scale
    y_bot = height - 2 * scale
    x_left = 2 * scale
    x_right = width - 2 * scale
    for y in range(y_top, y_bot):
        base = y * width * 3
        for x in range(x_left, x_right):
            idx = base + x * 3
            # 50% translucent black over scene
            buf[idx] //= 2
            buf[idx + 1] //= 2
            buf[idx + 2] //= 2
    if cursor:
        # White underscore '_' glyph at far left of chat bar (rows y_top+9*s..y_top+10*s, cols x_left+2*s..x_left+7*s)
        for y in range(y_top + 9 * scale, min(y_bot, y_top + 10 * scale)):
            base = y * width * 3
            for x in range(x_left + 2 * scale, min(x_right, x_left + 7 * scale)):
                idx = base + x * 3
                buf[idx] = 224
                buf[idx + 1] = 224
                buf[idx + 2] = 224


def _dim_full_screen(buf: bytearray, factor: float = 0.35) -> None:
    for i in range(len(buf)):
        buf[i] = int(buf[i] * factor)


def _write_png_rgb(path: str, width: int, height: int, rgb_bytes: bytes | bytearray) -> None:
    """Encode an 8-bit RGB PNG using only Python stdlib (struct + zlib)."""
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # filter type 0 (None)
        raw_rows.extend(rgb_bytes[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw_rows))) + _chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


class FakeDesktopHarness:
    """Fake compositor window list, fake screenshot/OCR producer, fake uinput runner, and fake latest.log."""

    def __init__(self, tmpdir: str, mc_initially_focused: bool = False):
        self.tmpdir = tmpdir
        self.log_path = os.path.join(tmpdir, "latest.log")
        with open(self.log_path, "w", encoding="utf-8") as fh:
            fh.write("[20:00:00] [Render thread/INFO]: [System] [CHAT] <wrb3> hey rosh\n")

        self.context = {
            "session_id": "test-session-1",
            "kind": "sway",
            "proof": "sway-sock-test",
            "env": {"WAYLAND_DISPLAY": "wayland-1"},
        }
        self.mc_window_id = 42
        self.other_window_id = 7
        self.windows = [
            {
                "id": self.other_window_id,
                "app_id": "kitty",
                "pid": 1111,
                "title": "kitty",
                "is_focused": not mc_initially_focused,
                "rect": {"x": 0, "y": 0, "width": 1920, "height": 1200},
            },
            {
                "id": self.mc_window_id,
                "app_id": "com.mojang.minecraft",
                "pid": 2222,
                "title": "Minecraft 1.21.11",
                "is_focused": mc_initially_focused,
                "rect": {"x": 1920, "y": 0, "width": 640, "height": 360},
            },
        ]

        self.events: list[tuple] = []
        self.uinput_calls: list[list[str]] = []
        self.uinput_timeouts: list[float] = []
        self.focus_actions: list[tuple[str, int]] = []
        self.sleeps: list[float] = []
        self.monotonic_now = 1000.0

        # Configurable fake visual / delivery state
        self.chat_open = False
        self.open_chat_on_t = True
        self.pre_ocr = ""
        self.post_ocr = ""
        self.retry_ocr = ""
        self.dim_after_t = False
        self.before_fill: tuple[int, int, int] = (140, 160, 180)
        self.after_fill: tuple[int, int, int] = (140, 160, 180)
        self.chat_scale = 2
        self.cursor_on_post = True
        self.cursor_on_retry = True
        self.screenshot_calls = 0
        self.fail_pre_screenshot = False
        self.fail_post_screenshot = False
        self.deliver_on_enter = True
        self.deliver_sender = "Roshrak"
        self.deliver_delay_polls = 0
        self.uinput_rc = 0
        self._pending_log_line: str | None = None
        self._polls_left = 0

    def resolve_session(self):
        return self.context

    def list_windows(self, _ctx):
        return [dict(w) for w in self.windows]

    def window_action(self, _ctx, action, win_id):
        self.events.append(("window_action", action, win_id))
        self.focus_actions.append((action, win_id))
        if action == "focus":
            for w in self.windows:
                w["is_focused"] = (w["id"] == win_id)

    def sleep(self, sec: float):
        self.events.append(("sleep", round(sec, 4)))
        self.sleeps.append(sec)
        self.monotonic_now += max(0.0, sec)
        if self._pending_log_line is not None:
            if self._polls_left <= 0:
                with open(self.log_path, "a", encoding="utf-8") as fh:
                    fh.write(self._pending_log_line)
                self._pending_log_line = None
            else:
                self._polls_left -= 1

    def monotonic(self) -> float:
        return self.monotonic_now

    def run_uinput(self, tokens, env, timeout=8):
        self.events.append(("uinput", list(tokens)))
        self.uinput_calls.append(list(tokens))
        self.uinput_timeouts.append(float(timeout))
        if self.uinput_rc != 0:
            return subprocess.CompletedProcess([mcr.UINPUT_BIN, *tokens], self.uinput_rc, "", "uinput error")
        if tokens == [f"sleep:{mcr.UINPUT_DEVICE_SETTLE_MS}", "t"] and self.open_chat_on_t:
            self.chat_open = True
        if any(tok.startswith("type:") for tok in tokens) and "enter" in tokens:
            typed = next(tok[5:] for tok in tokens if tok.startswith("type:"))
            self.chat_open = False
            if self.deliver_on_enter:
                line = f"[20:00:05] [Render thread/INFO]: [System] [CHAT] <{self.deliver_sender}> {typed}\n"
                if self.deliver_delay_polls <= 0:
                    with open(self.log_path, "a", encoding="utf-8") as fh:
                        fh.write(line)
                else:
                    self._pending_log_line = line
                    self._polls_left = self.deliver_delay_polls
        return subprocess.CompletedProcess([mcr.UINPUT_BIN, *tokens], 0, "", "")

    def capture_screenshot(self, _ctx, target, out_path: str, want_ocr: bool = True):
        self.screenshot_calls += 1
        call_idx = self.screenshot_calls
        self.events.append(("screenshot", call_idx))
        if call_idx == 1 and self.fail_pre_screenshot:
            return {"ok": False, "path": None, "ocr_text": "", "backend": "", "error": "fake pre failure"}
        if call_idx >= 2 and self.fail_post_screenshot:
            return {"ok": False, "path": None, "ocr_text": "", "backend": "", "error": "fake post failure"}

        rect = target.get("rect") or {"width": 640, "height": 360}
        w, h = int(rect["width"]), int(rect["height"])
        if call_idx == 1:
            buf = _make_rgb_canvas(w, h, fill=self.before_fill)
            ocr = self.pre_ocr
        else:
            buf = _make_rgb_canvas(w, h, fill=self.after_fill)
            if self.dim_after_t:
                _dim_full_screen(buf, factor=0.35)
            if self.chat_open:
                show_cursor = self.cursor_on_post if call_idx == 2 else self.cursor_on_retry
                _draw_chat_bar(buf, w, h, scale=self.chat_scale, cursor=show_cursor)
            ocr = self.post_ocr if call_idx == 2 else (self.retry_ocr or self.post_ocr)

        _write_png_rgb(out_path, w, h, buf)
        return {"ok": True, "path": out_path, "ocr_text": ocr if want_ocr else "", "backend": "fake-grim", "error": ""}


class SendChatGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_log_path = mcr.LOG_PATH
        self.orig_active_user = mcr.ACTIVE_USER
        self.orig_gui_scale = mcr._read_instance_gui_scale
        self.orig_debug_dir = mcr.SEND_DEBUG_DIR
        self.debug_dir = os.path.join(self.tmp.name, "debug")
        mcr.SEND_DEBUG_DIR = self.debug_dir
        mcr.reset_send_health()
        mcr.RECENT_BOT_REPLIES.clear()
        mcr.ACTIVE_USER = "Roshrak"

        self.log_stream = io.StringIO()
        self.log_handler = logging.StreamHandler(self.log_stream)
        self.log_handler.setLevel(logging.DEBUG)
        mcr.logger.addHandler(self.log_handler)

    def tearDown(self):
        mcr.logger.removeHandler(self.log_handler)
        self.log_handler.close()
        mcr.LOG_PATH = self.orig_log_path
        mcr.ACTIVE_USER = self.orig_active_user
        mcr._read_instance_gui_scale = self.orig_gui_scale
        mcr.SEND_DEBUG_DIR = self.orig_debug_dir
        mcr.reset_send_health()
        self.tmp.cleanup()

    def _run_with_harness(self, harness: FakeDesktopHarness, fn):
        mcr.LOG_PATH = harness.log_path
        with (
            mock.patch.object(mcr, "resolve_action_session", side_effect=harness.resolve_session),
            mock.patch.object(mcr, "_compositor_windows", side_effect=harness.list_windows),
            mock.patch.object(mcr, "_window_action", side_effect=harness.window_action),
            mock.patch.object(mcr, "_capture_mc_window_screenshot", side_effect=harness.capture_screenshot),
            mock.patch.object(mcr, "_run_uinput", side_effect=harness.run_uinput),
            mock.patch.object(mcr, "_read_instance_gui_scale", return_value=harness.chat_scale),
            mock.patch.object(mcr.time, "sleep", side_effect=harness.sleep),
            mock.patch.object(mcr.time, "monotonic", side_effect=harness.monotonic),
        ):
            return fn()

    def test_1_focus_settle_delay_and_happy_path_delivery_confirmed(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=False)
        harness.deliver_delay_polls = 2  # log line arrives after a couple polls (< 5s)

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("ye sounds good"))

        self.assertTrue(ok)
        # (1) Focus action happened, followed by 600-800ms settle BEFORE the first uinput key ('t')
        focus_idx = harness.events.index(("window_action", "focus", harness.mc_window_id))
        first_key_idx = next(i for i, ev in enumerate(harness.events) if ev[0] == "uinput")
        settle_sleeps = [ev[1] for ev in harness.events[focus_idx + 1 : first_key_idx] if ev[0] == "sleep"]
        self.assertTrue(settle_sleeps, "expected settle sleep between focus and first key")
        self.assertGreaterEqual(settle_sleeps[0], 0.6)
        self.assertLessEqual(settle_sleeps[0], 0.8)

        # (2) First uinput call pressed ONLY 't' (prefixed with sleep:700), followed by post-'t' screenshot BEFORE typing text
        self.assertEqual(harness.uinput_calls[0], ["sleep:700", "t"])
        self.assertEqual(harness.uinput_calls[1], ["sleep:700", "backspace", "sleep:60", "type:ye sounds good", "sleep:150", "enter", "sleep:100"])
        self.assertEqual(len(harness.uinput_calls), 2)
        shot2_idx = harness.events.index(("screenshot", 2))
        type_idx = harness.events.index(("uinput", ["sleep:700", "backspace", "sleep:60", "type:ye sounds good", "sleep:150", "enter", "sleep:100"]))
        self.assertLess(first_key_idx, shot2_idx)
        self.assertLess(shot2_idx, type_idx)

        # (3) Confirmed delivery logs 'Sent chat (Roshrak): ...' and resets failures
        logs = self.log_stream.getvalue()
        self.assertIn("Sent chat (Roshrak): ye sounds good", logs)
        self.assertNotIn("chat delivery unconfirmed", logs)
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 0)
        self.assertEqual(mcr.is_sending_paused(harness.monotonic_now)[0], False)
        # Focus restored to previous kitty window
        self.assertEqual(harness.focus_actions[-1], ("focus", harness.other_window_id))

    def test_2_chat_not_open_after_t_aborts_without_typing_or_extra_keys(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.open_chat_on_t = False  # 't' did not open the chat bar

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("should never be typed"))

        self.assertFalse(ok)
        # Pressed ONLY 't' (with leading device-settle sleep) — did NOT retry 't', type text, or press enter/esc
        self.assertEqual(harness.uinput_calls, [["sleep:700", "t"]])
        logs = self.log_stream.getvalue()
        self.assertIn("chat input bar not visible", logs)
        self.assertNotIn("Sent chat", logs)
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 1)

    def test_3_delivery_unconfirmed_within_5s_does_not_log_sent_chat(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.deliver_on_enter = False  # enter produces no <Roshrak> line in latest.log

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("ghost message"))

        self.assertFalse(ok)
        self.assertEqual(len(harness.uinput_calls), 2)
        logs = self.log_stream.getvalue()
        self.assertIn("chat delivery unconfirmed", logs)
        self.assertNotIn("Sent chat", logs)
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 1)
        # Verify waited ~5s polling for log delivery
        self.assertGreaterEqual(harness.monotonic_now - 1000.0, 5.0)

    def test_3b_other_player_or_dm_line_does_not_confirm_roshrak_delivery(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.deliver_sender = "wrb3"  # wrong sender echoes the same text

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("same text"))

        self.assertFalse(ok)
        logs = self.log_stream.getvalue()
        self.assertIn("chat delivery unconfirmed", logs)
        self.assertNotIn("Sent chat", logs)

    def test_4_two_consecutive_failures_pause_sending_for_10_minutes(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.open_chat_on_t = False

        # Failure 1
        self.assertFalse(self._run_with_harness(harness, lambda: mcr.send_chat("attempt 1")))
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 1)
        self.assertFalse(mcr.is_sending_paused(harness.monotonic_now)[0])

        # Failure 2 -> triggers 10-minute (600s) pause with clear warning
        self.assertFalse(self._run_with_harness(harness, lambda: mcr.send_chat("attempt 2")))
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 2)
        paused, remaining = mcr.is_sending_paused(harness.monotonic_now)
        self.assertTrue(paused)
        self.assertAlmostEqual(remaining, 600.0, delta=1.0)
        self.assertIn("Pausing Minecraft chat sending for 10 minutes", self.log_stream.getvalue())

        # Attempt 3 during pause -> skipped immediately with ZERO uinput or screenshot calls
        calls_before = len(harness.uinput_calls)
        shots_before = harness.screenshot_calls
        harness.monotonic_now += 120.0
        self.assertFalse(self._run_with_harness(harness, lambda: mcr.send_chat("attempt 3 paused")))
        self.assertEqual(len(harness.uinput_calls), calls_before)
        self.assertEqual(harness.screenshot_calls, shots_before)
        self.assertIn("paused", self.log_stream.getvalue().lower())

        # After 10 minutes elapse -> pause lifts and sending resumes normally
        harness.monotonic_now += 481.0
        harness.open_chat_on_t = True
        self.assertTrue(self._run_with_harness(harness, lambda: mcr.send_chat("back online")))
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 0)
        self.assertIn("Sent chat (Roshrak): back online", self.log_stream.getvalue())

    def test_5_non_chat_screen_before_t_blocks_all_keys(self):
        for screen_ocr in (
            "Game Menu\nBack to Game\nOptions...\nDisconnect",
            "Social Interactions\nAll\nHidden\nBlocked\nHide Messages",
            "Waypoints\nAdd Waypoint\nTeleport (T)\nDone",
            "You Died!\nRespawn\nTitle Screen",
            "Connection Lost\nDisconnected\nBack to Server List",
        ):
            with self.subTest(screen=screen_ocr.splitlines()[0]):
                mcr.reset_send_health()
                harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
                harness.pre_ocr = screen_ocr

                ok = self._run_with_harness(harness, lambda: mcr.send_chat("dont type in menu"))

                self.assertFalse(ok)
                self.assertEqual(harness.uinput_calls, [], "must not press even 't' on non-chat screen")

    def test_5b_non_chat_screen_after_t_blocks_typing(self):
        # e.g., Xaero waypoints screen or modal popped up / dimmed full screen after pressing 't'
        for case_name, post_ocr, dim in (
            ("xaero_ocr", "Waypoints\nTeleport (T)\nDelete\nDone", False),
            ("modal_dimmed", "", True),
        ):
            with self.subTest(case=case_name):
                mcr.reset_send_health()
                harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
                harness.open_chat_on_t = False
                harness.post_ocr = post_ocr
                harness.dim_after_t = dim

                ok = self._run_with_harness(harness, lambda: mcr.send_chat("dont type into modal"))

                self.assertFalse(ok)
                self.assertEqual(harness.uinput_calls, [["sleep:700", "t"]])
                self.assertIn("non-chat screen detected after 't'", self.log_stream.getvalue())

    def test_5c_chat_history_mentioning_menu_words_is_not_false_positive(self):
        # Chat lines prefixed with <player> or * should not trip non-chat screen OCR detector
        ocr = "<wrb3> check your waypoints or game menu\n<Astroy300> my inventory is full\n* wrb3 has made the advancement"
        self.assertIsNone(mcr.detect_non_chat_screen(ocr))

    def test_dark_scene_cursor_blink_retry_confirms_chat_without_extra_keys(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.before_fill = (2, 2, 2)
        harness.after_fill = (2, 2, 2)
        harness.cursor_on_post = False   # first post-'t' capture hits cursor blink-off frame
        harness.cursor_on_retry = True   # second capture (no extra keys) sees cursor '_'

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("night cave chat"))

        self.assertTrue(ok)
        self.assertEqual(harness.screenshot_calls, 3)  # before, post-'t', blink retry
        self.assertEqual(harness.uinput_calls[0], ["sleep:700", "t"])
        self.assertEqual(harness.uinput_calls[1], ["sleep:700", "backspace", "sleep:60", "type:night cave chat", "sleep:150", "enter", "sleep:100"])

    def test_focus_lost_before_typing_refuses_and_counts_failure(self):
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        orig_list = harness.list_windows
        call_count = {"n": 0}

        def _lose_focus_after_t(_ctx):
            call_count["n"] += 1
            rows = orig_list(_ctx)
            # After 't' is pressed, operator switches focus back to kitty
            if harness.uinput_calls:
                for row in rows:
                    row["is_focused"] = (row["id"] == harness.other_window_id)
            return rows

        with mock.patch.object(harness, "list_windows", side_effect=_lose_focus_after_t):
            ok = self._run_with_harness(harness, lambda: mcr.send_chat("focus stolen"))

        self.assertFalse(ok)
        self.assertEqual(harness.uinput_calls, [["sleep:700", "t"]])
        self.assertEqual(mcr._CONSECUTIVE_SEND_FAILURES, 1)

    def test_6_responder_log_env_override_avoids_live_log(self):
        # Helper defaults to the live log path when env var is unset or blank
        self.assertEqual(mcr._resolve_responder_log_path({}), "/home/aesc/.local/share/mc_chat_responder.log")
        self.assertEqual(mcr._resolve_responder_log_path({"MC_CHAT_RESPONDER_LOG": "   "}), "/home/aesc/.local/share/mc_chat_responder.log")
        custom_path = os.path.join(self.tmp.name, "sub", "custom_responder.log")
        self.assertEqual(mcr._resolve_responder_log_path({"MC_CHAT_RESPONDER_LOG": custom_path}), custom_path)

        # Current test process imported mc_chat_responder with a temp log override, never the live log
        self.assertNotEqual(mcr.RESPONDER_LOG_PATH, mcr.DEFAULT_RESPONDER_LOG_PATH)

        # Fresh subprocess import with MC_CHAT_RESPONDER_LOG writes only to the temp file
        live_path = mcr.DEFAULT_RESPONDER_LOG_PATH
        before_stat = os.stat(live_path) if os.path.exists(live_path) else None
        env = dict(os.environ)
        env["MC_CHAT_RESPONDER_LOG"] = custom_path
        env["MC_CHAT_RESPONDER_DEBUG_DIR"] = os.path.join(self.tmp.name, "sub_debug")
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    f"import sys; sys.path.insert(0, {BIN_DIR!r}); "
                    "import mc_chat_responder as m; "
                    "m.logger.info('env-override-probe'); "
                    "print(m.RESPONDER_LOG_PATH)"
                ),
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn(custom_path, proc.stdout)
        self.assertTrue(os.path.isfile(custom_path))
        with open(custom_path, "r", encoding="utf-8") as fh:
            self.assertIn("env-override-probe", fh.read())
        if before_stat is not None:
            after_stat = os.stat(live_path)
            self.assertEqual((after_stat.st_size, after_stat.st_mtime_ns), (before_stat.st_size, before_stat.st_mtime_ns))

    def test_7_uinput_typing_timeout_scales_with_reply_length(self):
        # max(8, 3 + 0.7 + 0.12 * len(reply))
        self.assertEqual(mcr.UINPUT_DEVICE_SETTLE_MS, 700)
        self.assertEqual(mcr._uinput_typing_timeout("short"), 8.0)
        self.assertEqual(mcr._uinput_typing_timeout("a" * 35), 8.0)
        self.assertAlmostEqual(mcr._uinput_typing_timeout("a" * 40), 8.5, places=5)
        self.assertAlmostEqual(mcr._uinput_typing_timeout("a" * 120), 18.1, places=5)
        self.assertGreaterEqual(mcr._uinput_typing_timeout("a" * 120), 18.0)

        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        long_reply = "a" * 120
        ok = self._run_with_harness(harness, lambda: mcr.send_chat(long_reply))

        self.assertTrue(ok)
        self.assertEqual(len(harness.uinput_timeouts), 2)
        self.assertEqual(harness.uinput_timeouts[0], 8.0)
        self.assertGreaterEqual(harness.uinput_timeouts[1], 18.0)
        self.assertAlmostEqual(harness.uinput_timeouts[1], 18.1, places=5)

    def test_8_failed_send_writes_debug_artifacts_and_prunes_to_10(self):
        # 1) Single failure writes before/after PNGs + OCR text and logs the saved path in the warning
        harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        harness.open_chat_on_t = False
        harness.pre_ocr = "before-hud-ocr"
        harness.post_ocr = "after-still-hud-ocr"

        ok = self._run_with_harness(harness, lambda: mcr.send_chat("failed attempt"))
        self.assertFalse(ok)
        self.assertTrue(os.path.isdir(self.debug_dir))
        attempts = sorted(os.listdir(self.debug_dir))
        self.assertEqual(len(attempts), 1)
        attempt_path = os.path.join(self.debug_dir, attempts[0])
        self.assertIn(attempt_path, self.log_stream.getvalue())

        for fname in ("before.png", "after.png"):
            fpath = os.path.join(attempt_path, fname)
            self.assertTrue(os.path.isfile(fpath), f"missing {fname}")
            with open(fpath, "rb") as fh:
                self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
        with open(os.path.join(attempt_path, "before_ocr.txt"), "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "before-hud-ocr")
        with open(os.path.join(attempt_path, "after_ocr.txt"), "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "after-still-hud-ocr")
        with open(os.path.join(attempt_path, "meta.json"), "r", encoding="utf-8") as fh:
            meta = json.load(fh)
        self.assertIn("chat input bar not visible", meta["reason"])
        self.assertEqual(set(meta["stages"].keys()), {"before", "after"})

        # 2) Dark-scene retry failure also writes retry.png and retry_ocr.txt
        mcr.reset_send_health()
        dark = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        dark.before_fill = (2, 2, 2)
        dark.after_fill = (2, 2, 2)
        dark.cursor_on_post = False
        dark.cursor_on_retry = False
        dark.pre_ocr = "dark-before"
        dark.post_ocr = "dark-after"
        dark.retry_ocr = "dark-retry"
        self.assertFalse(self._run_with_harness(dark, lambda: mcr.send_chat("dark fail")))
        attempts = sorted(os.listdir(self.debug_dir))
        self.assertEqual(len(attempts), 2)
        retry_dir = os.path.join(self.debug_dir, attempts[-1])
        self.assertTrue(os.path.isfile(os.path.join(retry_dir, "retry.png")))
        with open(os.path.join(retry_dir, "retry_ocr.txt"), "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "dark-retry")

        # 3) 11 more failed sends (13 total) prune older attempts, keeping only the newest 10
        seen_names = list(attempts)
        for idx in range(11):
            mcr.reset_send_health()
            h = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
            h.open_chat_on_t = False
            h.post_ocr = f"fail-{idx}"
            self.assertFalse(self._run_with_harness(h, lambda: mcr.send_chat(f"fail {idx}")))
            cur = sorted(os.listdir(self.debug_dir))
            seen_names.append(cur[-1])

        kept = sorted(os.listdir(self.debug_dir))
        self.assertEqual(len(kept), 10)
        self.assertEqual(kept, seen_names[-10:])
        # Oldest 3 attempts must have been pruned
        for pruned in seen_names[:3]:
            self.assertNotIn(pruned, kept)

        # 4) Successful send does not create another debug attempt
        mcr.reset_send_health()
        good = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        self.assertTrue(self._run_with_harness(good, lambda: mcr.send_chat("all good")))
        self.assertEqual(sorted(os.listdir(self.debug_dir)), kept)

    def test_9_startup_capture_tools_warns_when_missing_and_called_in_main(self):
        # Missing both tesseract and grim on Sway
        with (
            mock.patch.object(mcr, "DEFAULT_TESSERACT_FALLBACK", ""),
            mock.patch.object(mcr.shutil, "which", return_value=None),
        ):
            missing = mcr.check_startup_capture_tools("sway")
        self.assertEqual(missing, ["tesseract", "grim"])
        logs = self.log_stream.getvalue()
        self.assertIn("tesseract", logs)
        self.assertIn("grim", logs)
        self.assertIn("fail closed", logs)

        # Missing only tesseract on Sway
        self.log_stream.truncate(0)
        self.log_stream.seek(0)
        with (
            mock.patch.object(mcr, "DEFAULT_TESSERACT_FALLBACK", ""),
            mock.patch.object(mcr.shutil, "which", side_effect=lambda name: "/usr/bin/grim" if name == "grim" else None),
        ):
            missing = mcr.check_startup_capture_tools("sway")
        self.assertEqual(missing, ["tesseract"])
        self.assertIn("tesseract", self.log_stream.getvalue())
        self.assertNotIn("grim", self.log_stream.getvalue())

        # Missing active compositor capture tool (niri) on Niri
        self.log_stream.truncate(0)
        self.log_stream.seek(0)
        with (
            mock.patch.object(mcr, "DEFAULT_TESSERACT_FALLBACK", ""),
            mock.patch.object(
                mcr.shutil,
                "which",
                side_effect=lambda name: "/usr/bin/tesseract" if name == "tesseract" else None,
            ),
        ):
            missing = mcr.check_startup_capture_tools("niri")
        self.assertEqual(missing, ["niri"])
        self.assertIn("niri", self.log_stream.getvalue())
        self.assertIn("fail closed", self.log_stream.getvalue())

        # All tools present -> returns [] and emits no warning
        self.log_stream.truncate(0)
        self.log_stream.seek(0)
        with mock.patch.object(mcr.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"):
            missing = mcr.check_startup_capture_tools("sway")
        self.assertEqual(missing, [])
        self.assertEqual(self.log_stream.getvalue(), "")

        # Verify main() calls check_startup_capture_tools() once after configure_session() and before the log loop
        fake_log = os.path.join(self.tmp.name, "mc_latest.log")
        with open(fake_log, "w", encoding="utf-8") as fh:
            fh.write("")
        call_order: list[str] = []

        class _StopBeforeLoop(BaseException):
            pass

        def _fake_configure(**_kwargs):
            call_order.append("configure_session")
            mcr.LOG_PATH = fake_log

        def _fake_check():
            call_order.append("check_startup_capture_tools")
            return []

        def _stop_open_stream():
            call_order.append("open_log_stream")
            raise _StopBeforeLoop()

        with (
            mock.patch.object(sys, "argv", ["mc_chat_responder.py", "--log", fake_log]),
            mock.patch.dict(os.environ, {"HERMES_MC_AUTHORIZED": "1"}, clear=False),
            mock.patch.object(mcr, "is_gate_authorized", return_value=True),
            mock.patch.object(mcr, "configure_session", side_effect=_fake_configure),
            mock.patch.object(mcr, "check_startup_capture_tools", side_effect=_fake_check),
            mock.patch.object(mcr, "seed_recent_context_from_log", return_value=None),
            mock.patch.object(mcr, "get_hermes_brain_client", return_value=None),
            mock.patch.object(mcr, "open_log_stream", side_effect=_stop_open_stream),
        ):
            with self.assertRaises(_StopBeforeLoop):
                mcr.main()

        self.assertEqual(call_order, ["configure_session", "check_startup_capture_tools", "open_log_stream"])

    def test_10_uinput_device_settle_prefix_and_no_text_when_unconfirmed(self):
        expected_prefix = f"sleep:{mcr.UINPUT_DEVICE_SETTLE_MS}"
        self.assertEqual(expected_prefix, "sleep:700")

        # 1) Confirmed send: BOTH the 't' call and the typing call begin with sleep:700
        ok_harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        self.assertTrue(self._run_with_harness(ok_harness, lambda: mcr.send_chat("settle check")))
        self.assertEqual(len(ok_harness.uinput_calls), 2)
        self.assertEqual(ok_harness.uinput_calls[0][0], expected_prefix)
        self.assertEqual(ok_harness.uinput_calls[0], ["sleep:700", "t"])
        self.assertEqual(ok_harness.uinput_calls[1][0], expected_prefix)
        self.assertEqual(
            ok_harness.uinput_calls[1],
            ["sleep:700", "backspace", "sleep:60", "type:settle check", "sleep:150", "enter", "sleep:100"],
        )

        # 2) Unconfirmed chat open: ONLY the single ['sleep:700', 't'] call runs; no retry 't' and no text call
        mcr.reset_send_health()
        fail_harness = FakeDesktopHarness(self.tmp.name, mc_initially_focused=True)
        fail_harness.open_chat_on_t = False
        self.assertFalse(self._run_with_harness(fail_harness, lambda: mcr.send_chat("must not type")))
        self.assertEqual(len(fail_harness.uinput_calls), 1)
        self.assertEqual(fail_harness.uinput_calls[0][0], expected_prefix)
        self.assertEqual(fail_harness.uinput_calls[0], ["sleep:700", "t"])
        self.assertFalse(any(any(tok.startswith("type:") for tok in call) for call in fail_harness.uinput_calls))


if __name__ == "__main__":
    unittest.main()
