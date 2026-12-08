---
name: search-escalation-ladder
description: "Use when planning technical search, verification, or fetch fallbacks."
version: 1.0.0
author: Morgan (Hermes) — adapted for tonelico-nix
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [search, research, escalation, verification, fetch, browser, computer-use]
    category: research
    related_skills: [grounded-citations, blocked-page-recovery, computer-use-router, cu-toolkit, desktop-reliability]
---

# Search & Retrieval Escalation Ladder (`tonelico-nix`)

Disciplined retrieval escalation that pairs with `grounded-citations` (citation ledger), `blocked-page-recovery` (archive/API fallbacks), and `computer-use-router` / `cu-ladder`.

## 1. Core Architectural Principle

```
SEARCH FIRST → FETCH SECOND → ARCHIVE / API PIVOT → LIBREWOLF MARIONETTE THIRD → COMPUTER USE LAST
```

1. If `web_search` answers the question, do not launch a browser.
2. If `web_extract` or `curl` reads the page, do not launch LibreWolf (`cu-browser`).
3. If `cu-browser` (LibreWolf Marionette DOM) can read/operate the page, do not use desktop screenshot + `/dev/uinput`.
4. Use `cu-desktop` (Layer 4) only when OS-level interaction, native apps, or canvases genuinely require it.

## 2. Three Bounded Operating Modes

| Mode | When to Use | Pipeline | Hard Cap |
| :--- | :--- | :--- | :--- |
| **QUICK** | Simple fact, exact CLI flag, official repo/doc URL | 1–2 `web_search` queries → optional `web_extract` → direct answer | Never invoke browser or desktop CU automatically |
| **STANDARD** | Library comparison, version/behavior check, non-trivial claim verification | 2–4 complementary query families → `web_search` + `web_extract` primary sources → escalate on thin/contradictory results to `gh` / `reddit-reading` / `blocked-page-recovery` → synthesize with citations | Stop once primary source settles claim |
| **DEEP** | Architectural decision, ecosystem survey, obscure bug forensics | Research map → parallel `web_search` + `gh search` + `reddit-reading` / `rss-feeds` / `youtube-content` → `blocked-page-recovery` / `scrapling` / `cu-browser` only for JS/bot-walled sources → evidence table & contradiction resolution | **Max 3 iteration rounds** |

## 3. Platform Routing Matrix (`tonelico-nix` Live Tools)

| Evidence Needed | Primary Tool | Escalation / Fallback |
| :--- | :--- | :--- |
| General public fact / official URL | `web_search` | Reformulated query families (Section 4) |
| Static page / docs / PDF | `web_extract` | `curl -fsSL` → `blocked-page-recovery` (`Wayback` → `archive.today` → API pivot) |
| GitHub repos, releases, issues | `gh` CLI (`gh search`, `gh release view`, `gh issue list`) | `web_extract` on repo README / release page |
| Community bugs & real-world sentiment | `reddit-reading` skill | `web_search site:reddit.com` |
| Blogs, releases, changelogs | `rss-feeds` skill | `web_extract` |
| Video talks / tutorials | `youtube-content` skill | `web_search` for official notes/transcripts |
| JS-rendered / bot-walled public page | `blocked-page-recovery` → `scrapling` | `~/computer-use/bin/cu browser` (LibreWolf Marionette) |
| Interactive web workflow / forms / downloads | `~/computer-use/bin/cu browser` / `cu playbook` | `cu-desktop` (`L4`) only after L1–L3 fail |
| Native desktop app / OS window / dialog | `~/computer-use/bin/cu desktop` | `cu-ladder report` → Ask Roshrak |

## 4. Eight-Class Query Expansion (Never Repeat Identical Queries)

When a search is thin or noisy, expand across distinct evidence classes instead of retrying the same wording:
- **DIRECT:** exact tool/library name + core function
- **PRIMARY SOURCE:** `site:github.com <org>/<repo>` or official docs domain
- **IMPLEMENTATION:** underlying protocol/architecture keywords
- **ISSUES / FAILURES:** exact error string, OS/version bug reports
- **RELEASE / VERSION:** changelog, migration guide, release notes
- **ALTERNATIVES:** `<tool> vs <competitor>` trade-offs
- **COMMUNITY:** `site:reddit.com` or GitHub issues/discussions
- **RECENCY:** explicit current-year filter for fast-moving models/tooling

## 5. Source Authority Hierarchy & Contradiction Disambiguation

```
Source Code / Repo > Official Docs > Release Notes / Changelog > Maintainer Statement > Technical Analysis > Community Threads > Generic SEO Blogs
```

1. **Primary Source Rule:** High-impact technical claims (API contracts, security properties, compatibility, benchmarks) require **≥1 primary source** (code/official docs) or **≥2 independent secondary sources**.
2. **Event Date vs Crawl/Reprint Timestamp:** For fast-moving events, verify the underlying event date against a primary timeline — syndicated reprints and print-view pages frequently carry a fresh crawl/reprint timestamp over an old event.
3. **Prices, Targets & Rumors:** Separate manufacturer targets, MSRP/list prices, and concrete observed listings; never treat rumor specs or unverified marketplace claims as benchmarked fact (and for hardware/GPU buyer queries, follow `desktop-reliability` concrete-listing + comparison-chart rules).
4. **Contradiction Checklist:** When two sources disagree, explicitly check:
   - Version disparity (e.g., LibreWolf 160 vs older Firefox, Hermes v0.21 vs v0.23)
   - Platform disparity (NixOS/Wayland vs Ubuntu/X11 vs Windows/macOS)
   - Mode disparity (headless vs headed, sandboxed vs host)
5. **Anti-Hallucination:** Never guess CLI flags or API parameters — check `--help` or source code first.
6. **Blocked-Retrieval Honesty:** When retrieval fails or is blocked, record the failure and claim-only status rather than fabricating payload content or citing a search snippet as a full read.

## 6. Failure Recovery Chains

- **Extraction failure:** `web_extract` fails → `blocked-page-recovery` (`Wayback` → `archive.today` → `/api`/`/feed`/`sitemap.xml` pivot) → `scrapling` → `~/computer-use/bin/cu browser goto <url>` + `cu browser text`.
- **Search failure:** `web_search` returns 0/irrelevant results → expand across Section 4 query classes → direct `gh search` / `reddit-reading` / official doc map.
- **Unreachable target:** Record exact layer attempts in `cu-ladder report` before concluding anything is impossible.
