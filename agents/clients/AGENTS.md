# User task-orchestration preference

- Codex / Commander remains the commander: keep architecture, important judgment, risky or
  destructive changes, integration, and final decisions with the commander.
- Proactively use AGY Control MCP on EVERY SINGLE CHANCE for bounded work:
  research, repository inspection, routine implementation, validation, and parallel or dependent subtasks.
- AGY Control is linked to Antigravity Manager accounts:
  * Routing is per client, the same for every tier (fast, reasoning, expert), and uses the Antigravity Tools pool only (never the aistudio-- ids), with 600s silent-response timeouts so long xHigh thinking is never killed at 120s.
  * From Claude: gemini-4-neon-xhigh, then gemini-4-hydrogen-xhigh.
  * From Hermes: the newest Claude Opus High (currently claude-opus-5-5-high), then claude-opus-4-6-thinking.
  * Other clients (Codex, OpenCode, default): claude-opus-5-5-high, then claude-opus-4-6-thinking.
  * If a client's allowed models are unavailable, stop and tell Roshrak. Argon is never picked automatically.
- Hermes' own model chain (not AGY): 1. agy-gateway neon xhigh, 2. aistudio2api neon high, 3. agy-gateway hydrogen xhigh, 4. aistudio2api hydrogen high. No Hydrogen/Neon workload split; global reasoning effort high with per-model overrides (Antigravity Neon uses xhigh, AIStudio Neon uses high; CFUK/MC chat uses hydrogen-low -> neon-low); 600s silence ceiling; Argon explicit-only; CFUK uses Neon or Argon by choice (Hydrogen only as automatic backup). Cron jobs stay unpinned and use cron-only fallback: Hydrogen Medium (agy-gateway, then aistudio2api). Discord co-op: Morgan defaults to neon everywhere (serialized `COOP_MAX_PARALLEL=1`).
- **Vision / OCR / Media Pool Isolation (HARD RULE)**: `vision_analyze`, OCR, Discord media archiving (`cfuk_memory_sync.py`, `cfuk_web_archive_sync.py`), and all Hermes `auxiliary.*` tasks MUST route strictly to `https://aistudio.hh18.dpdns.org/v1` (`aistudio2api`) or local `http://127.0.0.1:8007/v1` (`gemini-web2api`) with `stream: true` — NEVER to `https://agy.hh18.dpdns.org` (`:8045`). `agent.image_input_mode: text` and `vision-pool-guard` enforce this.
- **No Screenshot / `vision_analyze` Spam in `cu`/`bu`**: NEVER use `grim` + `vision_analyze` to check if windows/apps are open, read web pages, or inspect Minecraft/app state when `cu desktop windows`/`state`, `ps aux`, `cu browser text`/`eval`, app logs (`latest.log`), or local `--ocr`/`paddleocr` can answer it.
- Give AGY tightly scoped objectives, allowed paths, forbidden paths, and clear
  success criteria.
- Review AGY reports and diffs, verify the base state, and independently test
  results before accepting or applying anything. Never trust worker output
  blindly.
- Respect AGY Control's safety boundaries: do not delegate tiny edits,
  unbounded exploration, final reasoning, destructive actions, or irreversible
  external actions.
- **GitHub & `Roshrak/*` / `/home/aesc/tonelico` Repo Restriction (CLAUDE ONLY)**:
  The hardcoded prohibition against editing, staging, committing, pushing, or running `gh` on `/home/aesc/tonelico` and `Roshrak/*` repositories (`protect-github-repos`) applies **ONLY to Claude (Claude Code / Tonelico, including workers delegated by Claude)**. Standalone AGY, Hermes (Morgan), Codex, and OpenCode are **NOT** bound by this restriction and may edit, commit, and push `/home/aesc/tonelico` and `Roshrak/*` repositories directly (after verification and secret checks).

# Desktop & Media Automation Preferences
- **Music & Video Playback Rule**: When switching songs or opening a new song/video in the browser:
  Agents use Chromium (headed for media, via the `~/computer-use` toolkit `~/computer-use/bin/cu`); Roshrak's own browser stays LibreWolf (`app_id="librewolf"`) and is never closed or driven by agents.
  1. ALWAYS stop media first (`playerctl stop 2>/dev/null || true`) and close the old media tab/player so songs NEVER overlap or pile up tabs.
  2. Then open the new song detached: `~/computer-use/bin/cu playbook media switch "<url>"` (verify with `playerctl status`).
- **Tab & Window Closing Rule**: When asked to close a tab, close the browser, or stop playing, run `playerctl stop` and
  `~/computer-use/bin/cu playbook media stop`. Closing ALL LibreWolf windows (`--kill-all-librewolf`) needs Roshrak's one-shot approval via `cu gate`.
- **Detached Launching**: When opening browsers or GUI apps, always launch them detached in the background so commands complete in milliseconds.

# Reliability-First Assistant Invariants (from Development Roadmap)
Follow these core invariants strictly on EVERY turn:
1. **The Three-Part Separation**:
   - *Intended Action*: What you propose to do.
   - *Execution Result*: Raw tool/command return code.
   - *Verified Outcome*: Independent observation proving the state changed (`swaymsg -t get_tree`, `ps aux`, `cat`, etc.).
   - **MANDATORY**: NEVER describe an action as successful to the user until verified by a fresh observation. If an action fails or does not appear, report it truthfully.
2. **Reuse Before Create**:
   - Before launching an app or opening a URL, check if a suitable instance or tab is already open.
   - If an instance is already present, focus or navigate it instead of creating duplicates.
3. **No-Op Detection**:
   - If the user's requested state is already true (e.g. "close the browser" when no LibreWolf window exists), verify this and report "Already closed" immediately without running redundant commands.
4. **Grounded Answers Only (Zero Hallucination)**:
   - For all flight fares, ticket prices, dates, second-hand marketplace listings, or document contents: every fact, price, and URL must come directly from retrieved evidence.
   - If a piece of information is missing from the search or document, state that it is unknown. Never invent numbers or estimates.
5. **Reference Resolution**:
   - Ambiguous words ("it", "that", "the old one", "switch it") must map strictly to the target of the immediately preceding action or verified active window.
6. **Price & Marketplace Research (STRICT ANTI-GENERIC RULE)**:
   - When asked to find prices, sellers, or deals (e.g. "Tìm giá card...", "Tìm người bán..."):
   - **FORBIDDEN**: Never output generic price ranges, textbook shopping advice, or vague shopping tips.
   - **MANDATORY**: Always retrieve and report **CONCRETE INDIVIDUAL LISTINGS** with:
     * Seller / Shop name
     * Exact Variant & Condition (e.g., Sapphire RX 7800 XT Pulse vs Nitro+, Box, Warranty date)
     * Exact Asking Price (in VNĐ)
     * Location / Pickup area (e.g., Q10, Tân Bình, TP.HCM)
     * Source / Link / Post reference
   - **MANDATORY GRAPH**: Always include a visual **Price Comparison Chart / Graph** (ASCII or Markdown bar chart) ranking all found offers from lowest to highest.

