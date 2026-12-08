#!/usr/bin/env python3
"""CFUK Shadow Hybrid Retrieval + Roshrak Voice Bank Prototype (Item 3).

Works strictly on the shadow DB (~/CFUK/shadow/cfuk_memory_shadow.db) and lives
under ~/CFUK/shadow/code/. Never edits live files or anything under ~/tonelico.

Features:
  (a) Hybrid search combining:
      - Existing SQLite FTS5 BM25 (`cfuk_messages_fts`, all 2.05M rows including
        in-game-chat-recent)
      - Native sqlite-vec (`vec0`) cosine KNN over 384-dim float32 embeddings
        produced by a deterministic local CPU encoder (`LocalCpuEncoder`) on:
          * ~6-message conversation windows from 7 human Discord channels:
            general, off-topic, hecks-redstone-brain, community-events, history,
            forum-build-discussions, forum-ideas-and-suggestions
          * `cfuk_lore_doc` rows (chunked for long docs) and `web_forum` rows
          * (1.85M in-game rows are BM25-only in this round)
      - Reciprocal Rank Fusion (RRF, k=60) + deterministic exponential recency
        boost + +/-5 turn conversational context expansion around top hits.
  (b) `roshrak_voice_bank (trigger, reply, ts, channel, ...)` built from:
      - Roshrak's human Discord messages (`author_norm='roshrak'`,
        `source IN ('discord_chan','discord_thread')`, `channel_name != 'in-game-chat-recent'`)
      - Pre-responder `in-game-chat-recent` Roshrak lines strictly dated before
        the first line timestamp of `~/.local/share/mc_chat_responder.log`
      - Paired with the preceding non-bot, non-Miracle_Involker human message
      - Dropping any reply text appearing in the responder's sent log
  (c) `retrieve(query, sender="")` returning `event_cards`, top `hits` (with
      +/-5 surrounding turns), and 3-5 `voice_examples` in < 1 second,
      100% deterministic, zero LLM calls, strictly excluding Miracle_Involker
      and bots. Reads `event_cards` when Item 2's table exists, otherwise uses
      a clearly marked hook.

CLI usage:
  python3 -I cfuk_retrieval.py 'query'
  python3 -I cfuk_retrieval.py --sender Astroy300 'bedrock castle'
  python3 -I cfuk_retrieval.py --build
  python3 -I cfuk_retrieval.py --status
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import glob
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import time
from typing import Any, Callable, Iterable
from urllib.parse import quote as url_quote

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

CODE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = Path(
    os.environ.get(
        "CFUK_SHADOW_DB",
        "/home/aesc/CFUK/shadow/cfuk_memory_shadow.db",
    )
)
# Optional separate derived-retrieval DB path (ATTACHed as `ret`).
# Empty or equal to db_path => co-located single-DB mode (default for shadow DB & tests).
# In live deployment, set CFUK_RETRIEVAL_DB=/home/aesc/CFUK/archive/cfuk_memory/cfuk_retrieval.db
# so cfuk_memory.db remains untouched by derived tables/vectors.
DEFAULT_RETRIEVAL_DB_PATH: Path | None = (
    Path(os.environ["CFUK_RETRIEVAL_DB"]).expanduser()
    if os.environ.get("CFUK_RETRIEVAL_DB", "").strip()
    else None
)
DEFAULT_RESPONDER_LOG = Path(
    os.environ.get(
        "CFUK_RESPONDER_LOG",
        "/home/aesc/.local/share/mc_chat_responder.log",
    )
)
DEFAULT_PROGRESS_LOG = Path(
    os.environ.get(
        "CFUK_RETRIEVAL_PROGRESS_LOG",
        str(CODE_DIR / "retrieval_progress.log"),
    )
)

EMBEDDING_DIM = 384
ENCODER_VERSION = "local-cpu-idf-ngram-concept-v1"
WINDOW_SIZE = 6
WINDOW_STRIDE = 4
WINDOW_MAX_GAP_SECONDS = 3 * 3600  # 3 hours splits a conversation session
LORE_CHUNK_CHARS = 1200
LORE_CHUNK_STRIDE = 1000
WEB_FORUM_MAX_CHARS = 2400

RRF_K = 60.0
RRF_BM25_WEIGHT = 1.0
RRF_VEC_WEIGHT = 0.12  # low-weight tie-breaker for hashed vectors (fallback when BM25 is empty)
RECENCY_ALPHA = 0.06
RECENCY_HALF_LIFE_DAYS = 180.0
UNDATED_RECENCY_MULT = 1.03
RETRIEVAL_HARD_BUDGET_MS = 800.0  # hard wall-clock budget inside retrieve(); return partial results past deadline

# Tuned Event Card gating cutoffs (exposed for callers & tests)
EVENT_CARD_SCORE_CUTOFF = 0.30
EVENT_CARD_THIN_CUTOFF = 0.44
EVENT_CARD_BM25_K = 20.0
EVENT_CARD_BM25_WEIGHT = 0.68
EVENT_CARD_VEC_WEIGHT = 0.32
EVENT_CARD_OUTCOME_MIN_CONFIDENCE = 0.6

# Human-priority source set for first-class message-level BM25 (in-game chat is lower priority)
HUMAN_PRIORITY_SOURCES: tuple[str, ...] = (
    "discord_thread",
    "wiki",
    "web_forum",
    "cfuk_lore_doc",
    "web_news",
    "web_page",
    "youtube",
    "steam",
    "reddit",
    "podcast_cfmp",
    "wayback",
    "github_brwnie",
    "web_wp",
)

# Conversational filler words pruned from FTS query terms (beyond base _STOPWORDS)
_QUERY_FILLER_STOPWORDS: frozenset[str] = frozenset(
    {
        "remember", "wait", "everyone", "everybody", "people", "person", "thing", "stuff",
        "tell", "told", "say", "said", "ask", "asked", "asking", "talk", "talked", "talking",
        "right", "back", "ever", "still", "also", "well", "yeah", "yes", "nope", "sure",
        "actually", "basically", "pretty", "super", "kind", "sort", "maybe",
        "trying", "tried", "made", "making", "done", "doing", "went", "came", "gave", "put",
        "used", "using", "able", "away", "around", "over", "under", "after", "before",
        "during", "between", "through", "against", "without", "within", "whole",
        "start", "started", "first", "last", "early", "late", "near", "next", "old", "new",
        "big", "small", "long", "short", "full", "good", "bad", "best", "worst", "same",
        "other", "another", "many", "much", "more", "most", "only", "even", "almost",
        "already", "immediately", "accidentally", "hey", "yo", "oi", "roshrak", "rosh",
        "roshak", "wasnt", "werent", "doesnt", "havent", "hasnt", "hadnt", "wouldnt",
        "couldnt", "shouldnt", "whats", "whos", "wheres", "whens", "hows", "thats",
        "theres", "heres", "youre", "theyre", "weve", "ive", "hes", "shes", "lets",
        "mate", "lads", "guys", "mins", "min", "sec", "secs",
        "today", "tomorrow", "yesterday", "tonight", "morning", "evening", "night",
        "summer", "winter", "spring", "autumn",
    }
)

_MONTH_TO_NUM: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_QUERY_MONTH_YEAR_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+(20(?:09|1\d|2\d))\b",
    re.IGNORECASE,
)
_QUERY_YEAR_RE = re.compile(r"\b(20(?:09|1\d|2\d))\b")
_QUERY_COUNT_UNIT_RE = re.compile(
    r"\b(20\d{2})\s+(?:replies|messages|msgs|blocks|players|emeralds|ems|diamonds|"
    r"days|hours|years|times|people|items|votes|posts)\b",
    re.IGNORECASE,
)
_QUERY_YEAR_OR_MONTH_TOKEN_RE = re.compile(
    r"^(?:20\d{2}|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)$",
    re.IGNORECASE,
)
_PROPER_NOUN_MID_RE = re.compile(r"(?<!^)(?<!\.\s)(?<!\?\s)(?<!\!\s)\b([A-Z][a-zA-Z0-9_]{2,})\b")
_HYPHEN_PROPER_RE = re.compile(r"(?<!^)\b([A-Z][a-z]+-[A-Z][a-z]+)\b")
_PROPER_NOUN_IGNORE: frozenset[str] = frozenset(
    {
        "cfuk", "minecraft", "april", "fools", "christmas", "great", "north", "road",
        "the", "new", "old", "server", "world", "event", "contest", "race", "raid",
        "day", "hunt", "edition", "issue", "issues", "map", "spawn", "java",
    }
)
# Mutually exclusive event-variant conflict groups (query mentions X while card is about Y)
_VARIANT_CONFLICT_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"boat", "submarine", "underwater", "train", "bullet", "vehicle", "car", "carpark", "horse"}),
    frozenset({"poker", "blackjack", "roulette", "chess"}),
    frozenset({"demolition", "mansion", "skyscraper"}),
    frozenset({"gravity", "ocean", "upside"}),
    frozenset({"valve", "steamenforcement", "mojang", "mcenforcement"}),
)
_GENERIC_PLAYER_COLLISIONS: frozenset[str] = frozenset(
    {
        "red", "boss", "server", "system", "deleted", "user", "unknown", "player",
        "admin", "mod", "bot", "host", "apple", "cube", "stone", "ender", "santa",
        "grinch", "ironfarm", "creeperfarm", "goldfarm", "raidfarm", "pigmanfarm",
    }
)

# Voice bank pairing & retrieval relevance cutoffs (exposed for callers & tests)
VOICE_PAIR_MAX_GAP_SECONDS = 90.0
VOICE_RELEVANCE_CUTOFF = 0.26

# Query/sender-level isolation guard matching live recall_cfuk_memory_snippets
QUERY_GUARD_SUBSTRINGS: tuple[str, ...] = (
    "miracle",
    "involker",
    "invo",
    "disguise",
)
_QUERY_GUARD_ALT_RE = re.compile(r"(?<![a-z])alts?(?![a-z])", re.IGNORECASE)
_ISO_DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_ISO_YEAR_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_OLD_SECRETS_NAME_RE = re.compile(r"old[\s_-]*player[\s_-]*secrets", re.IGNORECASE)

# Generic single-word / noisy phrases that must never trigger an alias-only event card hit
_GENERIC_EVENT_ALIASES: frozenset[str] = frozenset(
    {
        "spawn", "warp", "hub", "server", "player", "players", "minecraft", "cfuk",
        "online", "chat", "general", "history", "event", "events", "forum", "thread",
        "update", "build", "base", "shop", "mall", "farm", "map", "world", "game",
        "ban", "help", "support", "question", "idea", "ideas", "test", "cube",
        "memories", "the 1", "/warp spawn", "/warp hub", "/warp mall",
    }
)

# Pure-reaction / backchannel / filler tokens excluded as standalone voice-bank replies
_PURE_REACTION_TOKENS: frozenset[str] = frozenset(
    {
        "lol", "lolz", "lmao", "lmaoo", "lmfao", "rofl", "xd", "kek", "kekw", "lul", "lulz",
        "ha", "he", "ja", "heh", "hehe", "haha", "hahaha", "ahahaha",
        "yeah", "yea", "ye", "yes", "yep", "yup", "ya", "yah", "nah", "nope", "no", "naw",
        "ok", "okay", "k", "kk", "oki", "okie", "alr", "alright", "aight", "ight",
        "bruh", "bro", "oof", "rip", "f", "damn", "dang", "welp", "yikes", "sheesh",
        "nice", "noice", "cool", "neat", "sick", "pog", "poggers", "based", "true",
        "fr", "real", "same", "fair", "valid", "right", "mood", "this", "word", "bet", "cap",
        "oh", "ah", "ahh", "ahhh", "hmm", "hmmm", "huh", "eh", "meh", "uh", "um", "ugh",
        "wow", "whoa", "woah", "ooh", "oop", "oops", "phew", "ayy", "ayo",
        "hi", "hey", "yo", "hello", "sup", "wb", "welcome", "gn", "nn", "gm",
        "evening", "morning", "night", "cya", "bye", "brb", "gtg", "afk",
        "ty", "thx", "thanks", "np", "yw", "gg", "wp", "gl", "hf", "ez", "gz", "grats",
        "congrats", "wdym", "wtf", "wth", "omg", "omfg", "idk", "idc", "smh", "ikr",
        "tbh", "ngl", "mb", "nvm", "wait", "what", "why", "who", "where", "when", "how",
        "crap", "heck", "here", "sleep", "ded", "dead", "anyway",
    }
)

_DISCORD_EMOJI_RE = re.compile(r"<a?:[A-Za-z0-9_]+:\d+>|:[\w+-]+:")
_ELONGATED_REACTION_RE = re.compile(
    r"^(?:a+h+|o+h+|h+m+|u+h+|e+h+|m+h+m+|y+e+a*h*|n+a+h+|o+o+f+|r+i+p+|"
    r"w+o+w+|b+r+u+h+|o+k+a*y*|l+o+l+|l+m+f*a+o+|(?:ha|he|ja|lo){2,}[a-z]*|"
    r"x+d+|n+o+p*e*|y+u+p+|y+e+p+|h+e+y+|h+i+|y+o+|w+h+a+t+|h+u+h+|d+a+m+n+|"
    r"n+i+c+e+|s+a+m+e+|t+y+|g+g+|w+b+|a+y+o*|o+o+p+s*)$",
    re.IGNORECASE,
)
_KAOMOJI_ONLY_RE = re.compile(r"^[\s\\/_()\-^~*.,!?;:<>@oOxXツ¯]+$")

EMBED_HUMAN_CHANNELS: tuple[str, ...] = (
    "general",
    "off-topic",
    "hecks-redstone-brain",
    "community-events",
    "history",
    "forum-build-discussions",
    "forum-ideas-and-suggestions",
)

EMBED_EXTRA_SOURCES: tuple[str, ...] = (
    "cfuk_lore_doc",
    "web_forum",
)

# ---------------------------------------------------------------------------
# Strict Isolation, Bot Exclusion & Redaction
# ---------------------------------------------------------------------------

BOT_AUTHOR_NORMS: frozenset[str] = frozenset(
    {
        "broonie2.1",
        "broonie2.2",
        "broonie2.3",
        "broonie2.4",
        "dealerbot",
        "cfuk_system",
        "mee6",
        "nandbot",
        "carl-bot",
        "kdbot",
        "wordle",
        "serverstats",
        "utsr bot",
        "dyno",
        "yagpdb",
        "poketwo",
        "mudae",
        "rythm",
        "groovy",
        "fredboat",
        "koya",
        "dank memer",
        "tatsu",
        "probot",
        "hydra",
        "server",
        "system",
        "console",
        "cfuk-bridge",
        "discordsrv",
        "blackjack",
        "blackjack bot",
        "unbelievaboat",
        "ticket tool",
        "wick",
        "statbot",
        "bump reminder",
        "disboard",
        "crazy-fools.uk",
        "crazy-fools uk",
        "cfuk",
    }
)

_BOT_AUTHOR_RE = re.compile(
    r"(?:^broonie2\.\d+$|\bbot$|#bot$|\[bot\]|\bwebhook\b)",
    re.IGNORECASE,
)

# Strict Roshrak <-> Miracle_Involker isolation (never index or return alt links)
_MIRACLE_FORBIDDEN_RE = re.compile(
    r"(?:miracle[_\s-]*involker|\binvolker\b|\binvo\b|sweatydaddy|"
    r"mc_chat_responder|roshrak['’]?s\s+alt|my\s+alt\s+account|"
    r"same\s+person\s+as\s+roshrak|disguise\s+as\s+alt|hermes\s+agent|"
    r"aistudio2api|antigravity_tools)",
    re.IGNORECASE,
)

_MIRACLE_AUTHOR_NORMS: frozenset[str] = frozenset(
    {
        "miracle_involker",
        "miracle involker",
        "involker",
        "invo",
    }
)

# DiscordSRV / Minecraft bridge system lines (relayed under player's webhook author!)
_BRIDGE_EVENT_RE = re.compile(
    r"^(?::(?:arrow_right|arrow_left|person_standing|person_walking|keyboard|"
    r"skull|medal|trophy|sparkles|tada|star|crossed_swords):|"
    r".*\b(?:has completed the advancement|has made the advancement|"
    r"has reached the goal|has completed the challenge|"
    r"is now afk!?|is no longer afk!?|"
    r"logged in to crazy-fools|left crazy-fools|"
    r"has joined the challenge server|has left the challenge server|"
    r"joined the game|left the game)\b)",
    re.IGNORECASE,
)

_URL_ONLY_RE = re.compile(r"^(?:https?://\S+\s*)+$", re.IGNORECASE)
_COMMAND_ONLY_RE = re.compile(r"^(?:[!/.?][a-zA-Z0-9_-]+(?:\s+\S+){0,4})$")

_SECRET_REDACTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"\b[A-Za-z0-9_-]{24,28}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{12,}"),
    re.compile(
        r"(?i)(?:api_key|proxy_api_key|discord_token|token|password|secret)\s*[:=]\s*['\"]?[^\s'\";]+"
    ),
    re.compile(r"/home/[A-Za-z0-9._-]+/[^\s'\"<>]+"),
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
        "could", "did", "do", "does", "for", "from", "got", "had", "has", "have",
        "he", "her", "here", "him", "his", "how", "i", "if", "in", "into", "is",
        "it", "its", "just", "me", "my", "no", "not", "now", "of", "on", "one",
        "or", "our", "out", "re", "s", "she", "so", "some", "t", "than", "that",
        "the", "their", "them", "then", "there", "these", "they", "this", "to",
        "up", "us", "was", "we", "were", "what", "when", "where", "which", "who",
        "why", "will", "with", "would", "you", "your", "ve", "ll", "d", "m",
        "am", "im", "dont", "cant", "wont", "isnt", "arent", "wasnt", "didnt",
        "about", "anyone", "anybody", "anything", "something", "someone", "very",
        "really", "actually", "literally", "like", "know", "think", "get", "go",
        "going", "see", "look", "make", "take", "come", "want", "need", "use",
    }
)

# Safe CFUK aliases/nicknames ONLY (strictly ZERO Miracle_Involker / alt links)
_SAFE_ALIASES: dict[str, str] = {
    "broonie": "broonie",
    "brwnie": "broonie",
    "boss": "broonie",
    "bossu": "broonie",
    "p0licy": "policy",
    "pol": "policy",
    "edi______": "policy",
    "edi__": "policy",
    "edi": "policy",
    "hekatonkires": "heck",
    "heckatonckires": "heck",
    "hek": "heck",
    "heck": "heck",
    "astroy300": "astroy",
    "astroy_1": "astroy",
    "astroy": "astroy",
    "raelon225": "raelon",
    "rae": "raelon",
    "scotnand": "nand",
    "nand": "nand",
    "shield543": "shield",
    "warmerpenguin": "penguin",
    "stinkybacon": "stinky",
    "arrowsmaster": "arrows",
    "billybobjrsr225": "billybob",
    "tuxedodolphin": "tux",
    "roshak": "roshrak",
    "rosh": "roshrak",
    "roshrak": "roshrak",
    "404thread": "404thread",
    "404": "404thread",
    "wrb3_": "wrb3",
    "wrb3": "wrb3",
    "ifarm": "ironfarm",
    "cfarm": "creeperfarm",
    "gfarm": "goldfarm",
    "rfarm": "raidfarm",
    "zpf": "pigmanfarm",
}

# Lightweight CFUK semantic concept clusters for CPU recall beyond lexical match
_CONCEPT_CLUSTERS: dict[str, tuple[str, ...]] = {
    "teleport_warp": (
        "warp", "warps", "tp", "tpa", "tpaccept", "teleport", "coords", "coord",
        "xyz", "portal", "nether", "highway", "hub", "spawn", "waystone",
    ),
    "farm_redstone": (
        "farm", "farms", "redstone", "hopper", "piston", "observer", "comparator",
        "ironfarm", "creeperfarm", "goldfarm", "raidfarm", "pigmanfarm",
        "shulker", "sorter", "storage", "chunk", "loader", "spawner", "mob",
        "witch", "guardian", "slime", "enderman", "wither", "villager",
    ),
    "grief_ban_mod": (
        "grief", "griefed", "griefer", "steal", "stole", "stolen", "theft",
        "ban", "banned", "unban", "appeal", "rule", "rules", "admin", "mod",
        "moderator", "rollback", "coreprotect", "report", "trapping", "hack",
        "hacked", "hacker", "xray", "cheat", "shame", "chest", "locked",
    ),
    "economy_shop": (
        "shop", "shops", "buy", "sell", "selling", "buying", "price", "prices",
        "diamond", "diamonds", "emerald", "emeralds", "trade", "trading",
        "economy", "market", "mall", "currency", "points", "vote", "auction",
        "cheap", "expensive", "stock", "restock", "job", "jobs",
    ),
    "history_lore": (
        "history", "lore", "old", "archive", "classic", "museum", "2010", "2011",
        "2012", "2013", "2014", "2015", "era", "legacy", "wiki", "podcast",
        "cfmp", "newsletter", "memorial", "monument", "conservation", "restore",
        "restoration", "ancient", "remember", "original", "founder",
    ),
    "events_community": (
        "event", "events", "contest", "competition", "halloween", "christmas",
        "easter", "birthday", "anniversary", "party", "tournament", "challenge",
        "prize", "winner", "hunt", "scavenger", "dragon", "festival", "buildoff",
    ),
    "server_tech": (
        "lag", "lagging", "laggy", "tps", "crash", "crashed", "restart", "reboot",
        "down", "offline", "ping", "disconnect", "kicked", "plugin", "update",
        "version", "paper", "spigot", "bukkit", "fabric", "modpack", "map",
        "bluemap", "dynmap", "border", "worldborder", "backup", "reset",
    ),
    "builds_places": (
        "build", "building", "base", "castle", "bedrock", "city", "town",
        "village", "tower", "bridge", "cathedral", "island", "skyblock",
        "settlement", "project", "schematic", "litematica", "utopia", "fyra",
        "republic", "apple", "temple", "statue",
    ),
    "combat_mobs": (
        "kill", "killed", "killer", "bunny", "rabbit", "pvp", "murder", "death",
        "died", "dead", "sword", "armor", "elytra", "trident", "mace", "boss",
        "warden", "wither", "creeper", "phantom", "raid", "trial", "chamber",
    ),
    "greeting_social": (
        "hello", "hey", "yo", "wb", "welcome", "morning", "evening", "night",
        "gn", "gg", "ty", "thanks", "thank", "grats", "gz", "congrats", "afk",
        "brb", "cya", "bye", "rip", "oof", "bruh", "lmao", "lol", "haha",
    ),
}

_TOKEN_TO_CONCEPTS: dict[str, list[str]] = {}
for _cname, _words in _CONCEPT_CLUSTERS.items():
    for _w in _words:
        _TOKEN_TO_CONCEPTS.setdefault(_w, []).append(_cname)

_WORD_RE = re.compile(r"[a-z0-9_']+", re.IGNORECASE)
_FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
_RESPONDER_LOG_TS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}),(\d{3})"
)
_RESPONDER_SENT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\[INFO\]\s+Sent chat \([^)]*\):\s*(.+)$"),
    re.compile(r"\[INFO\]\s+Typing into Minecraft:\s*(.+)$"),
    re.compile(r"\[INFO\]\s+Ignoring bot's own chat echo:\s*(.+)$"),
    re.compile(r"\[INFO\]\s+New player joined:.*?Sending '([^']+)'"),
)

# ---------------------------------------------------------------------------
# Safety & Normalization Helpers
# ---------------------------------------------------------------------------


def sanitize_text(text: str) -> str:
    """Redact credentials, tokens, and local filesystem paths."""
    if not text:
        return ""
    s = str(text)
    for pat in _SECRET_REDACTION_PATTERNS:
        s = pat.sub("[REDACTED]", s)
    return s


def normalize_author(author: str) -> str:
    s = (author or "").strip().lower()
    if s.endswith("#0000"):
        s = s[:-5]
    return s


def canonical_author(author: str) -> str:
    an = normalize_author(author)
    if not an:
        return ""
    if is_miracle_author(an) or is_bot_author(an, an):
        return ""
    return _SAFE_ALIASES.get(an, an)


def is_bot_author(author: str, author_norm: str = "") -> bool:
    an = normalize_author(author_norm or author)
    if not an:
        return True
    if an in BOT_AUTHOR_NORMS:
        return True
    if _BOT_AUTHOR_RE.search(an):
        return True
    return False


def is_miracle_author(author: str, author_norm: str = "") -> bool:
    for val in (author, author_norm):
        low = (val or "").strip().lower()
        if not low:
            continue
        if low in _MIRACLE_AUTHOR_NORMS:
            return True
        if "miracle_involker" in low or "miracle involker" in low or "involker" in low:
            return True
    return False


def is_miracle_text(text: str) -> bool:
    if not text:
        return False
    return bool(_MIRACLE_FORBIDDEN_RE.search(text))


def is_bridge_event_text(text: str) -> bool:
    if not text:
        return True
    s = text.strip()
    if not s:
        return True
    return bool(_BRIDGE_EVENT_RE.match(s))


def is_blocked_query_or_sender(query: str, sender: str = "") -> bool:
    """Query/sender-level isolation guard matching live recall_cfuk_memory_snippets.

    Blocks queries or senders containing miracle, involker, invo, alt, alts, or
    disguise so shared chat memory can never leak alt-account links.
    """
    for raw in (query, sender):
        low = (raw or "").strip().lower()
        if not low:
            continue
        if any(k in low for k in QUERY_GUARD_SUBSTRINGS):
            return True
        if _QUERY_GUARD_ALT_RE.search(low):
            return True
    return False


def is_old_player_secrets_chunk(source: str, channel_name: str, content: str = "") -> bool:
    """Exclude ALL chunks from archive:old_player_secrets.md unconditionally."""
    ch = (channel_name or "").strip()
    src = (source or "").strip()
    return bool(_OLD_SECRETS_NAME_RE.search(ch) or _OLD_SECRETS_NAME_RE.search(src))


def is_old_player_secrets_alt_chunk(source: str, channel_name: str, content: str = "") -> bool:
    """Backwards-compatible alias — all old_player_secrets.md chunks are excluded."""
    return is_old_player_secrets_chunk(source, channel_name, content)


def is_pure_reaction(text: str) -> bool:
    """Return True if a message is a pure reaction/backchannel/emoji/number."""
    raw = (text or "").strip()
    if not raw:
        return True
    if _KAOMOJI_ONLY_RE.match(raw):
        return True
    # Strip Discord custom emojis (:name: / <:name:id>) and non-word punctuation
    cleaned = _DISCORD_EMOJI_RE.sub(" ", raw)
    cleaned = re.sub(r"[^\w\s']", " ", cleaned)
    toks = [t.lower().strip("'_") for t in cleaned.split() if t.strip("'_")]
    if not toks:
        return True
    # Counting-channel / bare numeric messages
    if all(t.isdigit() for t in toks):
        return True
    if len(toks) == 1:
        t = toks[0]
        if t in _PURE_REACTION_TOKENS or _ELONGATED_REACTION_RE.match(t) or len(t) <= 2:
            return True
    if len(toks) <= 3 and all(
        t in _PURE_REACTION_TOKENS or _ELONGATED_REACTION_RE.match(t) for t in toks
    ):
        return True
    return False


def row_is_allowed(
    source: str,
    channel_name: str,
    author: str,
    author_norm: str,
    content: str,
    media_notes: str = "",
    is_dm: int = 0,
    allow_bridge_events: bool = False,
) -> bool:
    """Enforce strict exclusion of bots, Miracle_Involker, alt logs, and DMs."""
    if int(is_dm or 0) != 0:
        return False
    ch_low = (channel_name or "").strip().lower()
    if ch_low == "ingame:asdfasfd":
        return False
    if is_old_player_secrets_alt_chunk(source, channel_name, content):
        return False
    # Allow archive/lore pseudo-authors on non-Discord lore sources
    src_low = (source or "").strip().lower()
    is_archive_doc = src_low in ("cfuk_lore_doc", "web_forum", "wiki", "web_news", "web_page")
    if is_miracle_author(author, author_norm):
        return False
    if not is_archive_doc and is_bot_author(author, author_norm):
        return False
    if is_miracle_text(channel_name) or is_miracle_text(content) or is_miracle_text(media_notes):
        return False
    if not allow_bridge_events and is_bridge_event_text(content):
        return False
    return True


def _norm_sent_text(text: str) -> str:
    s = re.sub(r"\s+", " ", (text or "").strip()).lower()
    return s


def _norm_sent_text_nopunct(text: str) -> str:
    s = _norm_sent_text(text)
    s = re.sub(r"[.!?,;:]+$", "", s).strip()
    return s


# ---------------------------------------------------------------------------
# SQLite & sqlite-vec Helpers
# ---------------------------------------------------------------------------


def discover_vec0_extension_path() -> str | None:
    """Locate sqlite-vec's vec0 loadable extension without requiring venv activation."""
    env_p = os.environ.get("SQLITE_VEC_EXTENSION", "").strip()
    if env_p and Path(env_p).exists():
        return env_p[:-3] if env_p.endswith(".so") else env_p

    try:
        import sqlite_vec  # type: ignore

        return sqlite_vec.loadable_path()
    except Exception:
        pass

    home = Path.home()
    candidates = [
        str(CODE_DIR / ".venv" / "lib" / "python*" / "site-packages" / "sqlite_vec" / "vec0.so"),
        str(home / "CFUK" / "shadow_responder" / ".venv" / "lib" / "python*" / "site-packages" / "sqlite_vec" / "vec0.so"),
        str(home / ".cache" / "uv" / "archive-v0" / "*" / "sqlite_vec" / "vec0.so"),
    ]
    for pattern in candidates:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[0][:-3]
    return None


def load_sqlite_vec(conn: sqlite3.Connection) -> bool:
    """Load sqlite-vec into an open SQLite connection."""
    try:
        conn.enable_load_extension(True)
        try:
            try:
                import sqlite_vec  # type: ignore

                sqlite_vec.load(conn)
                return True
            except Exception:
                ext = discover_vec0_extension_path()
                if not ext:
                    return False
                conn.load_extension(ext)
                return True
        finally:
            try:
                conn.enable_load_extension(False)
            except Exception:
                pass
    except Exception:
        return False


def resolve_retrieval_db_path(
    db_path: Path | str = DEFAULT_DB_PATH,
    retrieval_db_path: Path | str | None = None,
) -> Path | None:
    """Resolve optional separate retrieval DB path.

    Returns None when co-located with `db_path` (default for shadow DB & tests).
    Honors explicit `retrieval_db_path` argument first, then `CFUK_RETRIEVAL_DB` env var.
    """
    raw: Path | str | None = retrieval_db_path
    if raw is None:
        env_val = os.environ.get("CFUK_RETRIEVAL_DB", "").strip()
        raw = env_val if env_val else None
    if not raw:
        return None
    p_ret = Path(raw).expanduser()
    try:
        if p_ret.resolve() == Path(db_path).expanduser().resolve():
            return None
    except Exception:
        if str(p_ret) == str(db_path):
            return None
    return p_ret


def _sqlite_uri(path: Path, mode: str | None = None) -> str:
    """Build a SQLite file URI with special characters safely percent-encoded."""
    encoded = url_quote(str(path.expanduser().resolve()), safe="/:")
    return f"file:{encoded}?mode={mode}" if mode else f"file:{encoded}"


def open_db(
    db_path: Path | str = DEFAULT_DB_PATH,
    *,
    read_only: bool = True,
    with_vec: bool = True,
    retrieval_db_path: Path | str | None = None,
) -> tuple[sqlite3.Connection, bool]:
    """Open SQLite DB(s) with concurrency-safe timeouts (WAL + busy_timeout).

    When `retrieval_db_path` (or `CFUK_RETRIEVAL_DB`) points to a separate file:
      - `read_only=True`: opens `db_path` read-only and ATTACHes `retrieval_db_path`
        read-only as schema `ret` (if it exists).
      - `read_only=False`: opens `retrieval_db_path` read-write as `main` (creating it
        if needed) and ATTACHes `db_path` read-only as `src` so live `cfuk_memory.db`
        is never written during retrieval builds/refreshes.
    """
    p_main = Path(db_path).expanduser()
    p_ret = resolve_retrieval_db_path(p_main, retrieval_db_path)

    if read_only:
        conn = sqlite3.connect(_sqlite_uri(p_main, "ro"), uri=True, timeout=30.0)
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA query_only = ON")
        if p_ret is not None and p_ret.exists():
            # ATTACH read-only separate derived retrieval DB as `ret`
            conn.execute("ATTACH DATABASE ? AS ret", (_sqlite_uri(p_ret, "ro"),))
    else:
        if p_ret is not None:
            # Separate derived DB mode: write ONLY to p_ret (`main`), read `cfuk_messages` from `src` (ro)
            p_ret.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(_sqlite_uri(p_ret, "rwc"), uri=True, timeout=30.0)
            conn.execute("PRAGMA busy_timeout = 30000")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("ATTACH DATABASE ? AS src", (_sqlite_uri(p_main, "ro"),))
        else:
            conn = sqlite3.connect(str(p_main), timeout=30.0)
            conn.execute("PRAGMA busy_timeout = 30000")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA cache_size = -32000")
    conn.row_factory = sqlite3.Row
    has_vec = load_sqlite_vec(conn) if with_vec else False
    return conn, has_vec


def _schema_has_table(conn: sqlite3.Connection, table_name: str, schema: str = "main") -> bool:
    try:
        return (
            conn.execute(
                f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name=?",
                (table_name,),
            ).fetchone()
            is not None
        )
    except sqlite3.OperationalError:
        return False


def _ret_schema(conn: sqlite3.Connection) -> str:
    """Return schema name ('ret' if attached separate retrieval DB, else 'main')."""
    dbs = {str(r[1]) for r in conn.execute("PRAGMA database_list").fetchall()}
    if "ret" in dbs:
        return "ret"
    return "main"


def _src_schema(conn: sqlite3.Connection) -> str:
    """Return schema name holding `cfuk_messages` ('src' if separate build mode, else 'main')."""
    dbs = {str(r[1]) for r in conn.execute("PRAGMA database_list").fetchall()}
    if "src" in dbs:
        return "src"
    return "main"


def _event_cards_schema(conn: sqlite3.Connection) -> str | None:
    """Return schema holding `event_cards`: prefer `main`, fall back to attached `ret`, else None."""
    if _schema_has_table(conn, "event_cards", "main"):
        return "main"
    dbs = {str(r[1]) for r in conn.execute("PRAGMA database_list").fetchall()}
    if "ret" in dbs and _schema_has_table(conn, "event_cards", "ret"):
        return "ret"
    return None


def _msg_order_schema(conn: sqlite3.Connection) -> str | None:
    """Return schema holding populated `msg_order`: prefer `main`, fall back to `ret`, else None."""
    dbs: set[str] | None = None
    for schema in ("main", "ret"):
        if schema == "ret":
            if dbs is None:
                dbs = {str(r[1]) for r in conn.execute("PRAGMA database_list").fetchall()}
            if "ret" not in dbs:
                continue
        if not _schema_has_table(conn, "msg_order", schema):
            continue
        if conn.execute(f"SELECT 1 FROM {schema}.msg_order LIMIT 1").fetchone() is not None:
            return schema
    return None


def commit_with_retry(conn: sqlite3.Connection, max_retries: int = 8) -> None:
    """Commit with bounded backoff to coexist peacefully with concurrent Item 2 writes."""
    delay = 0.15
    for attempt in range(max_retries):
        try:
            conn.commit()
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == max_retries - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.8, 3.0)


def execute_write_with_retry(
    conn: sqlite3.Connection,
    fn: Callable[[], Any],
    max_retries: int = 8,
) -> Any:
    """Run a write operation with retry on transient SQLite lock contention."""
    delay = 0.15
    for attempt in range(max_retries):
        try:
            res = fn()
            conn.commit()
            return res
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == max_retries - 1:
                raise
            try:
                conn.rollback()
            except Exception:
                pass
            time.sleep(delay)
            delay = min(delay * 1.8, 3.0)
    return None


def log_progress(msg: str, progress_log: Path = DEFAULT_PROGRESS_LOG) -> None:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {msg}"
    progress_log.parent.mkdir(parents=True, exist_ok=True)
    with progress_log.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()


# ---------------------------------------------------------------------------
# Deterministic Local CPU Encoder (384-dim float32, cosine-ready)
# ---------------------------------------------------------------------------


def tokenize_text(text: str) -> list[str]:
    """Deterministic lowercase tokenizer returning alphanumeric tokens."""
    if not text:
        return []
    raw = _WORD_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw:
        t = tok.strip("'_")
        if len(t) >= 2:
            out.append(t)
    return out


class LocalCpuEncoder:
    """Small deterministic CPU encoder with zero external runtime dependencies.

    Combines IDF-weighted unigrams, word bigrams, character 3/4-grams, safe CFUK
    canonical entity aliases, and lightweight domain concept buckets projected
    via BLAKE2b signed 2-hash feature hashing into 384-dim L2-normalized float32.
    """

    def __init__(
        self,
        dim: int = EMBEDDING_DIM,
        idf_map: dict[str, float] | None = None,
        default_idf: float = 4.5,
    ) -> None:
        self.dim = dim
        self.idf_map = idf_map or {}
        self.default_idf = default_idf
        self._feat_cache: dict[str, tuple[int, float, int, float]] = {}

    def _project_feature(self, feat: str) -> tuple[int, float, int, float]:
        cached = self._feat_cache.get(feat)
        if cached is not None:
            return cached
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h1, h2 = struct.unpack("<II", digest)
        i1 = h1 % self.dim
        s1 = 1.0 if ((h1 >> 31) & 1) == 0 else -1.0
        i2 = h2 % self.dim
        s2 = 1.0 if ((h2 >> 31) & 1) == 0 else -1.0
        val = (i1, s1, i2, s2)
        if len(self._feat_cache) < 120_000:
            self._feat_cache[feat] = val
        return val

    def encode_vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = tokenize_text(text)
        if not tokens:
            return vec

        # Cap token length for predictable <1ms encode time on long lore chunks
        if len(tokens) > 360:
            tokens = tokens[:360]

        tf = Counter(tokens)
        content_tokens: list[str] = []
        seen_concepts: set[str] = set()

        for tok, count in tf.items():
            sublinear_tf = 1.0 + math.log(count)
            is_stop = tok in _STOPWORDS
            idf = 0.25 if is_stop else self.idf_map.get(tok, self.default_idf)
            w = sublinear_tf * idf
            i1, s1, i2, s2 = self._project_feature(f"u:{tok}")
            vec[i1] += s1 * w
            vec[i2] += s2 * (w * 0.5)

            canon = _SAFE_ALIASES.get(tok)
            if canon:
                cw = sublinear_tf * max(idf, 3.5) * 0.9
                ci1, cs1, ci2, cs2 = self._project_feature(f"e:{canon}")
                vec[ci1] += cs1 * cw
                vec[ci2] += cs2 * (cw * 0.5)

            concepts = _TOKEN_TO_CONCEPTS.get(canon or tok)
            if concepts:
                for cname in concepts:
                    if cname not in seen_concepts:
                        seen_concepts.add(cname)
                        kw = 1.3
                        ki1, ks1, ki2, ks2 = self._project_feature(f"c:{cname}")
                        vec[ki1] += ks1 * kw
                        vec[ki2] += ks2 * (kw * 0.5)

            if not is_stop and len(tok) >= 4:
                # Character 3-grams and 4-grams (subword morphology / typo resilience)
                padded = f"<{tok}>"
                gw = (0.32 * min(idf, 5.0)) / max(1, len(tok) - 1)
                for n in (3, 4):
                    if len(padded) >= n:
                        for j in range(len(padded) - n + 1):
                            gram = padded[j : j + n]
                            gi1, gs1, _, _ = self._project_feature(f"g{n}:{gram}")
                            vec[gi1] += gs1 * gw

        for tok in tokens:
            if tok not in _STOPWORDS:
                content_tokens.append(_SAFE_ALIASES.get(tok, tok))

        # Word bigrams on content tokens (captures multi-word events/places)
        bigram_cap = min(len(content_tokens) - 1, 160)
        for j in range(bigram_cap):
            a = content_tokens[j]
            b = content_tokens[j + 1]
            if a == b:
                continue
            bw = 0.85 * math.sqrt(
                self.idf_map.get(a, self.default_idf)
                * self.idf_map.get(b, self.default_idf)
            )
            bi1, bs1, bi2, bs2 = self._project_feature(f"b:{a}_{b}")
            vec[bi1] += bs1 * bw
            vec[bi2] += bs2 * (bw * 0.5)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 1e-12:
            inv = 1.0 / norm
            vec = [v * inv for v in vec]
        return vec

    def encode_bytes(self, text: str) -> bytes:
        vec = self.encode_vector(text)
        return struct.pack(f"<{self.dim}f", *vec)


# ---------------------------------------------------------------------------
# Responder Cutoff & Sent-Log Parser
# ---------------------------------------------------------------------------


def parse_responder_log(
    log_path: Path = DEFAULT_RESPONDER_LOG,
) -> dict[str, Any]:
    """Read responder first-run timestamp and all responder-sent chat strings.

    `~/.local/share/mc_chat_responder.log` uses local machine time (+07:00 on
    tonelico-nix). We convert line 1 to UTC epoch so comparison against
    `cfuk_messages.ts_unix` (UTC) is exact.
    """
    local_tz = dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
    first_line = ""
    first_local_iso = ""
    first_utc_iso = ""
    cutoff_unix: float | None = None
    sent_exact: set[str] = set()
    sent_nopunct: set[str] = set()
    sent_long_prefixes: set[str] = set()
    total_sent_events = 0

    if not log_path.exists():
        return {
            "exists": False,
            "log_path": str(log_path),
            "first_line": "",
            "first_local_iso": "",
            "first_utc_iso": "",
            "cutoff_unix": None,
            "sent_exact": sent_exact,
            "sent_nopunct": sent_nopunct,
            "sent_long_prefixes": sent_long_prefixes,
            "total_sent_events": 0,
        }

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh):
            stripped = line.rstrip("\r\n")
            if lineno == 0:
                first_line = stripped
                m_ts = _RESPONDER_LOG_TS_RE.match(stripped)
                if m_ts:
                    base = dt.datetime.strptime(m_ts.group(1), "%Y-%m-%d %H:%M:%S")
                    ms = int(m_ts.group(2))
                    local_dt = base.replace(microsecond=ms * 1000, tzinfo=local_tz)
                    utc_dt = local_dt.astimezone(dt.timezone.utc)
                    first_local_iso = local_dt.isoformat()
                    first_utc_iso = utc_dt.isoformat()
                    cutoff_unix = utc_dt.timestamp()

            for pat in _RESPONDER_SENT_PATTERNS:
                m = pat.search(stripped)
                if m:
                    raw_msg = m.group(1).strip()
                    if raw_msg:
                        total_sent_events += 1
                        ne = _norm_sent_text(raw_msg)
                        np = _norm_sent_text_nopunct(raw_msg)
                        if ne:
                            sent_exact.add(ne)
                        if np:
                            sent_nopunct.add(np)
                        if len(ne) >= 30:
                            sent_long_prefixes.add(ne[:60])
                    break

    return {
        "exists": True,
        "log_path": str(log_path),
        "first_line": first_line,
        "first_local_iso": first_local_iso,
        "first_utc_iso": first_utc_iso,
        "cutoff_unix": cutoff_unix,
        "sent_exact": sent_exact,
        "sent_nopunct": sent_nopunct,
        "sent_long_prefixes": sent_long_prefixes,
        "total_sent_events": total_sent_events,
    }


def _matches_responder_sent(text: str, responder_info: dict[str, Any]) -> bool:
    ne = _norm_sent_text(text)
    if not ne:
        return True
    if ne in responder_info["sent_exact"]:
        return True
    np = _norm_sent_text_nopunct(text)
    if np and np in responder_info["sent_nopunct"]:
        return True
    if len(ne) >= 30 and ne[:60] in responder_info["sent_long_prefixes"]:
        return True
    return False


# ---------------------------------------------------------------------------
# Schema Initialization (Shadow DB Only)
# ---------------------------------------------------------------------------


def ensure_retrieval_schema(conn: sqlite3.Connection, has_vec: bool) -> None:
    """Create Item 3 retrieval & voice bank tables/indexes idempotently."""
    ddl = [
        """
        CREATE TABLE IF NOT EXISTS retrieval_build_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS retrieval_idf (
            token TEXT PRIMARY KEY,
            df INTEGER NOT NULL,
            idf REAL NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS retrieval_windows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            window_key TEXT NOT NULL UNIQUE,
            source TEXT NOT NULL,
            channel_name TEXT NOT NULL,
            anchor_msg_id INTEGER NOT NULL,
            start_msg_id INTEGER NOT NULL,
            end_msg_id INTEGER NOT NULL,
            msg_count INTEGER NOT NULL,
            msg_ids_json TEXT NOT NULL,
            authors_json TEXT NOT NULL,
            ts_start_unix REAL NOT NULL DEFAULT 0,
            ts_end_unix REAL NOT NULL DEFAULT 0,
            ts_iso TEXT NOT NULL DEFAULT '',
            window_text TEXT NOT NULL,
            embedded INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_ret_win_embedded ON retrieval_windows(embedded, id)",
        "CREATE INDEX IF NOT EXISTS idx_ret_win_anchor ON retrieval_windows(anchor_msg_id)",
        "CREATE INDEX IF NOT EXISTS idx_ret_win_chan ON retrieval_windows(source, channel_name)",
        """
        CREATE TABLE IF NOT EXISTS roshrak_voice_bank (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trigger TEXT NOT NULL,
            reply TEXT NOT NULL,
            ts TEXT NOT NULL,
            channel TEXT NOT NULL,
            ts_unix REAL NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT '',
            trigger_author TEXT NOT NULL DEFAULT '',
            trigger_author_norm TEXT NOT NULL DEFAULT '',
            trigger_msg_id INTEGER NOT NULL DEFAULT 0,
            reply_msg_id INTEGER NOT NULL UNIQUE,
            gap_seconds REAL NOT NULL DEFAULT 0,
            embedded INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_voice_embedded ON roshrak_voice_bank(embedded, id)",
        "CREATE INDEX IF NOT EXISTS idx_voice_trigger_author ON roshrak_voice_bank(trigger_author_norm)",
        "CREATE INDEX IF NOT EXISTS idx_voice_channel ON roshrak_voice_bank(channel)",
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS roshrak_voice_bank_fts USING fts5(
            trigger, reply, trigger_author, channel,
            content='roshrak_voice_bank', content_rowid='id', tokenize='porter unicode61'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS msg_order (
            id INTEGER PRIMARY KEY,
            source TEXT NOT NULL,
            channel_name TEXT NOT NULL DEFAULT '',
            channel_id TEXT NOT NULL DEFAULT '',
            ts_unix REAL NOT NULL DEFAULT 0,
            author_norm TEXT NOT NULL DEFAULT '',
            is_bot INTEGER NOT NULL DEFAULT 0,
            is_dm INTEGER NOT NULL DEFAULT 0
        )
        """,
    ]

    def _run_ddl() -> None:
        for stmt in ddl:
            conn.execute(stmt)
        vb_cols = {
            str(r["name"])
            for r in conn.execute("PRAGMA table_info(roshrak_voice_bank)").fetchall()
        }
        if "gap_seconds" not in vb_cols:
            conn.execute(
                "ALTER TABLE roshrak_voice_bank ADD COLUMN gap_seconds REAL NOT NULL DEFAULT 0"
            )
        if has_vec:
            conn.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_retrieval_windows "
                f"USING vec0(embedding float[{EMBEDDING_DIM}] distance_metric=cosine)"
            )
            conn.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_roshrak_voice_bank "
                f"USING vec0(embedding float[{EMBEDDING_DIM}] distance_metric=cosine)"
            )

    execute_write_with_retry(conn, _run_ddl)


def ensure_turn_expansion_index(
    conn: sqlite3.Connection,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> None:
    """Create covering index on cfuk_messages(source, channel_name, ts_unix, id)
    so +/-5 turn expansion stays <1ms even on the 1.85M-row in-game channel.

    Skipped automatically when `cfuk_messages` is ATTACHed read-only (`src` schema)
    in separate-retrieval-DB mode so live `cfuk_memory.db` is never mutated.
    """
    if _src_schema(conn) != "main":
        return
    existing = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_cfuk_msg_src_chan_ts'"
    ).fetchone()
    if existing:
        return
    t0 = time.perf_counter()
    log_progress("Creating covering index idx_cfuk_msg_src_chan_ts on cfuk_messages...", progress_log)
    execute_write_with_retry(
        conn,
        lambda: conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_cfuk_msg_src_chan_ts "
            "ON cfuk_messages(source, channel_name, ts_unix, id)"
        ),
    )
    log_progress(
        f"Created idx_cfuk_msg_src_chan_ts in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )


def _ensure_msg_order_indexes(
    conn: sqlite3.Connection,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> None:
    """Create covering indexes on `msg_order` inside `cfuk_retrieval.db`."""
    needed = (
        (
            "idx_msg_order_src_chan_ts",
            "CREATE INDEX IF NOT EXISTS idx_msg_order_src_chan_ts ON msg_order(source, channel_name, ts_unix, id)",
        ),
        (
            "idx_msg_order_src_chan_id",
            "CREATE INDEX IF NOT EXISTS idx_msg_order_src_chan_id ON msg_order(source, channel_name, id)",
        ),
        (
            "idx_msg_order_author_src",
            "CREATE INDEX IF NOT EXISTS idx_msg_order_author_src ON msg_order(author_norm, source, channel_name, ts_unix, id)",
        ),
    )
    existing = {
        str(r[0])
        for r in conn.execute(
            "SELECT name FROM main.sqlite_master WHERE type='index' AND tbl_name='msg_order'"
        ).fetchall()
    }
    missing_stmts = [stmt for name, stmt in needed if name not in existing]
    if not missing_stmts:
        return
    t0 = time.perf_counter()

    def _create_indexes() -> None:
        for stmt in missing_stmts:
            conn.execute(stmt)

    execute_write_with_retry(conn, _create_indexes)
    log_progress(
        f"Created {len(missing_stmts)} msg_order covering indexes in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )


def _build_msg_order_resumable(
    conn: sqlite3.Connection,
    *,
    rebuild: bool = False,
    batch_size: int = 50000,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> dict[str, int]:
    """Populate `msg_order` from `{src_s}.cfuk_messages` in resumable rowid-range batches."""
    src_s = _src_schema(conn)
    if rebuild:
        def _clear_mo() -> None:
            conn.execute("DROP INDEX IF EXISTS idx_msg_order_src_chan_ts")
            conn.execute("DROP INDEX IF EXISTS idx_msg_order_src_chan_id")
            conn.execute("DROP INDEX IF EXISTS idx_msg_order_author_src")
            conn.execute("DELETE FROM msg_order")
            conn.execute(
                "DELETE FROM retrieval_build_state WHERE key IN ('msg_order_built', 'msg_order_last_id')"
            )

        execute_write_with_retry(conn, _clear_mo)

    max_id_row = conn.execute(
        f"SELECT COALESCE(MAX(id), 0) FROM {src_s}.cfuk_messages"
    ).fetchone()
    max_src_id = int(max_id_row[0] or 0) if max_id_row else 0
    last_mo_id = int(_get_state(conn, "msg_order_last_id", "0") or "0")
    if not rebuild and _get_state(conn, "msg_order_built") == "1" and max_src_id <= last_mo_id:
        _ensure_msg_order_indexes(conn, progress_log=progress_log)
        total_mo = int(conn.execute("SELECT count(*) FROM msg_order").fetchone()[0])
        return {"inserted": 0, "last_id": last_mo_id, "total": total_mo}

    t0 = time.perf_counter()
    cur_id = last_mo_id
    inserted = 0
    batch_num = 0
    step = max(1000, int(batch_size))
    log_progress(
        f"Syncing msg_order from {src_s}.cfuk_messages (id {cur_id} -> {max_src_id}, batch={step})...",
        progress_log,
    )

    while cur_id < max_src_id:
        hi_id = min(cur_id + step, max_src_id)
        rows = conn.execute(
            f"""
            SELECT id, source, channel_name, channel_id, ts_unix, author, author_norm, is_dm
            FROM {src_s}.cfuk_messages
            WHERE id > ? AND id <= ?
            ORDER BY id ASC
            """,
            (cur_id, hi_id),
        ).fetchall()
        batch: list[tuple[Any, ...]] = []
        for r in rows:
            auth = str(r["author"] or "")
            an_raw = str(r["author_norm"] or "")
            an = normalize_author(an_raw or auth)
            is_bot = 1 if is_bot_author(auth, an_raw) else 0
            batch.append(
                (
                    int(r["id"]),
                    str(r["source"] or ""),
                    str(r["channel_name"] or ""),
                    str(r["channel_id"] or ""),
                    float(r["ts_unix"] or 0.0),
                    an,
                    is_bot,
                    int(r["is_dm"] or 0),
                )
            )

        def _commit_mo(b: list[tuple[Any, ...]] = batch, new_last: int = hi_id) -> None:
            if b:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO msg_order (
                        id, source, channel_name, channel_id, ts_unix,
                        author_norm, is_bot, is_dm
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    b,
                )
            conn.execute(
                "INSERT INTO retrieval_build_state(key, value) VALUES ('msg_order_last_id', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(new_last),),
            )

        execute_write_with_retry(conn, _commit_mo)
        inserted += len(batch)
        cur_id = hi_id
        batch_num += 1
        if batch_num == 1 or batch_num % 10 == 0 or cur_id >= max_src_id:
            log_progress(
                f"msg_order sync: id {cur_id}/{max_src_id} (+{inserted} rows) "
                f"elapsed={time.perf_counter() - t0:.1f}s",
                progress_log,
            )

    _ensure_msg_order_indexes(conn, progress_log=progress_log)
    _set_state(conn, "msg_order_last_id", str(max_src_id))
    _set_state(conn, "msg_order_built", "1")
    total_mo = int(conn.execute("SELECT count(*) FROM msg_order").fetchone()[0])
    log_progress(
        f"msg_order ready: total={total_mo} (+{inserted} new) in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )
    return {"inserted": inserted, "last_id": max_src_id, "total": total_mo}


def _set_state(conn: sqlite3.Connection, key: str, value: Any) -> None:
    val_str = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    execute_write_with_retry(
        conn,
        lambda: conn.execute(
            "INSERT INTO retrieval_build_state(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, val_str),
        ),
    )


def _get_state(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    rs = _ret_schema(conn)
    if not _schema_has_table(conn, "retrieval_build_state", rs):
        return default
    row = conn.execute(
        f"SELECT value FROM {rs}.retrieval_build_state WHERE key=?", (key,)
    ).fetchone()
    return str(row["value"]) if row else default


# ---------------------------------------------------------------------------
# Build Phase 1: Materialize Conversation Windows + Lore/Forum Rows
# ---------------------------------------------------------------------------


def _build_windows_if_needed(
    conn: sqlite3.Connection,
    *,
    rebuild: bool = False,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> int:
    src_s = _src_schema(conn)
    if not rebuild and _get_state(conn, "windows_materialized") == "1":
        cnt = int(conn.execute("SELECT count(*) FROM retrieval_windows").fetchone()[0])
        log_progress(f"Resuming: retrieval_windows already materialized ({cnt} rows)", progress_log)
        return cnt

    if rebuild:
        def _clear() -> None:
            conn.execute("DELETE FROM retrieval_windows")
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE name='vec_retrieval_windows'"
            ).fetchone():
                conn.execute("DELETE FROM vec_retrieval_windows")
            conn.execute(
                "DELETE FROM retrieval_build_state WHERE key IN "
                "('windows_materialized','idf_built','windows_embedded')"
            )
        execute_write_with_retry(conn, _clear)

    t0 = time.perf_counter()
    inserted_total = 0

    # 1A. 7 human Discord channels -> ~6 consecutive message windows (stride 4)
    mo_s = _msg_order_schema(conn)
    for ch in EMBED_HUMAN_CHANNELS:
        ch_t0 = time.perf_counter()
        if mo_s is not None:
            rows = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source = 'discord_chan' AND o.channel_name = ?
                ORDER BY o.ts_unix ASC, o.id ASC
                """,
                (ch,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = 'discord_chan' AND channel_name = ?
                ORDER BY ts_unix ASC, id ASC
                """,
                (ch,),
            ).fetchall()

        filtered: list[sqlite3.Row] = []
        for r in rows:
            content = (r["content"] or "").strip()
            if not content and not (r["media_notes"] or "").strip():
                continue
            if not row_is_allowed(
                r["source"],
                r["channel_name"],
                r["author"],
                r["author_norm"],
                content,
                r["media_notes"] or "",
                r["is_dm"],
                allow_bridge_events=False,
            ):
                continue
            filtered.append(r)

        # Split into time-coherent sessions, then window by ~6 consecutive msgs
        sessions: list[list[sqlite3.Row]] = []
        cur_sess: list[sqlite3.Row] = []
        last_ts = 0.0
        for r in filtered:
            ts_u = float(r["ts_unix"] or 0.0)
            if cur_sess and ts_u > 0 and last_ts > 0 and (ts_u - last_ts) > WINDOW_MAX_GAP_SECONDS:
                sessions.append(cur_sess)
                cur_sess = [r]
            else:
                cur_sess.append(r)
            if ts_u > 0:
                last_ts = ts_u
        if cur_sess:
            sessions.append(cur_sess)

        batch: list[tuple[Any, ...]] = []
        ch_wins = 0
        for sess in sessions:
            n = len(sess)
            i = 0
            while i < n:
                chunk = sess[i : i + WINDOW_SIZE]
                if not chunk:
                    break
                msg_ids = [int(x["id"]) for x in chunk]
                authors = sorted({str(x["author"]) for x in chunk if x["author"]})
                lines: list[str] = []
                for x in chunk:
                    txt = sanitize_text((x["content"] or "").strip())
                    mn = sanitize_text((x["media_notes"] or "").strip())
                    if mn and not txt:
                        txt = f"[media] {mn}"
                    elif mn:
                        txt = f"{txt} [media: {mn[:180]}]"
                    lines.append(f"{x['author']}: {txt[:420]}")
                wtext = "\n".join(lines)[:2200]
                if is_miracle_text(wtext):
                    if i + WINDOW_SIZE >= n:
                        break
                    i += WINDOW_STRIDE
                    continue
                anchor = chunk[len(chunk) // 2]
                wkey = f"win:discord_chan:{ch}:{msg_ids[0]}:{msg_ids[-1]}"
                batch.append(
                    (
                        wkey,
                        "discord_chan",
                        ch,
                        int(anchor["id"]),
                        msg_ids[0],
                        msg_ids[-1],
                        len(msg_ids),
                        json.dumps(msg_ids),
                        json.dumps(authors, ensure_ascii=False),
                        float(chunk[0]["ts_unix"] or 0.0),
                        float(chunk[-1]["ts_unix"] or 0.0),
                        str(chunk[-1]["ts_iso"] or ""),
                        wtext,
                    )
                )
                ch_wins += 1
                if i + WINDOW_SIZE >= n:
                    break
                i += WINDOW_STRIDE

            if len(batch) >= 1000:
                _insert_window_batch(conn, batch)
                inserted_total += len(batch)
                batch.clear()

        if batch:
            _insert_window_batch(conn, batch)
            inserted_total += len(batch)
            batch.clear()

        log_progress(
            f"Materialized channel '{ch}': {len(filtered)} msgs -> {ch_wins} windows "
            f"({time.perf_counter() - ch_t0:.2f}s)",
            progress_log,
        )

    # 1B. cfuk_lore_doc (chunked for sharp retrieval) + web_forum rows
    for src in EMBED_EXTRA_SOURCES:
        s_t0 = time.perf_counter()
        rows = conn.execute(
            f"""
            SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                   content, is_dm, media_notes
            FROM {src_s}.cfuk_messages
            WHERE source = ?
              AND lower(channel_name) NOT LIKE '%old_player_secrets%'
            ORDER BY id ASC
            """,
            (src,),
        ).fetchall()

        batch = []
        src_wins = 0
        for r in rows:
            raw_content = (r["content"] or "").strip()
            if not raw_content:
                continue
            if not row_is_allowed(
                r["source"],
                r["channel_name"],
                r["author"],
                r["author_norm"],
                raw_content,
                r["media_notes"] or "",
                r["is_dm"],
                allow_bridge_events=True,
            ):
                continue
            clean = sanitize_text(raw_content)
            msg_id = int(r["id"])
            ch_name = str(r["channel_name"] or src)
            author = str(r["author"] or src)
            ts_u = float(r["ts_unix"] or 0.0)
            ts_iso = str(r["ts_iso"] or "")

            if src == "cfuk_lore_doc" and len(clean) > LORE_CHUNK_CHARS + 200:
                chunk_idx = 0
                pos = 0
                while pos < len(clean):
                    piece = clean[pos : pos + LORE_CHUNK_CHARS].strip()
                    if piece and not is_miracle_text(piece):
                        wkey = f"lore:{msg_id}:{chunk_idx}"
                        wtext = f"[{ch_name}] {piece}"
                        batch.append(
                            (
                                wkey,
                                src,
                                ch_name,
                                msg_id,
                                msg_id,
                                msg_id,
                                1,
                                json.dumps([msg_id]),
                                json.dumps([author], ensure_ascii=False),
                                ts_u,
                                ts_u,
                                ts_iso,
                                wtext,
                            )
                        )
                        src_wins += 1
                        chunk_idx += 1
                    if pos + LORE_CHUNK_CHARS >= len(clean):
                        break
                    pos += LORE_CHUNK_STRIDE
            else:
                wkey = f"row:{src}:{msg_id}"
                wtext = f"[{ch_name}] {author}: {clean[:WEB_FORUM_MAX_CHARS]}"
                batch.append(
                    (
                        wkey,
                        src,
                        ch_name,
                        msg_id,
                        msg_id,
                        msg_id,
                        1,
                        json.dumps([msg_id]),
                        json.dumps([author], ensure_ascii=False),
                        ts_u,
                        ts_u,
                        ts_iso,
                        wtext,
                    )
                )
                src_wins += 1

            if len(batch) >= 1000:
                _insert_window_batch(conn, batch)
                inserted_total += len(batch)
                batch.clear()

        if batch:
            _insert_window_batch(conn, batch)
            inserted_total += len(batch)
            batch.clear()

        log_progress(
            f"Materialized source '{src}': {src_wins} chunks/rows "
            f"({time.perf_counter() - s_t0:.2f}s)",
            progress_log,
        )

    total_rows = int(conn.execute("SELECT count(*) FROM retrieval_windows").fetchone()[0])
    max_ts_row = conn.execute(
        f"SELECT MAX(ts_unix) FROM {src_s}.cfuk_messages WHERE ts_unix > 0"
    ).fetchone()
    max_db_ts = float(max_ts_row[0] or 0.0) if max_ts_row else 0.0
    max_id_row = conn.execute(f"SELECT MAX(id) FROM {src_s}.cfuk_messages").fetchone()
    max_msg_id = int(max_id_row[0] or 0) if max_id_row else 0
    _set_state(conn, "max_db_ts_unix", f"{max_db_ts:.3f}")
    _set_state(conn, "last_indexed_msg_id", str(max_msg_id))
    _set_state(conn, "encoder_version", ENCODER_VERSION)
    _set_state(conn, "embedding_dim", str(EMBEDDING_DIM))
    _set_state(conn, "windows_materialized", "1")
    log_progress(
        f"Phase 1 complete: {total_rows} retrieval_windows ready in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )
    return total_rows


def _insert_window_batch(conn: sqlite3.Connection, batch: list[tuple[Any, ...]]) -> None:
    execute_write_with_retry(
        conn,
        lambda: conn.executemany(
            """
            INSERT OR IGNORE INTO retrieval_windows (
                window_key, source, channel_name, anchor_msg_id,
                start_msg_id, end_msg_id, msg_count, msg_ids_json, authors_json,
                ts_start_unix, ts_end_unix, ts_iso, window_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch,
        ),
    )


# ---------------------------------------------------------------------------
# Build Phase 2: Corpus IDF Statistics
# ---------------------------------------------------------------------------


def _build_idf_if_needed(
    conn: sqlite3.Connection,
    *,
    rebuild: bool = False,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> dict[str, float]:
    if not rebuild and _get_state(conn, "idf_built") == "1":
        idf_map = load_idf_map(conn)
        if idf_map:
            log_progress(f"Resuming: loaded persisted IDF table ({len(idf_map)} tokens)", progress_log)
            return idf_map

    t0 = time.perf_counter()
    df_counts: Counter[str] = Counter()
    doc_count = 0
    for (wtext,) in conn.execute("SELECT window_text FROM retrieval_windows"):
        doc_count += 1
        uniq = set(tokenize_text(wtext))
        for tok in uniq:
            if tok not in _STOPWORDS:
                df_counts[tok] += 1

    # Persist tokens appearing in >= 2 documents (compact & fast to load)
    rows_to_store: list[tuple[str, int, float]] = []
    idf_map: dict[str, float] = {}
    denom = float(doc_count + 1)
    for tok, df in df_counts.items():
        if df >= 2:
            val = math.log(denom / (df + 1.0)) + 1.0
            rows_to_store.append((tok, df, val))
            idf_map[tok] = val

    def _write_idf() -> None:
        conn.execute("DELETE FROM retrieval_idf")
        conn.executemany(
            "INSERT INTO retrieval_idf(token, df, idf) VALUES (?, ?, ?)",
            rows_to_store,
        )

    execute_write_with_retry(conn, _write_idf)
    _set_state(conn, "idf_doc_count", str(doc_count))
    _set_state(conn, "idf_built", "1")
    log_progress(
        f"Phase 2 complete: computed IDF over {doc_count} docs "
        f"({len(rows_to_store)} vocab tokens) in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )
    return idf_map


def load_idf_map(conn: sqlite3.Connection) -> dict[str, float]:
    rs = _ret_schema(conn)
    try:
        rows = conn.execute(f"SELECT token, idf FROM {rs}.retrieval_idf").fetchall()
        return {str(r[0]): float(r[1]) for r in rows}
    except sqlite3.OperationalError:
        return {}


# ---------------------------------------------------------------------------
# Build Phase 3: Resumable sqlite-vec Embedding of retrieval_windows
# ---------------------------------------------------------------------------


def _embed_windows_resumable(
    conn: sqlite3.Connection,
    encoder: LocalCpuEncoder,
    has_vec: bool,
    *,
    batch_size: int = 1000,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> int:
    if not has_vec:
        raise RuntimeError(
            "sqlite-vec extension (vec0.so) could not be loaded; cannot build vector index."
        )

    total = int(conn.execute("SELECT count(*) FROM retrieval_windows").fetchone()[0])
    already = int(
        conn.execute("SELECT count(*) FROM retrieval_windows WHERE embedded = 1").fetchone()[0]
    )
    if already == total and total > 0:
        log_progress(f"Resuming: all {total} retrieval_windows already embedded", progress_log)
        _set_state(conn, "windows_embedded", "1")
        return total

    t0 = time.perf_counter()
    log_progress(
        f"Phase 3: embedding retrieval_windows ({already}/{total} already done, batch={batch_size})",
        progress_log,
    )
    done = already
    batch_num = 0

    while True:
        pending = conn.execute(
            """
            SELECT id, window_text
            FROM retrieval_windows
            WHERE embedded = 0
            ORDER BY id ASC
            LIMIT ?
            """,
            (batch_size,),
        ).fetchall()
        if not pending:
            break

        vec_rows: list[tuple[int, bytes]] = []
        ids: list[tuple[int]] = []
        for r in pending:
            rid = int(r["id"])
            vec_rows.append((rid, encoder.encode_bytes(r["window_text"])))
            ids.append((rid,))

        def _commit_batch() -> None:
            # vec0 does not support INSERT OR REPLACE directly in all versions;
            # delete-then-insert by rowid guarantees safe idempotent resume.
            conn.executemany("DELETE FROM vec_retrieval_windows WHERE rowid = ?", ids)
            conn.executemany(
                "INSERT INTO vec_retrieval_windows(rowid, embedding) VALUES (?, ?)",
                vec_rows,
            )
            conn.executemany("UPDATE retrieval_windows SET embedded = 1 WHERE id = ?", ids)

        execute_write_with_retry(conn, _commit_batch)
        done += len(pending)
        batch_num += 1
        elapsed = time.perf_counter() - t0
        rate = (done - already) / max(elapsed, 1e-6)
        if batch_num == 1 or batch_num % 5 == 0 or done >= total:
            log_progress(
                f"Embedded windows: {done}/{total} ({100.0 * done / max(total, 1):.1f}%) "
                f"elapsed={elapsed:.1f}s rate={rate:.0f} win/s",
                progress_log,
            )

    _set_state(conn, "windows_embedded", "1")
    log_progress(
        f"Phase 3 complete: {done}/{total} windows embedded in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )
    return done


# ---------------------------------------------------------------------------
# Build Phase 4: Roshrak Voice Bank (trigger, reply, ts, channel) + Vectors
# ---------------------------------------------------------------------------


def _clean_voice_text(raw: str, *, max_len: int, is_reply: bool = False) -> str:
    s = sanitize_text((raw or "").strip())
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    if _URL_ONLY_RE.match(s):
        return ""
    if _COMMAND_ONLY_RE.match(s):
        return ""
    if is_bridge_event_text(s):
        return ""
    if is_miracle_text(s):
        return ""
    if len(s) < 2 or len(s) > max_len:
        return ""
    if is_reply:
        if is_pure_reaction(s):
            return ""
    else:
        # Triggers should carry at least some real text (drop pure emoji/kaomoji/counting numbers)
        if _KAOMOJI_ONLY_RE.match(s):
            return ""
        stripped = _DISCORD_EMOJI_RE.sub(" ", s)
        toks = [t.lower().strip("'_") for t in re.sub(r"[^\w\s']", " ", stripped).split() if t.strip("'_")]
        if not toks or all(t.isdigit() for t in toks):
            return ""
    return s


def _build_voice_bank_resumable(
    conn: sqlite3.Connection,
    encoder: LocalCpuEncoder,
    has_vec: bool,
    *,
    responder_log: Path = DEFAULT_RESPONDER_LOG,
    rebuild: bool = False,
    batch_size: int = 1000,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> dict[str, Any]:
    responder_info = parse_responder_log(responder_log)
    cutoff_unix = responder_info["cutoff_unix"]
    _set_state(conn, "responder_first_line", responder_info["first_line"])
    _set_state(conn, "responder_cutoff_local_iso", responder_info["first_local_iso"])
    _set_state(conn, "responder_cutoff_utc_iso", responder_info["first_utc_iso"])
    _set_state(
        conn,
        "responder_cutoff_unix",
        f"{cutoff_unix:.3f}" if cutoff_unix is not None else "",
    )
    _set_state(
        conn,
        "responder_sent_unique_count",
        str(len(responder_info["sent_exact"])),
    )

    log_progress(
        f"Responder first run parsed from {responder_log}: "
        f"local={responder_info['first_local_iso']} utc={responder_info['first_utc_iso']} "
        f"(unix={cutoff_unix}); sent_log_unique={len(responder_info['sent_exact'])}",
        progress_log,
    )

    if rebuild:
        def _clear_vb() -> None:
            conn.execute("DELETE FROM roshrak_voice_bank")
            if has_vec:
                conn.execute("DELETE FROM vec_roshrak_voice_bank")
            conn.execute("INSERT INTO roshrak_voice_bank_fts(roshrak_voice_bank_fts) VALUES('rebuild')")
            conn.execute(
                "DELETE FROM retrieval_build_state WHERE key IN ('voice_bank_built','voice_bank_embedded')"
            )
        execute_write_with_retry(conn, _clear_vb)

    stats = {
        "discord_pairs": 0,
        "ingame_pre_cutoff_pairs": 0,
        "dropped_sent_log": 0,
        "dropped_after_cutoff": 0,
        "dropped_pure_reaction": 0,
        "dropped_over_90s": 0,
        "dropped_dedup": 0,
    }

    src_s = _src_schema(conn)
    mo_s = _msg_order_schema(conn)
    if rebuild or _get_state(conn, "voice_bank_built") != "1":
        t0 = time.perf_counter()
        # Find all (source, channel_name) where Roshrak spoke in discord_chan / discord_thread
        if mo_s is not None:
            chan_rows = conn.execute(
                f"""
                SELECT DISTINCT source, channel_name
                FROM {mo_s}.msg_order
                WHERE author_norm = 'roshrak'
                  AND source IN ('discord_chan', 'discord_thread')
                  AND is_dm = 0
                ORDER BY source, channel_name
                """
            ).fetchall()
        else:
            chan_rows = conn.execute(
                f"""
                SELECT DISTINCT source, channel_name
                FROM {src_s}.cfuk_messages
                WHERE author_norm = 'roshrak'
                  AND source IN ('discord_chan', 'discord_thread')
                  AND is_dm = 0
                ORDER BY source, channel_name
                """
            ).fetchall()

        seen_pair_keys: set[tuple[str, str]] = {
            (str(r[0]).lower(), str(r[1]).lower())
            for r in conn.execute("SELECT trigger, reply FROM roshrak_voice_bank").fetchall()
        }
        used_trigger_ids: set[int] = {
            int(r[0])
            for r in conn.execute("SELECT trigger_msg_id FROM roshrak_voice_bank").fetchall()
        }
        pending_inserts: list[tuple[Any, ...]] = []

        for ch_row in chan_rows:
            src = str(ch_row["source"])
            ch = str(ch_row["channel_name"])
            is_ingame_bridge = (src == "discord_chan" and ch == "in-game-chat-recent")

            if is_ingame_bridge:
                if cutoff_unix is None:
                    log_progress(
                        "WARNING: responder log missing/unparseable; skipping in-game-chat-recent for voice bank",
                        progress_log,
                    )
                    continue
                # Only Roshrak lines strictly BEFORE responder first ran!
                if mo_s is not None:
                    rosh_rows = conn.execute(
                        f"""
                        SELECT m.id, m.channel_id, m.ts_iso, m.ts_unix, m.content, m.is_dm
                        FROM {mo_s}.msg_order o
                        CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                        WHERE o.author_norm = 'roshrak'
                          AND o.source = 'discord_chan'
                          AND o.channel_name = 'in-game-chat-recent'
                          AND o.is_dm = 0
                          AND o.ts_unix > 0
                          AND o.ts_unix < ?
                        ORDER BY o.ts_unix ASC, o.id ASC
                        """,
                        (cutoff_unix,),
                    ).fetchall()
                    after_cnt = int(
                        conn.execute(
                            f"""
                            SELECT count(*) FROM {mo_s}.msg_order
                            WHERE author_norm = 'roshrak'
                              AND source = 'discord_chan'
                              AND channel_name = 'in-game-chat-recent'
                              AND ts_unix >= ?
                            """,
                            (cutoff_unix,),
                        ).fetchone()[0]
                    )
                else:
                    # Use +source/+channel_name so SQLite drives via idx_cfuk_msg_author (31k rows vs 1.85M).
                    rosh_rows = conn.execute(
                        f"""
                        SELECT id, channel_id, ts_iso, ts_unix, content, is_dm
                        FROM {src_s}.cfuk_messages
                        WHERE author_norm = 'roshrak'
                          AND +source = 'discord_chan'
                          AND +channel_name = 'in-game-chat-recent'
                          AND is_dm = 0
                          AND ts_unix > 0
                          AND ts_unix < ?
                        ORDER BY ts_unix ASC, id ASC
                        """,
                        (cutoff_unix,),
                    ).fetchall()
                    after_cnt = int(
                        conn.execute(
                            f"""
                            SELECT count(*) FROM {src_s}.cfuk_messages
                            WHERE author_norm = 'roshrak'
                              AND +source = 'discord_chan'
                              AND +channel_name = 'in-game-chat-recent'
                              AND ts_unix >= ?
                            """,
                            (cutoff_unix,),
                        ).fetchone()[0]
                    )
                stats["dropped_after_cutoff"] = after_cnt

                for r in rosh_rows:
                    raw_reply = (r["content"] or "").strip()
                    if raw_reply and is_pure_reaction(raw_reply):
                        stats["dropped_pure_reaction"] += 1
                        continue
                    reply = _clean_voice_text(raw_reply, max_len=240, is_reply=True)
                    if not reply:
                        continue
                    if _matches_responder_sent(reply, responder_info):
                        stats["dropped_sent_log"] += 1
                        continue
                    ts_u = float(r["ts_unix"])
                    rid = int(r["id"])
                    rcid = str(r["channel_id"] or "")
                    # Strict 90s lookback in same channel via O(log N) covering index seek on msg_order
                    if mo_s is not None:
                        prev_candidates = conn.execute(
                            f"""
                            SELECT m.id, m.channel_id, m.author, m.author_norm, m.content, m.ts_unix, m.is_dm
                            FROM {mo_s}.msg_order o
                            CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                            WHERE o.source = 'discord_chan'
                              AND o.channel_name = 'in-game-chat-recent'
                              AND o.ts_unix >= ? AND o.ts_unix <= ?
                              AND (o.ts_unix < ? OR o.id < ?)
                            ORDER BY o.ts_unix DESC, o.id DESC
                            LIMIT 6
                            """,
                            (ts_u - VOICE_PAIR_MAX_GAP_SECONDS, ts_u, ts_u, rid),
                        ).fetchall()
                    else:
                        prev_candidates = conn.execute(
                            f"""
                            SELECT id, channel_id, author, author_norm, content, ts_unix, is_dm
                            FROM {src_s}.cfuk_messages
                            WHERE source = 'discord_chan'
                              AND channel_name = 'in-game-chat-recent'
                              AND ts_unix >= ? AND ts_unix <= ?
                              AND (ts_unix < ? OR id < ?)
                            ORDER BY ts_unix DESC, id DESC
                            LIMIT 6
                            """,
                            (ts_u - VOICE_PAIR_MAX_GAP_SECONDS, ts_u, ts_u, rid),
                        ).fetchall()

                    trigger_row = None
                    for pc in prev_candidates:
                        if rcid and pc["channel_id"] and str(pc["channel_id"]) != rcid:
                            continue
                        if is_bridge_event_text(pc["content"]):
                            continue
                        pan = normalize_author(pc["author_norm"] or pc["author"])
                        if pan == "roshrak":
                            # Skip Roshrak's own pure-reaction/preamble burst only if preceding trigger is unused
                            continue
                        if is_miracle_author(pc["author"], pc["author_norm"]) or is_bot_author(
                            pc["author"], pc["author_norm"]
                        ):
                            trigger_row = None
                            break
                        if int(pc["is_dm"] or 0) != 0:
                            trigger_row = None
                            break
                        gap_s = ts_u - float(pc["ts_unix"] or 0.0)
                        if gap_s < 0.0 or gap_s > VOICE_PAIR_MAX_GAP_SECONDS:
                            stats["dropped_over_90s"] += 1
                            trigger_row = None
                            break
                        if int(pc["id"]) in used_trigger_ids:
                            trigger_row = None
                            break
                        trigger_row = pc
                        break

                    if trigger_row is None:
                        continue
                    trigger = _clean_voice_text(trigger_row["content"], max_len=360, is_reply=False)
                    if not trigger:
                        continue
                    gap_s = round(ts_u - float(trigger_row["ts_unix"]), 3)
                    dedup_key = (trigger.lower(), reply.lower())
                    if dedup_key in seen_pair_keys:
                        stats["dropped_dedup"] += 1
                        continue
                    seen_pair_keys.add(dedup_key)
                    used_trigger_ids.add(int(trigger_row["id"]))
                    pending_inserts.append(
                        (
                            trigger,
                            reply,
                            str(r["ts_iso"]),
                            ch,
                            ts_u,
                            src,
                            str(trigger_row["author"]),
                            canonical_author(trigger_row["author_norm"] or trigger_row["author"]),
                            int(trigger_row["id"]),
                            rid,
                            gap_s,
                        )
                    )
                    stats["ingame_pre_cutoff_pairs"] += 1
                    if len(pending_inserts) >= 1000:
                        _insert_voice_batch(conn, pending_inserts)
                        pending_inserts.clear()
            else:
                # Non-in-game Discord channel or thread: scan channel chronologically
                # Strict 90s gap in the same channel/thread (matching channel_id when present)
                if mo_s is not None:
                    msgs = conn.execute(
                        f"""
                        SELECT m.id, m.channel_id, m.ts_iso, m.ts_unix, m.author, m.author_norm, m.content, m.is_dm
                        FROM {mo_s}.msg_order o
                        CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                        WHERE o.source = ? AND o.channel_name = ?
                        ORDER BY o.ts_unix ASC, o.id ASC
                        """,
                        (src, ch),
                    ).fetchall()
                else:
                    msgs = conn.execute(
                        f"""
                        SELECT id, channel_id, ts_iso, ts_unix, author, author_norm, content, is_dm
                        FROM {src_s}.cfuk_messages
                        WHERE source = ? AND channel_name = ?
                        ORDER BY ts_unix ASC, id ASC
                        """,
                        (src, ch),
                    ).fetchall()

                last_by_cid: dict[str, tuple[sqlite3.Row | None, bool]] = {}
                for m in msgs:
                    if int(m["is_dm"] or 0) != 0:
                        continue
                    cid_key = str(m["channel_id"] or "")
                    an = normalize_author(m["author_norm"] or m["author"])
                    if an == "roshrak":
                        raw_reply = (m["content"] or "").strip()
                        if raw_reply and is_pure_reaction(raw_reply):
                            stats["dropped_pure_reaction"] += 1
                            continue
                        reply = _clean_voice_text(raw_reply, max_len=280, is_reply=True)
                        if not reply:
                            continue
                        if _matches_responder_sent(reply, responder_info):
                            stats["dropped_sent_log"] += 1
                            continue
                        last_other, blocked = last_by_cid.get(cid_key, (None, False))
                        if last_other is None or blocked:
                            continue
                        ts_u = float(m["ts_unix"] or 0.0)
                        prev_ts = float(last_other["ts_unix"] or 0.0)
                        if ts_u <= 0.0 or prev_ts <= 0.0:
                            continue
                        gap_s = ts_u - prev_ts
                        if gap_s < 0.0 or gap_s > VOICE_PAIR_MAX_GAP_SECONDS:
                            stats["dropped_over_90s"] += 1
                            continue
                        tid = int(last_other["id"])
                        if tid in used_trigger_ids:
                            continue
                        trigger = _clean_voice_text(last_other["content"], max_len=400, is_reply=False)
                        if not trigger:
                            continue
                        dedup_key = (trigger.lower(), reply.lower())
                        if dedup_key in seen_pair_keys:
                            stats["dropped_dedup"] += 1
                            continue
                        seen_pair_keys.add(dedup_key)
                        used_trigger_ids.add(tid)
                        # Consume trigger so subsequent burst lines don't re-clone it
                        last_by_cid[cid_key] = (None, False)
                        pending_inserts.append(
                            (
                                trigger,
                                reply,
                                str(m["ts_iso"]),
                                ch,
                                ts_u,
                                src,
                                str(last_other["author"]),
                                canonical_author(last_other["author_norm"] or last_other["author"]),
                                tid,
                                int(m["id"]),
                                round(gap_s, 3),
                            )
                        )
                        stats["discord_pairs"] += 1
                        if len(pending_inserts) >= 1000:
                            _insert_voice_batch(conn, pending_inserts)
                            pending_inserts.clear()
                    else:
                        if is_bridge_event_text(m["content"]):
                            continue
                        if is_miracle_author(m["author"], m["author_norm"]) or is_bot_author(
                            m["author"], m["author_norm"]
                        ):
                            last_by_cid[cid_key] = (None, True)
                        else:
                            last_by_cid[cid_key] = (m, False)

        if pending_inserts:
            _insert_voice_batch(conn, pending_inserts)
            pending_inserts.clear()

        # Rebuild voice bank FTS5 index cleanly
        execute_write_with_retry(
            conn,
            lambda: conn.execute(
                "INSERT INTO roshrak_voice_bank_fts(roshrak_voice_bank_fts) VALUES('rebuild')"
            ),
        )
        _set_state(conn, "voice_bank_stats", stats)
        _set_state(conn, "voice_bank_built", "1")
        total_vb = int(conn.execute("SELECT count(*) FROM roshrak_voice_bank").fetchone()[0])
        log_progress(
            f"Phase 4A complete: roshrak_voice_bank built ({total_vb} pairs: "
            f"discord={stats['discord_pairs']}, pre_cutoff_ingame={stats['ingame_pre_cutoff_pairs']}, "
            f"dropped_pure_reaction={stats['dropped_pure_reaction']}, dropped_over_90s={stats['dropped_over_90s']}, "
            f"dropped_sent_log={stats['dropped_sent_log']}, dropped_after_cutoff={stats['dropped_after_cutoff']}) "
            f"in {time.perf_counter() - t0:.2f}s",
            progress_log,
        )

    # Phase 4B: Embed roshrak_voice_bank triggers resumably into vec_roshrak_voice_bank
    if has_vec:
        total_vb = int(conn.execute("SELECT count(*) FROM roshrak_voice_bank").fetchone()[0])
        done_vb = int(
            conn.execute("SELECT count(*) FROM roshrak_voice_bank WHERE embedded = 1").fetchone()[0]
        )
        if done_vb < total_vb:
            t_emb = time.perf_counter()
            log_progress(
                f"Phase 4B: embedding roshrak_voice_bank triggers ({done_vb}/{total_vb} done)",
                progress_log,
            )
            while True:
                pending = conn.execute(
                    """
                    SELECT id, trigger
                    FROM roshrak_voice_bank
                    WHERE embedded = 0
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (batch_size,),
                ).fetchall()
                if not pending:
                    break
                vec_rows = []
                ids = []
                for r in pending:
                    rid = int(r["id"])
                    # Embed trigger only so incoming messages match triggers directly
                    vec_rows.append((rid, encoder.encode_bytes(r["trigger"])))
                    ids.append((rid,))

                def _commit_vb_batch() -> None:
                    conn.executemany("DELETE FROM vec_roshrak_voice_bank WHERE rowid = ?", ids)
                    conn.executemany(
                        "INSERT INTO vec_roshrak_voice_bank(rowid, embedding) VALUES (?, ?)",
                        vec_rows,
                    )
                    conn.executemany(
                        "UPDATE roshrak_voice_bank SET embedded = 1 WHERE id = ?", ids
                    )

                execute_write_with_retry(conn, _commit_vb_batch)
                done_vb += len(pending)
                log_progress(
                    f"Embedded voice_bank: {done_vb}/{total_vb} "
                    f"({100.0 * done_vb / max(total_vb, 1):.1f}%)",
                    progress_log,
                )
            log_progress(
                f"Phase 4B complete: {done_vb}/{total_vb} voice_bank rows embedded "
                f"in {time.perf_counter() - t_emb:.2f}s",
                progress_log,
            )
        _set_state(conn, "voice_bank_embedded", "1")

    return {
        "total_voice_rows": int(conn.execute("SELECT count(*) FROM roshrak_voice_bank").fetchone()[0]),
        "responder_cutoff_local_iso": responder_info["first_local_iso"],
        "responder_cutoff_utc_iso": responder_info["first_utc_iso"],
        "stats": stats,
    }


def _insert_voice_batch(conn: sqlite3.Connection, batch: list[tuple[Any, ...]]) -> None:
    execute_write_with_retry(
        conn,
        lambda: conn.executemany(
            """
            INSERT OR IGNORE INTO roshrak_voice_bank (
                trigger, reply, ts, channel, ts_unix, source,
                trigger_author, trigger_author_norm, trigger_msg_id, reply_msg_id,
                gap_seconds
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch,
        ),
    )


def _embed_voice_resumable(
    conn: sqlite3.Connection,
    encoder: LocalCpuEncoder,
    *,
    batch_size: int = 1000,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
) -> int:
    """Embed any rows in roshrak_voice_bank with embedded = 0 in resumable batches."""
    total_vb = int(conn.execute("SELECT count(*) FROM roshrak_voice_bank").fetchone()[0])
    done_vb = int(
        conn.execute("SELECT count(*) FROM roshrak_voice_bank WHERE embedded = 1").fetchone()[0]
    )
    newly_embedded = 0
    if done_vb < total_vb:
        t_emb = time.perf_counter()
        while True:
            pending = conn.execute(
                "SELECT id, trigger FROM roshrak_voice_bank WHERE embedded = 0 ORDER BY id ASC LIMIT ?",
                (batch_size,),
            ).fetchall()
            if not pending:
                break
            vec_rows = []
            ids = []
            for r in pending:
                rid = int(r["id"])
                vec_rows.append((rid, encoder.encode_bytes(r["trigger"])))
                ids.append((rid,))

            def _commit_vb_batch() -> None:
                conn.executemany("DELETE FROM vec_roshrak_voice_bank WHERE rowid = ?", ids)
                conn.executemany(
                    "INSERT INTO vec_roshrak_voice_bank(rowid, embedding) VALUES (?, ?)",
                    vec_rows,
                )
                conn.executemany(
                    "UPDATE roshrak_voice_bank SET embedded = 1 WHERE id = ?", ids
                )

            execute_write_with_retry(conn, _commit_vb_batch)
            done_vb += len(pending)
            newly_embedded += len(pending)
            log_progress(
                f"Embedded voice_bank: {done_vb}/{total_vb} "
                f"({100.0 * done_vb / max(total_vb, 1):.1f}%)",
                progress_log,
            )
        log_progress(
            f"Voice bank embedding complete: {done_vb}/{total_vb} rows embedded "
            f"in {time.perf_counter() - t_emb:.2f}s",
            progress_log,
        )
    _set_state(conn, "voice_bank_embedded", "1")
    return newly_embedded


def _refresh_incremental(
    conn: sqlite3.Connection,
    *,
    responder_log: Path | str = DEFAULT_RESPONDER_LOG,
    progress_log: Path = DEFAULT_PROGRESS_LOG,
    batch_size: int = 1000,
) -> dict[str, Any]:
    """Incrementally index newly ingested cfuk_messages (id > last_indexed_msg_id).

    Reuses the existing IDF map and appends only new windows from the 7 human
    Discord channels + lore/forum sources and new voice pairs (non-in-game
    channels only, since in-game-chat-recent is permanently frozen at the
    responder first-seen cutoff), then embeds any unembedded rows in resumable
    batches. Falls back to full build if the index was never built yet.
    """
    src_s = _src_schema(conn)
    if (
        _get_state(conn, "windows_materialized") != "1"
        or _get_state(conn, "idf_built") != "1"
        or _get_state(conn, "voice_bank_built") != "1"
    ):
        return {"fallback_full_build": True}

    t0 = time.perf_counter()
    mo_sync = _build_msg_order_resumable(conn, rebuild=False, progress_log=progress_log)
    new_msg_order_rows = int(mo_sync.get("inserted", 0))
    mo_s = _msg_order_schema(conn)
    last_id = int(_get_state(conn, "last_indexed_msg_id", "0") or "0")
    max_id_row = conn.execute(f"SELECT MAX(id) FROM {src_s}.cfuk_messages").fetchone()
    current_max_id = int(max_id_row[0] or 0) if max_id_row else 0
    if current_max_id <= last_id:
        # Still finish any interrupted embedding batches
        idf_map = load_idf_map(conn)
        encoder = LocalCpuEncoder(idf_map=idf_map, dim=EMBEDDING_DIM)
        win_emb = _embed_windows_resumable(conn, encoder, True, batch_size=batch_size, progress_log=progress_log)
        vb_emb = _embed_voice_resumable(conn, encoder, batch_size=batch_size, progress_log=progress_log)
        log_progress(
            f"Incremental refresh: no new messages (last_id={last_id}); "
            f"msg_order+={new_msg_order_rows}, pending embeds win={win_emb} voice={vb_emb}",
            progress_log,
        )
        return {
            "fallback_full_build": False,
            "last_indexed_msg_id_before": last_id,
            "last_indexed_msg_id_after": current_max_id,
            "new_msg_order_rows": new_msg_order_rows,
            "new_windows": 0,
            "new_voice_pairs": 0,
            "windows_newly_embedded": win_emb,
            "voice_newly_embedded": vb_emb,
            "elapsed_seconds": round(time.perf_counter() - t0, 2),
        }

    new_windows = 0
    # 1. New Discord windows for channels that have new messages (id > last_id)
    for ch in EMBED_HUMAN_CHANNELS:
        if mo_s is not None:
            has_new = conn.execute(
                f"SELECT 1 FROM {mo_s}.msg_order "
                f"WHERE source='discord_chan' AND channel_name=? AND id > ? LIMIT 1",
                (ch, last_id),
            ).fetchone()
        else:
            has_new = conn.execute(
                f"SELECT 1 FROM {src_s}.cfuk_messages "
                f"WHERE source='discord_chan' AND channel_name=? AND id > ? LIMIT 1",
                (ch, last_id),
            ).fetchone()
        if not has_new:
            continue
        # Fetch a small lookback (12 rows before last_id) + all rows > last_id so boundary windows stitch cleanly
        if mo_s is not None:
            prev_tail = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source='discord_chan' AND o.channel_name=? AND o.id <= ?
                ORDER BY o.ts_unix DESC, o.id DESC
                LIMIT 12
                """,
                (ch, last_id),
            ).fetchall()
            new_rows = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source='discord_chan' AND o.channel_name=? AND o.id > ?
                ORDER BY o.ts_unix ASC, o.id ASC
                """,
                (ch, last_id),
            ).fetchall()
        else:
            prev_tail = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source='discord_chan' AND channel_name=? AND id <= ?
                ORDER BY ts_unix DESC, id DESC
                LIMIT 12
                """,
                (ch, last_id),
            ).fetchall()
            new_rows = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source='discord_chan' AND channel_name=? AND id > ?
                ORDER BY ts_unix ASC, id ASC
                """,
                (ch, last_id),
            ).fetchall()
        combined_rows = list(reversed(prev_tail)) + list(new_rows)
        clean_msgs: list[dict[str, Any]] = []
        for r in combined_rows:
            if not row_is_allowed(
                r["source"], r["channel_name"], r["author"], r["author_norm"],
                r["content"], r["media_notes"] or "", r["is_dm"],
            ):
                continue
            txt = sanitize_text((r["content"] or "").strip())
            if not txt:
                continue
            clean_msgs.append(
                {
                    "id": int(r["id"]),
                    "ts_iso": str(r["ts_iso"] or ""),
                    "ts_unix": float(r["ts_unix"] or 0.0),
                    "author": str(r["author"]),
                    "author_norm": canonical_author(r["author_norm"] or r["author"]),
                    "content": txt,
                }
            )
        sessions: list[list[dict[str, Any]]] = []
        cur: list[dict[str, Any]] = []
        for m in clean_msgs:
            if cur and m["ts_unix"] > 0 and cur[-1]["ts_unix"] > 0:
                if (m["ts_unix"] - cur[-1]["ts_unix"]) > WINDOW_MAX_GAP_SECONDS:
                    sessions.append(cur)
                    cur = []
            cur.append(m)
        if cur:
            sessions.append(cur)

        batch_rows: list[tuple[Any, ...]] = []
        for sess in sessions:
            n = len(sess)
            i = 0
            while i < n:
                chunk = sess[i : i + WINDOW_SIZE]
                if not chunk:
                    break
                if any(m["id"] > last_id for m in chunk):
                    wkey = f"dc:{ch}:{chunk[0]['id']}-{chunk[-1]['id']}"
                    anchor = chunk[len(chunk) // 2]
                    msg_ids = [m["id"] for m in chunk]
                    authors: list[str] = []
                    for m in chunk:
                        if m["author"] not in authors:
                            authors.append(m["author"])
                    wtext = "\n".join(f"<{m['author']}> {m['content']}" for m in chunk)
                    batch_rows.append(
                        (
                            wkey, "discord_chan", ch, anchor["id"],
                            msg_ids[0], msg_ids[-1], len(msg_ids),
                            json.dumps(msg_ids), json.dumps(authors, ensure_ascii=False),
                            chunk[0]["ts_unix"], chunk[-1]["ts_unix"], anchor["ts_iso"], wtext,
                        )
                    )
                if i + WINDOW_SIZE >= n:
                    break
                i += WINDOW_STRIDE
        if batch_rows:
            _insert_window_batch(conn, batch_rows)
            new_windows += len(batch_rows)

    # 2. New extra-source rows (cfuk_lore_doc / web_forum)
    for src in EMBED_EXTRA_SOURCES:
        if mo_s is not None:
            extra_rows = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.id > ? AND o.source = ?
                  AND lower(o.channel_name) NOT LIKE '%old_player_secrets%'
                ORDER BY o.id ASC
                """,
                (last_id, src),
            ).fetchall()
        else:
            extra_rows = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = ? AND id > ?
                  AND lower(channel_name) NOT LIKE '%old_player_secrets%'
                ORDER BY id ASC
                """,
                (src, last_id),
            ).fetchall()
        batch_rows = []
        for r in extra_rows:
            if not row_is_allowed(
                r["source"], r["channel_name"], r["author"], r["author_norm"],
                r["content"], r["media_notes"] or "", r["is_dm"],
                allow_bridge_events=True,
            ):
                continue
            txt = sanitize_text((r["content"] or "").strip())
            if not txt:
                continue
            mid = int(r["id"])
            ch = str(r["channel_name"])
            ts_u = float(r["ts_unix"] or 0.0)
            ts_i = str(r["ts_iso"] or "")
            author = str(r["author"])
            if src == "cfuk_lore_doc" and len(txt) > LORE_CHUNK_CHARS:
                cidx = 0
                pos = 0
                while pos < len(txt):
                    piece = txt[pos : pos + LORE_CHUNK_CHARS].strip()
                    if len(piece) >= 40 and not is_miracle_text(piece):
                        wkey = f"lore:{mid}:{cidx}"
                        batch_rows.append(
                            (wkey, src, ch, mid, mid, mid, 1, json.dumps([mid]), json.dumps([author]), ts_u, ts_u, ts_i, f"[{ch}] {piece}")
                        )
                        cidx += 1
                    if pos + LORE_CHUNK_CHARS >= len(txt):
                        break
                    pos += LORE_CHUNK_STRIDE
            else:
                piece = txt[:WEB_FORUM_MAX_CHARS]
                wkey = f"{src}:{mid}:0"
                batch_rows.append(
                    (wkey, src, ch, mid, mid, mid, 1, json.dumps([mid]), json.dumps([author]), ts_u, ts_u, ts_i, f"[{ch}] <{author}> {piece}")
                )
        if batch_rows:
            _insert_window_batch(conn, batch_rows)
            new_windows += len(batch_rows)

    # 3. New Roshrak voice pairs in non-in-game Discord channels/threads (id > last_id)
    responder_info = parse_responder_log(Path(responder_log))
    new_voice_pairs = 0
    if mo_s is not None:
        new_rosh_chans = conn.execute(
            f"""
            SELECT DISTINCT source, channel_name
            FROM {mo_s}.msg_order
            WHERE author_norm = 'roshrak'
              AND source IN ('discord_chan', 'discord_thread')
              AND channel_name != 'in-game-chat-recent'
              AND is_dm = 0
              AND id > ?
            ORDER BY source, channel_name
            """,
            (last_id,),
        ).fetchall()
    else:
        new_rosh_chans = conn.execute(
            f"""
            SELECT DISTINCT source, channel_name
            FROM {src_s}.cfuk_messages
            WHERE author_norm = 'roshrak'
              AND source IN ('discord_chan', 'discord_thread')
              AND channel_name != 'in-game-chat-recent'
              AND is_dm = 0
              AND id > ?
            ORDER BY source, channel_name
            """,
            (last_id,),
        ).fetchall()
    if new_rosh_chans:
        seen_pair_keys: set[tuple[str, str]] = {
            (str(r[0]).lower(), str(r[1]).lower())
            for r in conn.execute("SELECT trigger, reply FROM roshrak_voice_bank").fetchall()
        }
        used_trigger_ids: set[int] = {
            int(r[0])
            for r in conn.execute("SELECT trigger_msg_id FROM roshrak_voice_bank").fetchall()
        }
        pending_v: list[tuple[Any, ...]] = []
        for ch_row in new_rosh_chans:
            src = str(ch_row["source"])
            ch = str(ch_row["channel_name"])
            if mo_s is not None:
                prev_t = conn.execute(
                    f"""
                    SELECT m.id, m.channel_id, m.ts_iso, m.ts_unix, m.author, m.author_norm, m.content, m.is_dm
                    FROM {mo_s}.msg_order o
                    CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                    WHERE o.source=? AND o.channel_name=? AND o.id <= ?
                    ORDER BY o.ts_unix DESC, o.id DESC
                    LIMIT 10
                    """,
                    (src, ch, last_id),
                ).fetchall()
                new_m = conn.execute(
                    f"""
                    SELECT m.id, m.channel_id, m.ts_iso, m.ts_unix, m.author, m.author_norm, m.content, m.is_dm
                    FROM {mo_s}.msg_order o
                    CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                    WHERE o.source=? AND o.channel_name=? AND o.id > ?
                    ORDER BY o.ts_unix ASC, o.id ASC
                    """,
                    (src, ch, last_id),
                ).fetchall()
            else:
                prev_t = conn.execute(
                    f"""
                    SELECT id, channel_id, ts_iso, ts_unix, author, author_norm, content, is_dm
                    FROM {src_s}.cfuk_messages
                    WHERE source=? AND channel_name=? AND id <= ?
                    ORDER BY ts_unix DESC, id DESC
                    LIMIT 10
                    """,
                    (src, ch, last_id),
                ).fetchall()
                new_m = conn.execute(
                    f"""
                    SELECT id, channel_id, ts_iso, ts_unix, author, author_norm, content, is_dm
                    FROM {src_s}.cfuk_messages
                    WHERE source=? AND channel_name=? AND id > ?
                    ORDER BY ts_unix ASC, id ASC
                    """,
                    (src, ch, last_id),
                ).fetchall()
            msgs = list(reversed(prev_t)) + list(new_m)
            for idx, m in enumerate(msgs):
                if int(m["id"]) <= last_id:
                    continue
                if canonical_author(m["author_norm"] or m["author"]) != "roshrak":
                    continue
                if int(m["is_dm"] or 0) != 0:
                    continue
                raw_reply = (m["content"] or "").strip()
                if not raw_reply or is_pure_reaction(raw_reply):
                    continue
                reply = _clean_voice_text(raw_reply, max_len=240, is_reply=True)
                if not reply or _matches_responder_sent(reply, responder_info):
                    continue
                ts_u = float(m["ts_unix"] or 0.0)
                if ts_u <= 0:
                    continue
                mcid = str(m["channel_id"] or "")
                chosen_prev = None
                for j in range(idx - 1, max(-1, idx - 8), -1):
                    p = msgs[j]
                    pts = float(p["ts_unix"] or 0.0)
                    if pts <= 0 or (ts_u - pts) > VOICE_PAIR_MAX_GAP_SECONDS:
                        break
                    if (ts_u - pts) < 0:
                        continue
                    pcid = str(p["channel_id"] or "")
                    if mcid and pcid and mcid != pcid:
                        continue
                    if int(p["is_dm"] or 0) != 0:
                        continue
                    p_auth = canonical_author(p["author_norm"] or p["author"])
                    if not p_auth or p_auth == "roshrak" or p_auth in _MIRACLE_AUTHOR_NORMS:
                        continue
                    if is_bot_author(p["author"], p["author_norm"]) or is_bridge_event_text(p["content"]):
                        continue
                    t_clean = _clean_voice_text(p["content"], max_len=240, is_reply=False)
                    if not t_clean:
                        continue
                    chosen_prev = (p, t_clean, p_auth, ts_u - pts)
                    break
                if chosen_prev is None:
                    continue
                p_row, trig_clean, p_auth, gap_s = chosen_prev
                tid = int(p_row["id"])
                pkey = (trig_clean.lower(), reply.lower())
                if tid in used_trigger_ids or pkey in seen_pair_keys:
                    continue
                used_trigger_ids.add(tid)
                seen_pair_keys.add(pkey)
                pending_v.append(
                    (
                        trig_clean,
                        reply,
                        str(m["ts_iso"] or ""),
                        ch,
                        ts_u,
                        src,
                        str(p_row["author"]),
                        p_auth,
                        tid,
                        int(m["id"]),
                        float(gap_s),
                    )
                )
        if pending_v:
            _insert_voice_batch(conn, pending_v)
            execute_write_with_retry(
                conn,
                lambda: conn.execute(
                    "INSERT INTO roshrak_voice_bank_fts(roshrak_voice_bank_fts) VALUES('rebuild')"
                ),
            )
            new_voice_pairs = len(pending_v)

    # 4. Embed newly inserted rows & advance watermarks
    idf_map = load_idf_map(conn)
    encoder = LocalCpuEncoder(idf_map=idf_map, dim=EMBEDDING_DIM)
    win_emb = _embed_windows_resumable(conn, encoder, True, batch_size=batch_size, progress_log=progress_log)
    vb_emb = _embed_voice_resumable(conn, encoder, batch_size=batch_size, progress_log=progress_log)

    max_ts_row = conn.execute(f"SELECT MAX(ts_unix) FROM {src_s}.cfuk_messages WHERE ts_unix > 0").fetchone()
    if max_ts_row and max_ts_row[0]:
        _set_state(conn, "max_db_ts_unix", f"{float(max_ts_row[0]):.3f}")
    _set_state(conn, "last_indexed_msg_id", str(current_max_id))
    _set_state(conn, "last_refresh_utc", dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))

    log_progress(
        f"DONE refresh_incremental: msg_id {last_id}->{current_max_id}, "
        f"msg_order+={new_msg_order_rows}, new_windows={new_windows} (emb={win_emb}), new_voice={new_voice_pairs} (emb={vb_emb}) "
        f"in {time.perf_counter() - t0:.2f}s",
        progress_log,
    )
    return {
        "fallback_full_build": False,
        "last_indexed_msg_id_before": last_id,
        "last_indexed_msg_id_after": current_max_id,
        "new_msg_order_rows": new_msg_order_rows,
        "new_windows": new_windows,
        "new_voice_pairs": new_voice_pairs,
        "windows_newly_embedded": win_emb,
        "voice_newly_embedded": vb_emb,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
    }


def refresh_incremental(
    db_path: Path | str = DEFAULT_DB_PATH,
    responder_log: Path | str = DEFAULT_RESPONDER_LOG,
    progress_log: Path | str = DEFAULT_PROGRESS_LOG,
    *,
    batch_size: int = 1000,
    retrieval_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Incremental/nightly refresh entry point; falls back to build_all if uninitialized."""
    p_log = Path(progress_log)
    conn, has_vec = open_db(
        db_path,
        read_only=False,
        with_vec=True,
        retrieval_db_path=retrieval_db_path,
    )
    try:
        if not has_vec:
            raise RuntimeError("sqlite-vec (vec0.so) failed to load; aborting refresh.")
        ensure_retrieval_schema(conn, has_vec)
        res = _refresh_incremental(
            conn,
            responder_log=responder_log,
            progress_log=p_log,
            batch_size=batch_size,
        )
    finally:
        conn.close()
    if res.get("fallback_full_build"):
        return build_all(
            db_path=db_path,
            responder_log=responder_log,
            progress_log=progress_log,
            rebuild=False,
            batch_size=batch_size,
            retrieval_db_path=retrieval_db_path,
        )
    return res


def build_all(
    db_path: Path | str = DEFAULT_DB_PATH,
    responder_log: Path | str = DEFAULT_RESPONDER_LOG,
    progress_log: Path | str = DEFAULT_PROGRESS_LOG,
    *,
    rebuild: bool = False,
    batch_size: int = 1000,
    retrieval_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run full resumable offline index + voice bank build.

    When `retrieval_db_path` (or `CFUK_RETRIEVAL_DB`) is set to a separate file,
    writes derived tables strictly to that file and reads `cfuk_messages` from
    `db_path` read-only (`ATTACH ... AS src`).
    """
    p_log = Path(progress_log)
    t_start = time.perf_counter()
    p_ret = resolve_retrieval_db_path(db_path, retrieval_db_path)
    log_progress(
        f"START build_all db={db_path} retrieval_db={p_ret or '(co-located)'} "
        f"rebuild={rebuild} pid={os.getpid()}",
        p_log,
    )
    conn, has_vec = open_db(
        db_path,
        read_only=False,
        with_vec=True,
        retrieval_db_path=retrieval_db_path,
    )
    try:
        if not has_vec:
            raise RuntimeError(
                "sqlite-vec (vec0.so) failed to load; aborting build."
            )
        vec_ver = conn.execute("SELECT vec_version()").fetchone()[0]
        log_progress(f"Loaded sqlite-vec {vec_ver}, dim={EMBEDDING_DIM}", p_log)

        ensure_retrieval_schema(conn, has_vec=True)
        ensure_turn_expansion_index(conn, progress_log=p_log)
        mo_summary = _build_msg_order_resumable(conn, rebuild=rebuild, progress_log=p_log)
        total_windows = _build_windows_if_needed(conn, rebuild=rebuild, progress_log=p_log)
        idf_map = _build_idf_if_needed(conn, rebuild=rebuild, progress_log=p_log)
        encoder = LocalCpuEncoder(dim=EMBEDDING_DIM, idf_map=idf_map)
        embedded_windows = _embed_windows_resumable(
            conn, encoder, has_vec=True, batch_size=batch_size, progress_log=p_log
        )
        vb_summary = _build_voice_bank_resumable(
            conn,
            encoder,
            has_vec=True,
            responder_log=Path(responder_log),
            rebuild=rebuild,
            batch_size=batch_size,
            progress_log=p_log,
        )
        elapsed = time.perf_counter() - t_start
        _set_state(conn, "build_completed_utc", dt.datetime.now(dt.timezone.utc).isoformat())
        _set_state(conn, "build_elapsed_s", f"{elapsed:.2f}")
        log_progress(
            f"DONE build_all msg_order={mo_summary['total']} windows={embedded_windows}/{total_windows} "
            f"voice_bank={vb_summary['total_voice_rows']} elapsed={elapsed:.2f}s",
            p_log,
        )
        return {
            "status": "done",
            "vec_version": vec_ver,
            "msg_order": mo_summary["total"],
            "windows": embedded_windows,
            "voice_bank": vb_summary["total_voice_rows"],
            "responder_cutoff_local_iso": vb_summary["responder_cutoff_local_iso"],
            "responder_cutoff_utc_iso": vb_summary["responder_cutoff_utc_iso"],
            "elapsed_s": round(elapsed, 2),
        }
    except Exception as exc:
        log_progress(f"ERROR build_all: {type(exc).__name__}: {exc}", p_log)
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Query-Time Retrieval Components (Deterministic, < 1s, Zero LLM Calls)
# ---------------------------------------------------------------------------

_CACHED_ENCODER: dict[str, tuple[LocalCpuEncoder, float]] = {}


def _get_cached_encoder(conn: sqlite3.Connection, db_key: str) -> tuple[LocalCpuEncoder, float]:
    cached = _CACHED_ENCODER.get(db_key)
    if cached is not None:
        return cached
    idf_map = load_idf_map(conn)
    max_ts_str = _get_state(conn, "max_db_ts_unix", "")
    if max_ts_str:
        ref_ts = float(max_ts_str)
    else:
        row = conn.execute("SELECT MAX(ts_unix) FROM cfuk_messages WHERE ts_unix > 0").fetchone()
        ref_ts = float(row[0] or 0.0) if row else 0.0
    enc = LocalCpuEncoder(dim=EMBEDDING_DIM, idf_map=idf_map)
    _CACHED_ENCODER[db_key] = (enc, ref_ts)
    return enc, ref_ts


def _extract_fts_terms(
    query: str,
    max_terms: int = 10,
    *,
    idf_map: dict[str, float] | None = None,
    drop_dates: bool = False,
) -> list[str]:
    """Extract clean, safe FTS5 terms with stopword/filler and IDF pruning.

    Removes FTS operators, stopwords, conversational fillers (remember/wait/etc.),
    and forbidden alt/Miracle terms. When more than `max_terms` survive, ranks by
    corpus IDF (unseen/rare terms highest; 4-digit years preserved when not
    `drop_dates`) instead of raw word length so short high-signal tokens like
    `hek`, `kai`, `lwc`, `bulk`, `404`, and `2021` are never dropped.
    """
    raw = _FTS_TOKEN_RE.findall((query or "").lower())
    fts_ops = {"and", "or", "not", "near"}
    all_stop = _STOPWORDS | _QUERY_FILLER_STOPWORDS
    seen: set[str] = set()
    content: list[str] = []
    fallback: list[str] = []
    for tok in raw:
        if len(tok) < 2 or tok in fts_ops:
            continue
        if is_miracle_text(tok) or tok in _MIRACLE_AUTHOR_NORMS:
            continue
        if drop_dates and _QUERY_YEAR_OR_MONTH_TOKEN_RE.match(tok):
            continue
        if tok in seen:
            continue
        seen.add(tok)
        fallback.append(tok)
        if tok not in all_stop:
            content.append(tok)
    chosen = content if content else fallback
    if not chosen:
        return []
    if idf_map is not None:
        def _idf_rank_key(t: str) -> tuple[float, int, str]:
            idf = idf_map.get(t, 9.5)
            if t.isdigit() and len(t) == 4 and t.startswith("20"):
                idf = max(idf, 5.5)
            return (-idf, -len(t), t)

        chosen = sorted(chosen, key=_idf_rank_key)[:max_terms]
    elif len(chosen) > max_terms:
        chosen = sorted(chosen, key=lambda t: (-len(t), t))[:max_terms]
    return chosen


def _fts_quote(term: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_]", "", term)
    return f'"{safe}"' if safe else ""


_HUMAN_PRIORITY_SQL_IN = ", ".join(f"'{s}'" for s in HUMAN_PRIORITY_SOURCES)


def _search_bm25(
    conn: sqlite3.Connection,
    query: str,
    *,
    limit: int = 40,
    idf_map: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """First-class message-level BM25 over `cfuk_messages_fts`.

    Prioritizes human archive sources (`discord_chan` excluding `in-game-chat-recent`,
    `discord_thread`, `wiki`, `web_forum`, `cfuk_lore_doc`, and other web/media lore),
    excluding bots, alt/Miracle, DMs, and `old_player_secrets.md`. Runs stopword/IDF
    query-term pruning, AND-then-OR fallback ranked by BM25, and includes
    `in-game-chat-recent` at lower priority when human sources are sparse.
    """
    # Keep `drop_dates=True` for FTS terms on `cfuk_messages_fts` too? No: years like
    # "2021" can legitimately appear inside historical summaries/changelogs, so keep
    # date-free lexical terms for the top-N FTS match and add a gentle post-hoc date
    # alignment bonus when a query names a calendar year/month and a message's ts_iso
    # falls in that window!
    terms = _extract_fts_terms(query, max_terms=10, idf_map=idf_map, drop_dates=True)
    if not terms:
        terms = _extract_fts_terms(query, max_terms=10, idf_map=idf_map, drop_dates=False)
    if not terms:
        return []

    q_yrs, q_yms = _parse_query_dates(query)

    quoted = [_fts_quote(t) for t in terms if _fts_quote(t)]
    if not quoted:
        return []

    def _date_adjust(ts_iso: str) -> float:
        """Small BM25-scale tie-break bonus/penalty when query specifies year/month."""
        if not q_yrs and not q_yms:
            return 0.0
        s = (ts_iso or "").strip()
        if len(s) < 4 or not s[:4].isdigit():
            return 0.0
        myr = int(s[:4])
        if q_yms and len(s) >= 7 and s[5:7].isdigit():
            mmo = int(s[5:7])
            m_ym = myr * 12 + mmo
            dist = min(abs(m_ym - (y * 12 + m)) for y, m in q_yms)
            if dist <= 1:
                return -3.0
            if dist <= 3:
                return -1.5
            if dist > 18:
                return 2.0
            return 0.0
        dist_y = min(abs(myr - y) for y in q_yrs)
        if dist_y == 0:
            return -2.0
        if dist_y > 1:
            return 1.5
        return 0.0

    def _run_human_fts(match_expr: str, fetch_n: int) -> list[sqlite3.Row]:
        return conn.execute(
            f"""
            SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix,
                   m.author, m.author_norm, m.content, m.is_dm, m.media_notes,
                   bm25(cfuk_messages_fts) AS bm25_score
            FROM cfuk_messages_fts
            JOIN cfuk_messages m ON m.id = cfuk_messages_fts.rowid
            WHERE cfuk_messages_fts MATCH ?
              AND (
                (m.source = 'discord_chan' AND m.channel_name != 'in-game-chat-recent')
                OR m.source IN ({_HUMAN_PRIORITY_SQL_IN})
              )
              AND lower(m.channel_name) NOT LIKE '%old_player_secrets%'
            ORDER BY bm25_score ASC, m.id DESC
            LIMIT ?
            """,
            (match_expr, fetch_n),
        ).fetchall()

    def _run_ingame_fts(match_expr: str, fetch_n: int) -> list[sqlite3.Row]:
        return conn.execute(
            """
            SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix,
                   m.author, m.author_norm, m.content, m.is_dm, m.media_notes,
                   bm25(cfuk_messages_fts) AS bm25_score
            FROM cfuk_messages_fts
            JOIN cfuk_messages m ON m.id = cfuk_messages_fts.rowid
            WHERE cfuk_messages_fts MATCH ?
              AND m.source = 'discord_chan'
              AND m.channel_name = 'in-game-chat-recent'
            ORDER BY bm25_score ASC, m.id DESC
            LIMIT ?
            """,
            (match_expr, fetch_n),
        ).fetchall()

    # Track (effective_bm25_score, row) keyed by message id (lower = stronger match)
    scored_by_id: dict[int, tuple[float, sqlite3.Row]] = {}
    interrupted = False

    # 1. Exact phrase when 2-4 pruned terms (highest precision)
    if 2 <= len(quoted) <= 4:
        phrase = '"' + " ".join(t.strip('"') for t in quoted) + '"'
        try:
            for r in _run_human_fts(phrase, limit):
                rid = int(r["id"])
                eff = float(r["bm25_score"]) - 4.0 + _date_adjust(str(r["ts_iso"] or ""))
                if rid not in scored_by_id or eff < scored_by_id[rid][0]:
                    scored_by_id[rid] = (eff, r)
        except sqlite3.OperationalError as exc:
            if "interrupt" in str(exc).lower():
                interrupted = True

    # 2. AND over top-3 highest-IDF terms on human archive sources
    if not interrupted and len(quoted) >= 2:
        and_n = min(3, len(quoted))
        and_expr = " AND ".join(quoted[:and_n])
        try:
            for r in _run_human_fts(and_expr, limit):
                rid = int(r["id"])
                eff = float(r["bm25_score"]) - 2.0 + _date_adjust(str(r["ts_iso"] or ""))
                if rid not in scored_by_id or eff < scored_by_id[rid][0]:
                    scored_by_id[rid] = (eff, r)
        except sqlite3.OperationalError as exc:
            if "interrupt" in str(exc).lower():
                interrupted = True

    # 3. OR fallback across up to 10 IDF-pruned terms on human sources, ranked by BM25
    if not interrupted and len(scored_by_id) < limit:
        or_expr = " OR ".join(quoted[:10])
        try:
            for r in _run_human_fts(or_expr, limit * 2):
                rid = int(r["id"])
                eff = float(r["bm25_score"]) + _date_adjust(str(r["ts_iso"] or ""))
                if rid not in scored_by_id or eff < scored_by_id[rid][0]:
                    scored_by_id[rid] = (eff, r)
        except sqlite3.OperationalError as exc:
            if "interrupt" in str(exc).lower():
                interrupted = True

    # 4. In-game chat lower-priority fallback (keeps 1.85M in-game rows searchable when
    #    human archive hits are sparse, without drowning out Discord/forum/wiki evidence)
    if not interrupted and len(scored_by_id) < 12:
        ig_rows: list[sqlite3.Row] = []
        if len(quoted) >= 2:
            try:
                ig_rows = _run_ingame_fts(" AND ".join(quoted[: min(3, len(quoted))]), 20)
            except sqlite3.OperationalError as exc:
                ig_rows = []
                if "interrupt" in str(exc).lower():
                    interrupted = True
        if not interrupted and len(ig_rows) < 6:
            try:
                ig_rows = _run_ingame_fts(" OR ".join(quoted[:6]), 20)
            except sqlite3.OperationalError as exc:
                ig_rows = []
                if "interrupt" in str(exc).lower():
                    interrupted = True
        for r in ig_rows:
            rid = int(r["id"])
            if rid not in scored_by_id:
                # Dampen in-game BM25 magnitude so human archive hits rank ahead
                scored_by_id[rid] = (
                    float(r["bm25_score"]) * 0.55 + _date_adjust(str(r["ts_iso"] or "")),
                    r,
                )

    ordered = sorted(scored_by_id.values(), key=lambda x: (x[0], -int(x[1]["id"])))

    results: list[dict[str, Any]] = []
    for _, r in ordered:
        allow_bridge = str(r["source"]) in ("cfuk_lore_doc", "web_forum", "wiki")
        if not row_is_allowed(
            r["source"],
            r["channel_name"],
            r["author"],
            r["author_norm"],
            r["content"],
            r["media_notes"] or "",
            r["is_dm"],
            allow_bridge_events=allow_bridge,
        ):
            continue
        results.append(
            {
                "msg_id": int(r["id"]),
                "source": str(r["source"]),
                "channel": str(r["channel_name"]),
                "ts_iso": str(r["ts_iso"] or ""),
                "ts_unix": float(r["ts_unix"] or 0.0),
                "author": str(r["author"]),
                "content": sanitize_text((r["content"] or "").strip()),
                "bm25_score": float(r["bm25_score"]),
            }
        )
        if len(results) >= limit:
            break
    return results


def _search_vec_windows(
    conn: sqlite3.Connection,
    has_vec: bool,
    query_vec_bytes: bytes,
    *,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """Run sqlite-vec cosine KNN over embedded human-channel windows + lore/forum."""
    if not has_vec:
        return []
    rs = _ret_schema(conn)
    if not _schema_has_table(conn, "vec_retrieval_windows", rs):
        return []

    rows = conn.execute(
        f"""
        SELECT v.rowid AS win_id, v.distance,
               w.window_key, w.source, w.channel_name, w.anchor_msg_id,
               w.msg_ids_json, w.authors_json, w.ts_start_unix, w.ts_end_unix,
               w.ts_iso, w.window_text
        FROM {rs}.vec_retrieval_windows v
        JOIN {rs}.retrieval_windows w ON w.id = v.rowid
        WHERE v.embedding MATCH ? AND k = ?
        ORDER BY v.distance
        """,
        (query_vec_bytes, limit),
    ).fetchall()
    rows = sorted(rows, key=lambda r: (float(r["distance"]), int(r["win_id"])))

    results: list[dict[str, Any]] = []
    for r in rows:
        wtext = sanitize_text(str(r["window_text"] or ""))
        if is_old_player_secrets_alt_chunk(str(r["source"] or ""), str(r["channel_name"] or ""), wtext):
            continue
        if is_miracle_text(wtext) or is_miracle_text(str(r["authors_json"] or "")):
            continue
        try:
            msg_ids = [int(x) for x in json.loads(r["msg_ids_json"])]
        except Exception:
            msg_ids = [int(r["anchor_msg_id"])]
        try:
            authors = [str(x) for x in json.loads(r["authors_json"])]
        except Exception:
            authors = []
        if any(is_miracle_author(a, a) for a in authors):
            continue
        results.append(
            {
                "win_id": int(r["win_id"]),
                "window_key": str(r["window_key"]),
                "source": str(r["source"]),
                "channel": str(r["channel_name"]),
                "anchor_msg_id": int(r["anchor_msg_id"]),
                "msg_ids": msg_ids,
                "authors": authors,
                "ts_iso": str(r["ts_iso"] or ""),
                "ts_unix": float(r["ts_end_unix"] or r["ts_start_unix"] or 0.0),
                "window_text": wtext,
                "vec_distance": float(r["distance"]),
                "vec_similarity": round(max(-1.0, min(1.0, 1.0 - float(r["distance"]))), 4),
            }
        )
    return results


def _recency_multiplier(ts_unix: float, ref_ts: float) -> float:
    if ts_unix <= 0.0 or ref_ts <= 0.0:
        return UNDATED_RECENCY_MULT
    age_days = max(0.0, (ref_ts - ts_unix) / 86400.0)
    return 1.0 + RECENCY_ALPHA * math.exp(-age_days / RECENCY_HALF_LIFE_DAYS)


def _expand_context_turns(
    conn: sqlite3.Connection,
    *,
    source: str,
    channel: str,
    anchor_msg_id: int,
    anchor_ts_unix: float,
    radius: int = 5,
) -> list[dict[str, Any]]:
    """Expand +/-5 non-bot, non-DM, non-Miracle_Involker turns around a hit."""
    src_s = _src_schema(conn)
    mo_s = _msg_order_schema(conn)
    anchor_row = conn.execute(
        f"""
        SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
               content, is_dm, media_notes
        FROM {src_s}.cfuk_messages
        WHERE id = ?
        """,
        (anchor_msg_id,),
    ).fetchone()
    if anchor_row is None:
        return []

    src = str(anchor_row["source"])
    ch = str(anchor_row["channel_name"])
    ts_u = float(anchor_row["ts_unix"] or anchor_ts_unix or 0.0)
    allow_bridge = src in ("cfuk_lore_doc", "web_forum", "wiki")

    if ts_u > 0.0:
        if mo_s is not None:
            before_raw = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source = ? AND o.channel_name = ?
                  AND o.ts_unix <= ?
                  AND (o.ts_unix < ? OR o.id < ?)
                ORDER BY o.ts_unix DESC, o.id DESC
                LIMIT ?
                """,
                (src, ch, ts_u, ts_u, anchor_msg_id, radius * 4),
            ).fetchall()
            after_raw = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source = ? AND o.channel_name = ?
                  AND o.ts_unix >= ?
                  AND (o.ts_unix > ? OR o.id > ?)
                ORDER BY o.ts_unix ASC, o.id ASC
                LIMIT ?
                """,
                (src, ch, ts_u, ts_u, anchor_msg_id, radius * 4),
            ).fetchall()
        else:
            before_raw = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = ? AND channel_name = ?
                  AND ts_unix <= ?
                  AND (ts_unix < ? OR id < ?)
                ORDER BY ts_unix DESC, id DESC
                LIMIT ?
                """,
                (src, ch, ts_u, ts_u, anchor_msg_id, radius * 4),
            ).fetchall()
            after_raw = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = ? AND channel_name = ?
                  AND ts_unix >= ?
                  AND (ts_unix > ? OR id > ?)
                ORDER BY ts_unix ASC, id ASC
                LIMIT ?
                """,
                (src, ch, ts_u, ts_u, anchor_msg_id, radius * 4),
            ).fetchall()
    else:
        # Undated docs (e.g., cfuk_lore_doc): expand by adjacent row ids in same doc
        doc_radius = 2 if src == "cfuk_lore_doc" else radius
        if mo_s is not None:
            before_raw = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source = ? AND o.channel_name = ? AND o.id < ?
                ORDER BY o.id DESC
                LIMIT ?
                """,
                (src, ch, anchor_msg_id, doc_radius * 2),
            ).fetchall()
            after_raw = conn.execute(
                f"""
                SELECT m.id, m.source, m.channel_name, m.ts_iso, m.ts_unix, m.author, m.author_norm,
                       m.content, m.is_dm, m.media_notes
                FROM {mo_s}.msg_order o
                CROSS JOIN {src_s}.cfuk_messages m ON m.id = o.id
                WHERE o.source = ? AND o.channel_name = ? AND o.id > ?
                ORDER BY o.id ASC
                LIMIT ?
                """,
                (src, ch, anchor_msg_id, doc_radius * 2),
            ).fetchall()
        else:
            before_raw = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = ? AND channel_name = ? AND id < ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (src, ch, anchor_msg_id, doc_radius * 2),
            ).fetchall()
            after_raw = conn.execute(
                f"""
                SELECT id, source, channel_name, ts_iso, ts_unix, author, author_norm,
                       content, is_dm, media_notes
                FROM {src_s}.cfuk_messages
                WHERE source = ? AND channel_name = ? AND id > ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (src, ch, anchor_msg_id, doc_radius * 2),
            ).fetchall()
        radius = doc_radius

    def _keep(rows: Iterable[sqlite3.Row], limit_n: int) -> list[dict[str, Any]]:
        kept: list[dict[str, Any]] = []
        for r in rows:
            txt = (r["content"] or "").strip()
            if not txt:
                continue
            if not row_is_allowed(
                r["source"],
                r["channel_name"],
                r["author"],
                r["author_norm"],
                txt,
                r["media_notes"] or "",
                r["is_dm"],
                allow_bridge_events=allow_bridge,
            ):
                continue
            kept.append(
                {
                    "msg_id": int(r["id"]),
                    "ts": str(r["ts_iso"] or ""),
                    "author": str(r["author"]),
                    "content": sanitize_text(txt)[:400],
                    "is_anchor": False,
                }
            )
            if len(kept) >= limit_n:
                break
        return kept

    before = list(reversed(_keep(before_raw, radius)))
    after = _keep(after_raw, radius)
    anchor_item = {
        "msg_id": int(anchor_row["id"]),
        "ts": str(anchor_row["ts_iso"] or ""),
        "author": str(anchor_row["author"]),
        "content": sanitize_text((anchor_row["content"] or "").strip())[:500],
        "is_anchor": True,
    }
    return before + [anchor_item] + after


# ---------------------------------------------------------------------------
# === EVENT_CARDS HOOK (Item 2 Integration) ===
# ---------------------------------------------------------------------------
# Do not wait for Item 2: if `event_cards` exists in cfuk_memory_shadow.db,
# introspect its columns dynamically and retrieve matching cards (excluding any
# Miracle_Involker / bot leakage). If `event_cards` has not been created yet,
# return an empty list plus a clear hook status so callers know the slot is ready.


# Cache of encoded event-card vectors keyed by db_key, auto-invalidated on table mutations
# Entry: (rid, sanitized_card, aliases_list, card_vec, card_toks, part_canon, full_blob_lower)
_CACHED_EVENT_CARD_VECS: dict[
    str,
    tuple[
        tuple[str, int, int, str, bool],
        list[tuple[int, dict[str, Any], list[str], list[float], set[str], set[str], str]],
        set[str],
    ],
] = {}


def _parse_query_dates(query: str) -> tuple[list[int], list[tuple[int, int]]]:
    """Extract explicit calendar years and (year, month) pairs from a query.

    Ignores count-like 4-digit numbers such as '2000 replies' or '2000 blocks'.
    """
    cleaned = _QUERY_COUNT_UNIT_RE.sub("", query or "")
    yms: list[tuple[int, int]] = [
        (int(y), _MONTH_TO_NUM[m.lower()]) for m, y in _QUERY_MONTH_YEAR_RE.findall(cleaned)
    ]
    yrs: list[int] = [int(y) for y in _QUERY_YEAR_RE.findall(cleaned)]
    return yrs, yms


def _card_date_window(date_start: Any, date_end: Any) -> tuple[int, int, int, int] | None:
    """Return (start_ym, end_ym, start_year, end_year) or None if undated."""
    ds = str(date_start or "").strip()
    de = str(date_end or "").strip()
    s_yr = int(ds[:4]) if len(ds) >= 4 and ds[:4].isdigit() else None
    e_yr = int(de[:4]) if len(de) >= 4 and de[:4].isdigit() else s_yr
    if s_yr is None or e_yr is None:
        return None
    s_mo = int(ds[5:7]) if len(ds) >= 7 and ds[5:7].isdigit() else 1
    e_mo = int(de[5:7]) if len(de) >= 7 and de[5:7].isdigit() else 12
    s_mo = max(1, min(12, s_mo))
    e_mo = max(1, min(12, e_mo))
    if e_yr < s_yr or (e_yr == s_yr and e_mo < s_mo):
        e_yr, e_mo = s_yr, s_mo
    return (s_yr * 12 + s_mo, e_yr * 12 + e_mo, s_yr, e_yr)


def _evaluate_card_date_guard(
    q_yrs: list[int],
    q_yms: list[tuple[int, int]],
    date_start: Any,
    date_end: Any,
) -> tuple[bool, float, float]:
    """Year/date guard comparing query dates against a card's [date_start, date_end] window.

    Returns (suppressed, penalty_mult, match_boost):
      - If query names month+year:
          > 12 months outside card window -> suppress
          4..12 months outside -> penalize (0.45x)
          <= 1 month -> gentle boost (+0.07)
      - If query names year only:
          > 1 year outside card window -> suppress
          == 1 year outside -> penalize (0.50x)
          inside window -> gentle boost (+0.05)
    """
    if not q_yrs and not q_yms:
        return False, 1.0, 0.0
    cd = _card_date_window(date_start, date_end)
    if cd is None:
        return False, 1.0, 0.0
    s_ym, e_ym, s_yr, e_yr = cd
    if q_yms:
        min_mo_dist = min(
            0
            if s_ym <= (y * 12 + m) <= e_ym
            else min(abs((y * 12 + m) - s_ym), abs((y * 12 + m) - e_ym))
            for y, m in q_yms
        )
        if min_mo_dist > 12:
            return True, 0.0, 0.0
        if min_mo_dist > 3:
            return False, 0.45, 0.0
        if min_mo_dist <= 1:
            return False, 1.0, 0.07
        return False, 1.0, 0.0
    min_yr_dist = min(
        0 if s_yr <= y <= e_yr else min(abs(y - s_yr), abs(y - e_yr))
        for y in q_yrs
    )
    if min_yr_dist > 1:
        return True, 0.0, 0.0
    if min_yr_dist == 1:
        return False, 0.50, 0.0
    return False, 1.0, 0.05


def _evaluate_card_entity_guard(
    q_content_toks: set[str],
    q_proper: set[str],
    card_toks: set[str],
    full_blob_low: str,
    known_players: set[str],
) -> tuple[float, bool]:
    """Entity/variant conflict guard for event cards.

    Returns (penalty_mult, block_alias_bypass):
      - Opposing variant tokens in `_VARIANT_CONFLICT_GROUPS` (e.g. 'boat' vs
        'vehicle'/'carpark', 'poker' vs 'blackjack', 'demolition'/'skyscraper'
        vs 'mansion', 'valve'/'steamenforcement' vs 'mojang'/'mcenforcement')
        -> 0.35x penalty and disable alias-only bypass.
      - >= 2 unmatched mid-sentence proper nouns -> 0.40x penalty and disable
        alias-only bypass.
      - Single unmatched hyphenated proper compound (e.g. 'No-Fly') -> 0.55x
        penalty and disable alias-only bypass.
      - Single unmatched known CFUK player name -> 0.70x penalty.
    """
    penalty = 1.0
    block_alias = False
    for grp in _VARIANT_CONFLICT_GROUPS:
        q_in = q_content_toks & grp
        c_in = card_toks & grp
        if q_in and c_in and not (q_in & c_in):
            penalty *= 0.35
            block_alias = True

    if q_proper:
        unmatched_proper = [
            p
            for p in q_proper
            if p not in full_blob_low
            and _SAFE_ALIASES.get(p, p) not in card_toks
            and not any(ct.startswith(p[:5]) for ct in card_toks if len(p) >= 5)
        ]
        if len(unmatched_proper) >= 2:
            penalty *= 0.40
            block_alias = True
        elif len(unmatched_proper) == 1:
            up = unmatched_proper[0]
            if "-" in up:
                penalty *= 0.55
                block_alias = True
            elif up in known_players:
                penalty *= 0.70
    return penalty, block_alias


def _parse_event_card_aliases(d: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key in ("aliases_json", "aliases", "trigger_phrases", "triggers"):
        val = d.get(key)
        if not val:
            continue
        if isinstance(val, list):
            out.extend(str(x).strip() for x in val if str(x).strip())
        elif isinstance(val, str):
            raw = val.strip()
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        out.extend(str(x).strip() for x in parsed if str(x).strip())
                        continue
                except Exception:
                    pass
            out.extend(p.strip() for p in re.split(r"[,;|\n]+", raw) if p.strip())
    return out


def _check_event_card_alias_match(
    query_low: str,
    name_val: str,
    aliases_list: list[str],
) -> tuple[bool, str]:
    """Return (matched, phrase) only for distinctive alias/trigger phrases (never generic words)."""
    if not query_low:
        return False, ""
    candidates: list[str] = []
    if name_val:
        candidates.append(name_val.strip().lower())
    for a in aliases_list:
        a_low = a.strip().lower()
        candidates.append(a_low)
        # Extract quoted sub-phrases inside compound titles/aliases (e.g. 'The Fool', 'Where is Santa?')
        for qm in re.findall(r"['\"]([^'\"]{5,50})['\"]", a_low):
            candidates.append(qm.strip())
    if name_val:
        for qm in re.findall(r"['\"]([^'\"]{5,50})['\"]", name_val.lower()):
            candidates.append(qm.strip())

    for cand in candidates:
        if not cand or len(cand) < 5:
            continue
        if cand in _GENERIC_EVENT_ALIASES:
            continue
        if cand.startswith("/"):
            if cand in _GENERIC_EVENT_ALIASES:
                continue
            if re.search(r"(?:^|\s)" + re.escape(cand) + r"(?:$|\s|[.,!?])", query_low):
                return True, cand
        else:
            all_words = tokenize_text(cand)
            words = [w for w in all_words if w not in _STOPWORDS]
            if not words:
                continue
            # Single-content-word aliases need either a distinctive >=6-char word or a multi-word quoted title
            if len(words) == 1 and (
                words[0] in _GENERIC_EVENT_ALIASES
                or (len(words[0]) < 6 and len(all_words) < 2)
                or len(words[0]) < 4
            ):
                continue
            if re.search(r"(?<![a-z0-9])" + re.escape(cand) + r"(?![a-z0-9])", query_low):
                return True, cand
    return False, ""


def _is_thin_event_card(d: dict[str, Any]) -> bool:
    """Return True if an event card is explicitly quality='thin' or structurally thin.

    Supports both an explicit `quality` column (when present in Item 2 / future
    schemas) and structural detection for auto-clustered session / thread cards
    whose outcome is a boilerplate count/date line.
    """
    qval = str(d.get("quality") or "").strip().lower()
    if qval:
        return qval == "thin"
    outcome = str(d.get("outcome") or "").strip()
    if outcome.startswith("Recorded across ") or outcome.startswith("Discussed in "):
        return True
    if str(d.get("name") or "").lstrip().startswith("["):
        return True
    return False


def _dot_vec(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _load_event_cards_cached(
    conn: sqlite3.Connection,
    encoder: LocalCpuEncoder,
    db_key: str,
    cols: list[str],
    schema: str = "main",
) -> tuple[
    list[tuple[int, dict[str, Any], list[str], list[float], set[str], set[str], str]],
    set[str],
]:
    has_updated = "updated_at" in cols
    has_quality = "quality" in cols
    sig_sql = (
        f"SELECT count(*), coalesce(max(rowid), 0), coalesce(max(updated_at), '') FROM {schema}.event_cards"
        if has_updated
        else f"SELECT count(*), coalesce(max(rowid), 0), '' FROM {schema}.event_cards"
    )
    sig_row = conn.execute(sig_sql).fetchone()
    sig = (schema, int(sig_row[0]), int(sig_row[1]), str(sig_row[2]), has_quality)
    cache_key = f"{db_key}|{schema}"
    cached = _CACHED_EVENT_CARD_VECS.get(cache_key)
    if cached is not None and cached[0] == sig:
        return cached[1], cached[2]

    all_cards = conn.execute(f"SELECT rowid AS _rid, * FROM {schema}.event_cards LIMIT 2000").fetchall()
    items: list[tuple[int, dict[str, Any], list[str], list[float], set[str], set[str], str]] = []
    known_players: set[str] = {
        v for v in _SAFE_ALIASES.values() if v not in _GENERIC_PLAYER_COLLISIONS
    }
    for row in all_cards:
        rid = int(row["_rid"])
        raw_d = {k: row[k] for k in row.keys() if k != "_rid"}
        raw_blob = " ".join(str(v) for v in raw_d.values() if v is not None)
        if is_miracle_text(raw_blob):
            continue
        d = _sanitize_card(raw_d)
        aliases_list = _parse_event_card_aliases(d)
        vquotes = d.get("validated_quotes") or []
        vquotes_txt = " ".join(
            str(q.get("quote") or q.get("text") or "")
            for q in vquotes
            if isinstance(q, dict)
        )
        raw_part = d.get("participants_json") or d.get("participants") or "[]"
        part_list: list[str] = []
        if isinstance(raw_part, list):
            part_list = [str(x) for x in raw_part if x]
        elif isinstance(raw_part, str) and raw_part.strip():
            try:
                parsed_p = json.loads(raw_part)
                if isinstance(parsed_p, list):
                    part_list = [str(x) for x in parsed_p if x]
            except Exception:
                part_list = [p.strip() for p in re.split(r"[,;\n]+", raw_part) if p.strip()]
        part_canon: set[str] = set()
        for p in part_list:
            cp = canonical_author(p)
            if cp and len(cp) >= 3 and cp not in _GENERIC_PLAYER_COLLISIONS:
                part_canon.add(cp)
                known_players.add(cp)
        for q in vquotes:
            if isinstance(q, dict):
                qa = canonical_author(str(q.get("author") or ""))
                if qa and len(qa) >= 3 and qa not in _GENERIC_PLAYER_COLLISIONS:
                    part_canon.add(qa)
                    known_players.add(qa)

        name_str = str(d.get("name") or d.get("title") or "")
        card_text = " ".join(
            [
                name_str,
                name_str,
                " ".join(aliases_list),
                str(d.get("summary") or ""),
                str(d.get("outcome") or ""),
                str(d.get("related_warps_json") or ""),
                vquotes_txt[:600],
            ]
        )
        cvec = encoder.encode_vector(card_text)
        full_blob = " ".join(
            [
                name_str,
                " ".join(aliases_list),
                str(d.get("summary") or ""),
                str(d.get("outcome") or ""),
                str(d.get("related_warps_json") or ""),
                " ".join(part_list),
                vquotes_txt,
            ]
        )
        card_toks = {
            _SAFE_ALIASES.get(t, t)
            for t in tokenize_text(full_blob)
            if t not in _STOPWORDS
        }
        items.append((rid, d, aliases_list, cvec, card_toks, part_canon, full_blob.lower()))

    known_players -= _GENERIC_PLAYER_COLLISIONS
    _CACHED_EVENT_CARD_VECS[cache_key] = (sig, items, known_players)
    return items, known_players


_EVENT_CARD_LEADING_ADDRESSEE_RE = re.compile(
    r"^(?:(?:hey|yo|oi|hi|hello)\s+)?(?:@?(?:roshrak|roshak|rosh|morgan)[,:;!?]?\s+)+",
    re.IGNORECASE,
)


def _strip_leading_addressee(query: str) -> str:
    """Strip a leading direct-address prefix like 'roshrak, ' when scoring event cards."""
    s = (query or "").strip()
    stripped = _EVENT_CARD_LEADING_ADDRESSEE_RE.sub("", s).strip()
    return stripped if len(stripped) >= 3 else s


def _query_event_cards_hook(
    conn: sqlite3.Connection,
    query: str,
    *,
    encoder: LocalCpuEncoder | None = None,
    query_vec: list[float] | None = None,
    db_key: str = "",
    limit: int = 5,
    score_cutoff: float = EVENT_CARD_SCORE_CUTOFF,
    thin_cutoff: float = EVENT_CARD_THIN_CUTOFF,
) -> tuple[list[dict[str, Any]], str]:
    """Read Item 2's `event_cards` table if present, gated by BM25 + vec + year/entity guards.

    Matches via FTS5 BM25 over `events_fts` across `name`, `aliases_json`,
    `participants_json`, `summary`, `outcome`, `related_warps_json`, and
    validated quote text (excluding `date_display`/`category` so bare year words
    do not inflate BM25 on wrong events), fused with cosine similarity over the
    same fields. Applies:
      - Safe alias matching (drops channel `#tags`, pure dates, and single-word
        player names like 'Raelon' from alias-only bypass).
      - Year/date guard: suppresses cards > 1 year (or > 12 months when month+year
        given) outside `[date_start, date_end]`, penalizes 1-year / 4..12-month drift.
      - Entity/variant guard: penalizes opposing event variants and unmatched
        proper-noun / player entities, disabling alias-only bypass on conflict.
      - Banter guard: requires at least one non-generic topic-token overlap (or
        unconflicted distinctive alias match) and dampens weak 1-token matches.
    """
    ec_schema = _event_cards_schema(conn)
    if ec_schema is None:
        return [], "hook_ready_table_missing"

    cols = [str(r["name"]) for r in conn.execute(f"PRAGMA {ec_schema}.table_info(event_cards)").fetchall()]
    if not cols:
        return [], "hook_ready_table_empty_schema"

    card_query = _strip_leading_addressee(query)
    query_low = card_query.strip().lower()
    enc = encoder or LocalCpuEncoder(dim=EMBEDDING_DIM)
    idf_map = enc.idf_map if enc.idf_map else None

    # Extract date-free topical terms (up to 12, IDF-ranked) so dates never inflate FTS BM25
    fts_terms = _extract_fts_terms(card_query, max_terms=12, idf_map=idf_map, drop_dates=True)
    if not fts_terms:
        return [], "ok"

    # Encode date-free topical query text so year numbers don't bleed into cosine similarity
    q_vec = enc.encode_vector(" ".join(fts_terms))

    fts_name = None
    for cand in ("event_cards_fts", "events_fts", "cfuk_events_fts"):
        if _schema_has_table(conn, cand, ec_schema):
            fts_name = cand
            break

    bm25_mags: dict[int, float] = {}
    if fts_name:
        quoted = [_fts_quote(t) for t in fts_terms if _fts_quote(t)]
        if quoted:
            fts_cols = [
                str(r["name"])
                for r in conn.execute(f"PRAGMA {ec_schema}.table_info({fts_name})").fetchall()
            ]
            # Restrict FTS5 match to topical columns when standard `events_fts` schema is present.
            # Note: SQLite FTS5 requires schema qualification in FROM only, while bm25() and
            # `WHERE <fts> MATCH ?` take the unqualified virtual-table name.
            expected_9 = [
                "name", "aliases_json", "category", "date_display",
                "participants_json", "summary", "outcome", "related_warps_json", "quotes_json",
            ]
            if fts_cols == expected_9:
                col_prefix = (
                    "{name aliases_json participants_json summary outcome "
                    "related_warps_json quotes_json} : "
                )
                expr = " OR ".join(col_prefix + q for q in quoted)
                sql = (
                    f"SELECT rowid, "
                    f"bm25({fts_name}, 4.0, 3.5, 0.0, 0.0, 1.0, 3.5, 2.5, 2.5, 2.5) AS s "
                    f"FROM {ec_schema}.{fts_name} WHERE {fts_name} MATCH ? ORDER BY s ASC LIMIT ?"
                )
            else:
                expr = " OR ".join(quoted)
                sql = (
                    f"SELECT rowid, rank AS s FROM {ec_schema}.{fts_name} "
                    f"WHERE {fts_name} MATCH ? ORDER BY rank ASC LIMIT ?"
                )
            try:
                fts_rows = conn.execute(sql, (expr, 120)).fetchall()
                for fr in fts_rows:
                    bm25_mags[int(fr["rowid"])] = max(0.0, -float(fr["s"]))
            except sqlite3.OperationalError as exc:
                if "interrupt" in str(exc).lower():
                    raise

    try:
        card_entries, known_players = _load_event_cards_cached(
            conn, enc, db_key or f"conn:{id(conn)}", cols, schema=ec_schema
        )
    except sqlite3.OperationalError as exc:
        if "interrupt" in str(exc).lower():
            raise
        return [], "hook_read_error"

    q_yrs, q_yms = _parse_query_dates(card_query)
    all_stop = _STOPWORDS | _QUERY_FILLER_STOPWORDS
    q_content_toks = {_SAFE_ALIASES.get(t, t) for t in fts_terms}
    q_topic_toks = {
        t
        for t in q_content_toks
        if t not in known_players
        and not t.isdigit()
        and t not in _GENERIC_EVENT_ALIASES
    }
    q_proper = {
        m.lower()
        for m in _PROPER_NOUN_MID_RE.findall(card_query)
        if m.lower() not in all_stop
        and not _QUERY_YEAR_OR_MONTH_TOKEN_RE.match(m)
        and m.lower() not in _PROPER_NOUN_IGNORE
    }
    for m in _HYPHEN_PROPER_RE.findall(card_query):
        q_proper.add(m.lower())

    passed: list[tuple[float, int, dict[str, Any]]] = []
    for rid, d, aliases_list, cvec, card_toks, _part_canon, full_blob_low in card_entries:
        is_thin = _is_thin_event_card(d)
        vec_sim = max(0.0, min(1.0, _dot_vec(q_vec, cvec)))
        name_val = str(d.get("name") or d.get("title") or "")

        # Filter unsafe single-word player / date / channel-tag aliases before alias bypass
        safe_aliases: list[str] = []
        for a in aliases_list:
            al = a.strip()
            if not al or al.startswith("#"):
                continue
            a_toks = [t for t in tokenize_text(al) if t not in _STOPWORDS]
            if len(a_toks) == 1 and (
                _SAFE_ALIASES.get(a_toks[0], a_toks[0]) in known_players
                or _QUERY_YEAR_OR_MONTH_TOKEN_RE.match(a_toks[0])
            ):
                continue
            safe_aliases.append(al)

        alias_match, matched_phrase = _check_event_card_alias_match(
            query_low, name_val, safe_aliases
        )

        if fts_name:
            bmag = bm25_mags.get(rid, 0.0)
            bm25_norm = (bmag / (bmag + EVENT_CARD_BM25_K)) if bmag > 0.0 else 0.0
        else:
            bmag = 0.0
            if q_topic_toks:
                overlap = len(q_topic_toks & card_toks)
                bm25_norm = min(1.0, overlap / max(1, min(len(q_topic_toks), 3)))
            else:
                bm25_norm = 0.0

        if bmag <= 0.0 and bm25_norm <= 0.0 and not alias_match:
            continue

        # Topic overlap (4-char prefix stem fallback for morphology)
        stem_matched: set[str] = set()
        for qt in q_topic_toks:
            if qt in card_toks:
                stem_matched.add(qt)
            elif len(qt) >= 4 and any(
                len(ct) >= 4 and (ct.startswith(qt[:4]) or qt.startswith(ct[:4]))
                for ct in card_toks
            ):
                stem_matched.add(qt)

        # Year / date guard
        date_suppressed, date_penalty, date_boost = _evaluate_card_date_guard(
            q_yrs, q_yms, d.get("date_start"), d.get("date_end")
        )
        if date_suppressed:
            continue

        # Entity / variant conflict guard
        entity_penalty, block_alias = _evaluate_card_entity_guard(
            q_content_toks, q_proper, card_toks, full_blob_low, known_players
        )
        if block_alias:
            alias_match = False

        # Banter guard: require real topical overlap (or unconflicted distinctive alias match)
        if not alias_match and len(stem_matched) == 0:
            continue

        combined = (
            EVENT_CARD_BM25_WEIGHT * bm25_norm
            + EVENT_CARD_VEC_WEIGHT * vec_sim
            + date_boost
        ) * date_penalty * entity_penalty

        # Dampen weak single-topic-token lexical matches so casual banter stays 0/15
        if fts_name and not alias_match and len(stem_matched) == 1 and bmag < 15.0:
            combined *= 0.72

        if is_thin:
            if combined < thin_cutoff:
                continue
            reason = "thin_alias+score" if alias_match else "thin_score"
        else:
            if not alias_match and combined < score_cutoff:
                continue
            if alias_match and (date_penalty < 0.9 or entity_penalty < 0.9) and combined < score_cutoff:
                continue
            if alias_match and combined >= score_cutoff:
                reason = "alias+score"
            elif alias_match:
                reason = "alias"
            else:
                reason = "score"

        # Small deterministic ranking bonus for exact alias match so exact hits sort first
        rank_score = combined + (0.12 if alias_match else 0.0)
        card_out = dict(d)
        card_out["score"] = round(combined, 4)
        card_out["bm25_norm"] = round(bm25_norm, 4)
        card_out["vec_sim"] = round(vec_sim, 4)
        card_out["alias_match"] = alias_match
        card_out["is_thin"] = is_thin
        if matched_phrase and alias_match:
            card_out["matched_alias"] = matched_phrase
        card_out["match_reason"] = reason
        passed.append((rank_score, rid, card_out))

    passed.sort(key=lambda item: (-item[0], item[1]))
    return [card for _, _, card in passed[:limit]], "ok"


def _parse_window_bound(raw: Any, *, is_end: bool) -> str:
    """Normalize YYYY-MM-DD or YYYY-MM card date bounds to YYYY-MM-DD."""
    s = str(raw or "").strip()
    if _ISO_DATE_PREFIX_RE.match(s):
        return s[:10]
    if _ISO_YEAR_MONTH_RE.match(s):
        return f"{s}-31" if is_end else f"{s}-01"
    return ""


def _is_false_validation_flag(val: Any) -> bool:
    if val is False or val == 0:
        return True
    if isinstance(val, str) and val.strip().lower() in ("false", "0", "no", "invalid"):
        return True
    return False


def validate_event_card_quotes(card: dict[str, Any]) -> list[dict[str, Any]]:
    """Defensively parse quotes_json and return only Item-2 validated, in-window quotes.

    Rules:
      - Malformed or non-list quotes_json -> [].
      - Respects explicit Item-2 validation flags (`validated`, `quote_valid`, `valid`)
        whether boolean False, 0, or 'false'.
      - Drops quotes from `old_player_secrets`, bots, or Miracle_Involker / unsafe text.
      - If the card has `date_start` or `date_end` (YYYY-MM-DD or YYYY-MM), drops any
        quote missing an ISO YYYY-MM-DD timestamp or whose timestamp falls outside the window.
      - If the card has non-empty `source_msg_ids` and a quote has `msg_id`, requires
        `int(msg_id)` to appear in `source_msg_ids`.
    """
    raw_quotes = card.get("quotes_json")
    if raw_quotes is None:
        raw_quotes = card.get("quotes")
    if not raw_quotes:
        return []
    if isinstance(raw_quotes, str):
        try:
            parsed = json.loads(raw_quotes)
        except Exception:
            return []
    elif isinstance(raw_quotes, list):
        parsed = raw_quotes
    else:
        return []
    if not isinstance(parsed, list):
        return []

    date_start = _parse_window_bound(card.get("date_start"), is_end=False)
    date_end = _parse_window_bound(card.get("date_end"), is_end=True)
    has_start = bool(date_start)
    has_end = bool(date_end)

    valid_source_ids: set[int] = set()
    raw_sids = card.get("source_msg_ids")
    if raw_sids:
        try:
            sid_list = json.loads(raw_sids) if isinstance(raw_sids, str) else raw_sids
            if isinstance(sid_list, list):
                for x in sid_list:
                    try:
                        valid_source_ids.add(int(x))
                    except (TypeError, ValueError):
                        pass
        except Exception:
            if isinstance(raw_sids, str):
                for tok in re.findall(r"\d+", raw_sids):
                    valid_source_ids.add(int(tok))

    validated: list[dict[str, Any]] = []
    for q in parsed:
        if not isinstance(q, dict):
            continue
        if any(
            (k in q and _is_false_validation_flag(q.get(k)))
            for k in ("validated", "quote_valid", "valid")
        ):
            continue
        q_text = sanitize_text(str(q.get("quote") or q.get("text") or "").strip())
        if not q_text or is_miracle_text(q_text):
            continue
        q_src = str(q.get("source") or "")
        q_chan = str(q.get("channel") or q.get("channel_name") or "")
        q_auth = str(q.get("author") or "")
        if is_old_player_secrets_chunk(q_src, q_chan):
            continue
        if is_miracle_author(q_auth, "") or is_miracle_text(q_auth) or is_miracle_text(q_chan):
            continue
        if q_src not in ("cfuk_lore_doc", "web_forum", "wiki", "web_news", "web_page") and is_bot_author(q_auth, ""):
            continue
        q_ts = str(q.get("ts_iso") or q.get("ts") or "").strip()
        if has_start or has_end:
            if not _ISO_DATE_PREFIX_RE.match(q_ts):
                continue
            q_day = q_ts[:10]
            if has_start and q_day < date_start:
                continue
            if has_end and q_day > date_end:
                continue
        if valid_source_ids and q.get("msg_id") is not None:
            try:
                if int(q["msg_id"]) not in valid_source_ids:
                    continue
            except (TypeError, ValueError):
                continue

        clean_q = dict(q)
        clean_q["quote"] = q_text
        if q_auth:
            clean_q["author"] = sanitize_text(q_auth)
        if q_chan:
            clean_q["channel"] = sanitize_text(q_chan)
        validated.append(clean_q)
    return validated


def _sanitize_card(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, str):
            out[k] = sanitize_text(v)
        else:
            out[k] = v
    vquotes = validate_event_card_quotes(out)
    out["validated_quotes"] = vquotes
    if "quotes_json" in out:
        out["quotes_json"] = json.dumps(vquotes, ensure_ascii=False)
    if "quotes" in out:
        out["quotes"] = vquotes
    return out


# ---------------------------------------------------------------------------
# Voice Bank Retrieval (3-5 Diverse Real Roshrak Examples)
# ---------------------------------------------------------------------------


def _char_ngrams(text: str, n: int = 4) -> set[str]:
    clean = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) < n:
        return {clean} if clean else set()
    return {clean[i : i + n] for i in range(len(clean) - n + 1)}


def _token_concepts(tokens: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for t in tokens:
        c = _TOKEN_TO_CONCEPTS.get(_SAFE_ALIASES.get(t, t))
        if c:
            out.update(c)
    return out


def _retrieve_voice_examples(
    conn: sqlite3.Connection,
    has_vec: bool,
    query: str,
    query_vec_bytes: bytes,
    sender: str = "",
    *,
    k_examples: int = 5,
    relevance_cutoff: float = VOICE_RELEVANCE_CUTOFF,
    encoder: LocalCpuEncoder | None = None,
    query_vec: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Return 0..5 diverse, relevance-gated Roshrak (trigger -> reply) examples.

    Only examples whose deterministic `relevance_score >= relevance_cutoff`
    (combining trigger BM25, trigger cosine similarity, token/subword overlap,
    and concept alignment with hash-collision gating) are returned. Returning 0
    examples when nothing matches the incoming message is intentional.
    """
    k_examples = max(0, min(5, int(k_examples)))
    if k_examples == 0 or not (query or "").strip():
        return []
    rs = _ret_schema(conn)
    if not _schema_has_table(conn, "roshrak_voice_bank", rs):
        return []

    sender_canon = canonical_author(sender)
    vec_sim_by_id: dict[int, float] = {}
    bm25_by_id: dict[int, float] = {}
    rows_by_id: dict[int, sqlite3.Row] = {}

    # 1. Vector KNN on vec_roshrak_voice_bank (trigger embeddings)
    if has_vec and _schema_has_table(conn, "vec_roshrak_voice_bank", rs):
        vec_rows = conn.execute(
            f"""
            SELECT v.rowid AS vid, v.distance,
                   vb.id, vb.trigger, vb.reply, vb.ts, vb.channel,
                   vb.ts_unix, vb.trigger_author, vb.trigger_author_norm
            FROM {rs}.vec_roshrak_voice_bank v
            JOIN {rs}.roshrak_voice_bank vb ON vb.id = v.rowid
            WHERE v.embedding MATCH ? AND k = 40
            ORDER BY v.distance
            """,
            (query_vec_bytes,),
        ).fetchall()
        vec_rows = sorted(vec_rows, key=lambda r: (float(r["distance"]), int(r["id"])))
        for r in vec_rows:
            vid = int(r["id"])
            rows_by_id[vid] = r
            vec_sim_by_id[vid] = max(0.0, min(1.0, 1.0 - float(r["distance"])))

    # 2. FTS5 BM25 on roshrak_voice_bank_fts restricted to the trigger column
    idf_map = encoder.idf_map if (encoder is not None and encoder.idf_map) else None
    terms = _extract_fts_terms(query, max_terms=6, idf_map=idf_map)
    if terms and _schema_has_table(conn, "roshrak_voice_bank_fts", rs):
        quoted = [_fts_quote(t) for t in terms if _fts_quote(t)]
        if quoted:
            expr = "trigger : (" + " OR ".join(quoted[:5]) + ")"
            try:
                fts_rows = conn.execute(
                    f"""
                    SELECT vb.id, vb.trigger, vb.reply, vb.ts, vb.channel,
                           vb.ts_unix, vb.trigger_author, vb.trigger_author_norm,
                           bm25(roshrak_voice_bank_fts) AS s
                    FROM {rs}.roshrak_voice_bank_fts
                    JOIN {rs}.roshrak_voice_bank vb ON vb.id = roshrak_voice_bank_fts.rowid
                    WHERE roshrak_voice_bank_fts MATCH ?
                    ORDER BY s ASC, vb.id DESC
                    LIMIT 40
                    """,
                    (expr,),
                ).fetchall()
                for r in fts_rows:
                    vid = int(r["id"])
                    rows_by_id[vid] = r
                    bm25_by_id[vid] = max(0.0, -float(r["s"]))
            except sqlite3.OperationalError as exc:
                if "interrupt" in str(exc).lower():
                    raise
                pass

    if not rows_by_id:
        return []

    q_all = [_SAFE_ALIASES.get(t, t) for t in tokenize_text(query)]
    q_content = [t for t in q_all if t not in _STOPWORDS]
    q_use = set(q_content if q_content else q_all)
    q_grams = _char_ngrams(query, n=4)
    q_concepts = _token_concepts(q_all)

    rescored: list[tuple[float, float, int, sqlite3.Row]] = []
    for vid, r in rows_by_id.items():
        trig = str(r["trigger"] or "")
        rep = str(r["reply"] or "")
        if is_miracle_text(trig) or is_miracle_text(rep):
            continue
        if is_miracle_author(r["trigger_author"], r["trigger_author_norm"]):
            continue
        if is_bot_author(r["trigger_author"], r["trigger_author_norm"]):
            continue
        if is_pure_reaction(rep):
            continue

        bmag = bm25_by_id.get(vid, 0.0)
        bm25_norm = (bmag / (bmag + 10.0)) if bmag > 0.0 else 0.0

        vsim = vec_sim_by_id.get(vid)
        if vsim is None:
            if encoder is not None and query_vec is not None:
                vsim = max(0.0, min(1.0, _dot_vec(query_vec, encoder.encode_vector(trig))))
            else:
                vsim = 0.0

        t_all = [_SAFE_ALIASES.get(t, t) for t in tokenize_text(trig)]
        t_content = [t for t in t_all if t not in _STOPWORDS]
        t_use = set(t_content if t_content else t_all)

        tok_hits = 0
        for qt in q_use:
            if qt in t_use:
                tok_hits += 1
            elif len(qt) >= 4 and any(
                (len(tt) >= 4 and (tt.startswith(qt[:4]) or qt.startswith(tt[:4])))
                for tt in t_use
            ):
                tok_hits += 1
        tok_overlap = tok_hits / max(1, min(len(q_use), 4)) if q_use else 0.0

        t_grams = _char_ngrams(trig, n=4)
        union_n = len(q_grams | t_grams)
        char_jacc = (len(q_grams & t_grams) / union_n) if union_n > 0 else 0.0

        t_concepts = _token_concepts(t_all)
        concept_match = 1.0 if (q_concepts and (q_concepts & t_concepts)) else 0.0

        # Dampen ultra-short 1-token triggers to prevent feature-hashing collisions
        if len(t_all) <= 1:
            vsim *= 0.45

        # Require real lexical, subword, or concept evidence (blocks pure hash collisions)
        if bm25_norm == 0.0 and tok_overlap == 0.0 and char_jacc < 0.12 and concept_match == 0.0:
            relevance = 0.0
        else:
            relevance = (
                0.45 * bm25_norm
                + 0.30 * vsim
                + 0.20 * max(tok_overlap, char_jacc)
                + 0.05 * concept_match
            )

        if relevance < relevance_cutoff:
            continue

        rank_score = relevance
        if sender_canon and str(r["trigger_author_norm"]) == sender_canon:
            rank_score += 0.03
        rlen = len(rep)
        if 10 <= rlen <= 140:
            rank_score += 0.015
        rescored.append((rank_score, relevance, vid, r))

    rescored.sort(key=lambda item: (-item[0], item[2]))

    chosen: list[dict[str, Any]] = []
    seen_replies: set[str] = set()
    seen_triggers: set[str] = set()
    chan_counts: Counter[str] = Counter()

    for rank_sc, rel_sc, vid, r in rescored:
        r_norm = _norm_sent_text_nopunct(r["reply"])
        t_norm = _norm_sent_text_nopunct(r["trigger"])
        if r_norm in seen_replies or t_norm in seen_triggers:
            continue
        ch = str(r["channel"])
        if chan_counts[ch] >= 2 and len(rescored) > k_examples * 2:
            continue
        seen_replies.add(r_norm)
        seen_triggers.add(t_norm)
        chan_counts[ch] += 1
        chosen.append(
            {
                "id": vid,
                "trigger": sanitize_text(str(r["trigger"])),
                "reply": sanitize_text(str(r["reply"])),
                "ts": str(r["ts"]),
                "channel": ch,
                "trigger_author": str(r["trigger_author"]),
                "relevance_score": round(rel_sc, 4),
                "score": round(rank_sc, 4),
            }
        )
        if len(chosen) >= k_examples:
            break

    # If channel cap left fewer than k_examples among already-relevant candidates, backfill from relevant pool only
    if len(chosen) < k_examples:
        for rank_sc, rel_sc, vid, r in rescored:
            r_norm = _norm_sent_text_nopunct(r["reply"])
            t_norm = _norm_sent_text_nopunct(r["trigger"])
            if r_norm in seen_replies or t_norm in seen_triggers:
                continue
            seen_replies.add(r_norm)
            seen_triggers.add(t_norm)
            chosen.append(
                {
                    "id": vid,
                    "trigger": sanitize_text(str(r["trigger"])),
                    "reply": sanitize_text(str(r["reply"])),
                    "ts": str(r["ts"]),
                    "channel": str(r["channel"]),
                    "trigger_author": str(r["trigger_author"]),
                    "relevance_score": round(rel_sc, 4),
                    "score": round(rank_sc, 4),
                }
            )
            if len(chosen) >= k_examples:
                break

    return chosen


# ---------------------------------------------------------------------------
# Main Public API: retrieve(query, sender="")
# ---------------------------------------------------------------------------


def _extract_focused_snippet(text: str, query_terms: list[str], max_len: int = 500) -> str:
    """Center a max_len excerpt around the highest-density cluster of query terms."""
    s = (text or "").strip()
    if len(s) <= max_len or not query_terms:
        return s[:max_len]
    low = s.lower()
    positions: list[tuple[int, str]] = []
    for t in query_terms:
        tl = t.lower()
        if not tl:
            continue
        start = 0
        while True:
            idx = low.find(tl, start)
            if idx == -1:
                break
            positions.append((idx, tl))
            start = idx + max(1, len(tl))
    if not positions:
        return s[:max_len]
    positions.sort()
    best_score = (-1, -1, 0)
    best_pos = 0
    for idx, _ in positions:
        w_start = max(0, idx - max_len // 3)
        w_end = min(len(s), w_start + max_len)
        sub = low[w_start:w_end]
        uniq = sum(1 for t in query_terms if t.lower() in sub)
        tot = sum(sub.count(t.lower()) for t in query_terms)
        sc = (uniq, tot, -idx)
        if sc > best_score:
            best_score = sc
            best_pos = w_start
    if best_pos > 0:
        sp = s.find(" ", best_pos)
        if sp != -1 and sp - best_pos < 25:
            best_pos = sp + 1
    chunk = s[best_pos : best_pos + max_len].strip()
    if best_pos > 0:
        chunk = "..." + chunk[: max(1, max_len - 3)]
    return chunk[:max_len]


def retrieve(
    query: str,
    sender: str = "",
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    retrieval_db_path: Path | str | None = None,
    top_k: int = 6,
    voice_k: int = 4,
    turn_radius: int = 5,
    event_card_cutoff: float = EVENT_CARD_SCORE_CUTOFF,
    event_card_thin_cutoff: float = EVENT_CARD_THIN_CUTOFF,
    voice_relevance_cutoff: float = VOICE_RELEVANCE_CUTOFF,
    max_budget_ms: float = RETRIEVAL_HARD_BUDGET_MS,
) -> dict[str, Any]:
    """Deterministic BM25-primary hybrid retrieval + gated event cards + voice examples.

    Zero LLM calls, hard time budget (`max_budget_ms`, default 800ms: returns
    results gathered so far without raising if elapsed exceeds budget), enforces
    query/sender alt-isolation guard, excludes Miracle_Involker, bots, and all
    archive:old_player_secrets.md chunks. Supports either co-located shadow DB or
    a separate derived retrieval DB via `retrieval_db_path` / `CFUK_RETRIEVAL_DB`
    (ATTACHed read-only as `ret`).
    """
    t0 = time.perf_counter()
    clean_query = (query or "").strip()
    voice_k = max(0, min(5, int(voice_k)))
    budget_s = max(0.0, float(max_budget_ms)) / 1000.0 if max_budget_ms is not None else 0.0
    deadline = (t0 + budget_s) if budget_s > 0.0 else 0.0

    def _budget_exceeded() -> bool:
        return deadline > 0.0 and time.perf_counter() >= deadline

    # Query/sender-level isolation guard (matches live recall_cfuk_memory_snippets)
    if is_blocked_query_or_sender(clean_query, sender):
        return {
            "query": clean_query,
            "sender": "",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "has_sqlite_vec": False,
            "guard_blocked": True,
            "budget_exceeded": False,
            "event_cards_status": "blocked_guard",
            "event_cards": [],
            "hits": [],
            "voice_examples": [],
        }

    p_ret = resolve_retrieval_db_path(db_path, retrieval_db_path)
    conn, has_vec = open_db(
        db_path,
        read_only=True,
        with_vec=True,
        retrieval_db_path=retrieval_db_path,
    )
    event_cards: list[dict[str, Any]] = []
    event_cards_status = "ok"
    bm25_hits: list[dict[str, Any]] = []
    vec_hits: list[dict[str, Any]] = []
    selected_hits: list[dict[str, Any]] = []
    voice_examples: list[dict[str, Any]] = []
    budget_exceeded = False

    def _make_result() -> dict[str, Any]:
        return {
            "query": clean_query,
            "sender": canonical_author(sender),
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "has_sqlite_vec": has_vec,
            "guard_blocked": False,
            "budget_exceeded": budget_exceeded,
            "event_cards_status": event_cards_status,
            "event_cards": event_cards,
            "hits": selected_hits,
            "voice_examples": voice_examples,
        }

    if deadline > 0.0:
        conn.set_progress_handler(lambda: 1 if time.perf_counter() >= deadline else 0, 2000)

    try:
        if _budget_exceeded():
            budget_exceeded = True
            return _make_result()

        db_key = (
            f"{Path(db_path).expanduser().resolve()}|{p_ret.resolve()}"
            if p_ret is not None
            else str(Path(db_path).expanduser().resolve())
        )
        try:
            encoder, ref_ts = _get_cached_encoder(conn, db_key)
        except sqlite3.OperationalError as exc:
            if "interrupt" in str(exc).lower() or _budget_exceeded():
                budget_exceeded = True
                return _make_result()
            raise

        if _budget_exceeded():
            budget_exceeded = True
            return _make_result()

        idf_map = encoder.idf_map if encoder.idf_map else None
        query_vec = encoder.encode_vector(clean_query)
        query_vec_bytes = struct.pack(f"<{encoder.dim}f", *query_vec)
        query_terms = _extract_fts_terms(clean_query, max_terms=10, idf_map=idf_map)

        # 1. Event cards hook (Item 2 table if present, BM25 over events_fts + year/entity guards)
        try:
            event_cards, event_cards_status = _query_event_cards_hook(
                conn,
                clean_query,
                encoder=encoder,
                query_vec=query_vec,
                db_key=db_key,
                limit=5,
                score_cutoff=event_card_cutoff,
                thin_cutoff=event_card_thin_cutoff,
            )
        except sqlite3.OperationalError as exc:
            if "interrupt" in str(exc).lower() or _budget_exceeded():
                budget_exceeded = True
                return _make_result()
            raise

        if _budget_exceeded():
            budget_exceeded = True
            return _make_result()

        # 2. First-class message-level BM25 (human sources prioritized, in-game lower priority)
        #    + sqlite-vec low-weight tie-breaker over embedded windows
        try:
            bm25_hits = _search_bm25(conn, clean_query, limit=40, idf_map=idf_map)
        except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
            if "interrupt" in str(exc).lower() or _budget_exceeded():
                budget_exceeded = True
            else:
                raise

        if _budget_exceeded():
            budget_exceeded = True
        elif RRF_VEC_WEIGHT > 0.0:
            try:
                vec_hits = _search_vec_windows(conn, has_vec, query_vec_bytes, limit=40)
            except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
                if "interrupt" in str(exc).lower() or _budget_exceeded():
                    budget_exceeded = True
                    vec_hits = []
                else:
                    raise

        # 3. Weighted RRF Fusion (BM25 primary, hashed vectors low-weight tie-breaker) + Recency Boost
        fused: dict[str, dict[str, Any]] = {}
        msg_to_win_key: dict[int, str] = {}

        for rank_v, vh in enumerate(vec_hits, start=1):
            fkey = f"win:{vh['win_id']}"
            for mid in vh["msg_ids"]:
                msg_to_win_key.setdefault(mid, fkey)
            fused[fkey] = {
                "kind": "window",
                "source": vh["source"],
                "channel": vh["channel"],
                "anchor_msg_id": vh["anchor_msg_id"],
                "msg_ids": set(vh["msg_ids"]),
                "ts_iso": vh["ts_iso"],
                "ts_unix": vh["ts_unix"],
                "author": ", ".join(vh["authors"][:4]),
                "snippet": _extract_focused_snippet(vh["window_text"], query_terms, 500),
                "bm25_rank": None,
                "vec_rank": rank_v,
                "vec_similarity": vh["vec_similarity"],
                "rrf_score": RRF_VEC_WEIGHT / (RRF_K + rank_v),
            }

        for rank_b, bh in enumerate(bm25_hits, start=1):
            mid = bh["msg_id"]
            existing_key = msg_to_win_key.get(mid)
            focused = _extract_focused_snippet(bh["content"], query_terms, 500)
            if existing_key and existing_key in fused:
                entry = fused[existing_key]
                if entry["bm25_rank"] is None:
                    entry["bm25_rank"] = rank_b
                    entry["rrf_score"] += RRF_BM25_WEIGHT / (RRF_K + rank_b)
                    # Anchor turn expansion directly on the exact BM25-matched message!
                    entry["anchor_msg_id"] = mid
                    entry["ts_iso"] = bh["ts_iso"] or entry["ts_iso"]
                    entry["ts_unix"] = bh["ts_unix"] or entry["ts_unix"]
                    entry["author"] = bh["author"]
                    entry["snippet"] = focused
            else:
                fkey = f"msg:{mid}"
                fused[fkey] = {
                    "kind": "bm25_msg",
                    "source": bh["source"],
                    "channel": bh["channel"],
                    "anchor_msg_id": mid,
                    "msg_ids": {mid},
                    "ts_iso": bh["ts_iso"],
                    "ts_unix": bh["ts_unix"],
                    "author": bh["author"],
                    "snippet": focused,
                    "bm25_rank": rank_b,
                    "vec_rank": None,
                    "vec_similarity": None,
                    "rrf_score": RRF_BM25_WEIGHT / (RRF_K + rank_b),
                }

        # Apply deterministic recency boost & sort
        ranked_items: list[dict[str, Any]] = []
        for entry in fused.values():
            rmult = _recency_multiplier(entry["ts_unix"], ref_ts)
            entry["recency_mult"] = round(rmult, 4)
            entry["score"] = round(entry["rrf_score"] * rmult, 6)
            ranked_items.append(entry)

        ranked_items.sort(key=lambda x: (-x["score"], x["anchor_msg_id"]))

        # Deduplicate overlapping windows/anchors in the same channel
        seen_anchor_ids: set[int] = set()
        seen_msg_sets: list[tuple[str, set[int]]] = []

        for item in ranked_items:
            aid = item["anchor_msg_id"]
            if aid in seen_anchor_ids:
                continue
            mset = item["msg_ids"]
            is_dup = False
            for prev_ch, prev_set in seen_msg_sets:
                if prev_ch == item["channel"]:
                    inter = len(mset & prev_set)
                    if inter > 0 and inter >= max(1, min(len(mset), len(prev_set)) // 2):
                        is_dup = True
                        break
            if is_dup:
                continue

            if budget_exceeded or _budget_exceeded():
                budget_exceeded = True
                turns: list[dict[str, Any]] = []
            else:
                try:
                    turns = _expand_context_turns(
                        conn,
                        source=item["source"],
                        channel=item["channel"],
                        anchor_msg_id=aid,
                        anchor_ts_unix=item["ts_unix"],
                        radius=turn_radius,
                    )
                except sqlite3.OperationalError as exc:
                    if "interrupt" in str(exc).lower() or _budget_exceeded():
                        budget_exceeded = True
                        turns = []
                    else:
                        raise
            seen_anchor_ids.add(aid)
            seen_msg_sets.append((item["channel"], mset | {t["msg_id"] for t in turns}))

            selected_hits.append(
                {
                    "anchor_msg_id": aid,
                    "source": item["source"],
                    "channel": item["channel"],
                    "ts": item["ts_iso"],
                    "author": item["author"],
                    "snippet": item["snippet"],
                    "score": item["score"],
                    "rrf_score": round(item["rrf_score"], 6),
                    "recency_mult": item["recency_mult"],
                    "bm25_rank": item["bm25_rank"],
                    "vec_rank": item["vec_rank"],
                    "vec_similarity": item["vec_similarity"],
                    "context_turns": turns,
                }
            )
            if len(selected_hits) >= top_k:
                break

        # 4. Voice examples (0..5 relevance-gated Roshrak trigger -> reply pairs)
        if voice_k > 0 and not budget_exceeded and not _budget_exceeded():
            try:
                voice_examples = _retrieve_voice_examples(
                    conn,
                    has_vec,
                    clean_query,
                    query_vec_bytes,
                    sender=sender,
                    k_examples=voice_k,
                    relevance_cutoff=voice_relevance_cutoff,
                    encoder=encoder,
                    query_vec=query_vec,
                )
            except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
                if "interrupt" in str(exc).lower() or _budget_exceeded():
                    budget_exceeded = True
                    voice_examples = []
                else:
                    raise
        elif voice_k > 0 and _budget_exceeded():
            budget_exceeded = True

        return _make_result()
    finally:
        try:
            conn.set_progress_handler(None, 0)
        except Exception:
            pass
        conn.close()


# ---------------------------------------------------------------------------
# Paraphrase Retrieval Quality Benchmark (BM25-only vs Hybrid Recall@5)
# ---------------------------------------------------------------------------

PARAPHRASE_BENCHMARK: tuple[dict[str, Any], ...] = (
    {
        "id": "santa_hunt",
        "query": "that santa hunt thing",
        "target_event": "Christmas 2025 / Jan 2026 'Where is Santa?' Puzzle Hunt",
        "match_needles": ("where is santa", "/warp santa", "santa", "present head"),
        "target_card_ids": (510, 683),
    },
    {
        "id": "april_fools_upside_down",
        "query": "when broonie flipped the whole world upside down as a prank",
        "target_event": "April Fools 2021 Fake Bonus Board & Upside-Down World",
        "match_needles": ("upside-down", "upside down", "bonus board", "april fools 2021"),
        "target_card_ids": (480,),
    },
    {
        "id": "dirt_head_drop",
        "query": "how rarely do player skulls drop from shoveling dirt",
        "target_event": "Dirt Head-Drop Statistical Study (~1/20,000)",
        "match_needles": ("1/20,000", "20,000", "head-drop", "dirt head", "shovel dirt", "100k+ dirt"),
        "target_card_ids": (500, 552),
    },
    {
        "id": "mojang_inspection",
        "query": "when a mojang staff member visited to audit the server",
        "target_event": "Official Mojang 'MCEnforcement' Inspection (Jan 2025)",
        "match_needles": ("mcenforcement", "compliance visit", "mojang inspection", "mojang"),
        "target_card_ids": (504,),
    },
    {
        "id": "gnr_horse_race",
        "query": "that long horse race along the northern highway",
        "target_event": "Great North Road Horse Race 2025 (/warp gnrrace2025)",
        "match_needles": ("gnrrace", "horse race", "great north road"),
        "target_card_ids": (509, 561),
    },
    {
        "id": "shadowrealm_mob_cards",
        "query": "catching bosses and mobs inside cards to duel people",
        "target_event": "ShadowRealm Soul Taker Mob Cards & Card Battling",
        "match_needles": ("shadowrealm", "soul taker", "cardshop", "mob card", "card battling"),
        "target_card_ids": (481, 611),
    },
    {
        "id": "ikea_carpark_contest",
        "query": "that vehicle building competition in an ikea parking lot",
        "target_event": "Timeno's Ikea Carpark Vehicle Build Contest",
        "match_needles": ("ikea", "carpark", "octobercar", "vehicle contest"),
        "target_card_ids": (495, 538),
    },
    {
        "id": "log4shell_patch",
        "query": "rushing to fix that critical java logging security bug",
        "target_event": "Log4Shell Emergency Patch (MC-245078)",
        "match_needles": ("log4shell", "log4j", "mc-245078", "245078"),
        "target_card_ids": (486,),
    },
    {
        "id": "copper_skulls_raid",
        "query": "the event where custom copper skeleton invaders attacked",
        "target_event": "The Copper Skulls Raid Event (March 2025)",
        "match_needles": ("copper skulls", "copper skull"),
        "target_card_ids": (505,),
    },
    {
        "id": "the_fool_magazine",
        "query": "that monthly community magazine codelunar and raelon started",
        "target_event": "Launch of 'The Fool' Monthly/Bi-Monthly Newsletter",
        "match_needles": ("the fool", "newsletter", "indesign"),
        "target_card_ids": (491, 496),
    },
)


def evaluate_paraphrase_benchmark(
    db_path: Path | str = DEFAULT_DB_PATH,
    *,
    retrieval_db_path: Path | str | None = None,
    k: int = 5,
) -> dict[str, Any]:
    """Run 10-question paraphrase benchmark comparing BM25-only vs Hybrid recall@k."""
    t0 = time.perf_counter()
    p_ret = resolve_retrieval_db_path(db_path, retrieval_db_path)
    conn, has_vec = open_db(
        db_path,
        read_only=True,
        with_vec=True,
        retrieval_db_path=retrieval_db_path,
    )
    try:
        db_key = (
            f"{Path(db_path).expanduser().resolve()}|{p_ret.resolve()}"
            if p_ret is not None
            else str(Path(db_path).expanduser().resolve())
        )
        encoder, _ = _get_cached_encoder(conn, db_key)
        idf_map = encoder.idf_map if encoder.idf_map else None

        def _matches_needles(text: str, needles: tuple[str, ...]) -> bool:
            low = (text or "").lower()
            return any(n in low for n in needles)

        per_query: list[dict[str, Any]] = []
        bm25_hits_n = 0
        vec_hits_n = 0
        hybrid_hits_n = 0
        card_hits_n = 0

        for item in PARAPHRASE_BENCHMARK:
            q = str(item["query"])
            needles = tuple(item["match_needles"])
            q_terms = _extract_fts_terms(q, max_terms=10, idf_map=idf_map)

            # 1. BM25-only top-k (apples-to-apples candidate pool limit=40 truncated to k + focused snippet + +/-5 turns)
            bm25_raw = _search_bm25(conn, q, limit=40, idf_map=idf_map)
            b_hit = False
            for h in bm25_raw[:k]:
                snip = _extract_focused_snippet(h["content"], q_terms, 500)
                if _matches_needles(snip, needles):
                    b_hit = True
                    break
                turns = _expand_context_turns(
                    conn,
                    source=h["source"],
                    channel=h["channel"],
                    anchor_msg_id=h["msg_id"],
                    anchor_ts_unix=h["ts_unix"],
                    radius=5,
                )
                if any(_matches_needles(t["content"], needles) for t in turns):
                    b_hit = True
                    break

            # 2. Vector-only top-k
            qvec_bytes = encoder.encode_bytes(q)
            vec_raw = _search_vec_windows(conn, has_vec, qvec_bytes, limit=k)
            v_hit = any(
                _matches_needles(_extract_focused_snippet(vh["window_text"], q_terms, 500), needles)
                for vh in vec_raw[:k]
            )

            # 3. Full Hybrid top-k + gated event cards
            res = retrieve(
                q,
                db_path=db_path,
                retrieval_db_path=retrieval_db_path,
                top_k=k,
                voice_k=0,
            )
            h_hit = any(
                _matches_needles(h["snippet"], needles)
                or any(_matches_needles(t["content"], needles) for t in h["context_turns"])
                for h in res["hits"][:k]
            )
            c_hit = any(
                _matches_needles(
                    f"{c.get('name', '')} {c.get('summary', '')} {c.get('outcome', '')}",
                    needles,
                )
                for c in res["event_cards"][:k]
            )

            bm25_hits_n += int(b_hit)
            vec_hits_n += int(v_hit)
            hybrid_hits_n += int(h_hit)
            card_hits_n += int(c_hit)

            per_query.append(
                {
                    "id": item["id"],
                    "query": q,
                    "target_event": item["target_event"],
                    "bm25_hit": b_hit,
                    "vec_hit": v_hit,
                    "hybrid_hit": h_hit,
                    "event_card_hit": c_hit,
                    "returned_cards": [c.get("name") for c in res["event_cards"]],
                    "latency_ms": res["latency_ms"],
                }
            )

        n = len(PARAPHRASE_BENCHMARK)
        return {
            "k": k,
            "total_queries": n,
            "fusion_weights": {
                "bm25": RRF_BM25_WEIGHT,
                "vec": RRF_VEC_WEIGHT,
                "recency_alpha": RECENCY_ALPHA,
            },
            "bm25_recall_at_k": round(bm25_hits_n / max(n, 1), 3),
            "vec_recall_at_k": round(vec_hits_n / max(n, 1), 3),
            "hybrid_recall_at_k": round(hybrid_hits_n / max(n, 1), 3),
            "event_card_recall_at_k": round(card_hits_n / max(n, 1), 3),
            "bm25_hits": bm25_hits_n,
            "vec_hits": vec_hits_n,
            "hybrid_hits": hybrid_hits_n,
            "event_card_hits": card_hits_n,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "per_query": per_query,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Status Inspection & Tiny CLI
# ---------------------------------------------------------------------------


def get_status(
    db_path: Path | str = DEFAULT_DB_PATH,
    *,
    retrieval_db_path: Path | str | None = None,
) -> dict[str, Any]:
    p_ret = resolve_retrieval_db_path(db_path, retrieval_db_path)
    conn, has_vec = open_db(
        db_path,
        read_only=True,
        with_vec=True,
        retrieval_db_path=retrieval_db_path,
    )
    try:
        rs = _ret_schema(conn)
        ret_tables = {
            r[0]
            for r in conn.execute(
                f"SELECT name FROM {rs}.sqlite_master WHERE type='table'"
            ).fetchall()
        }
        state: dict[str, str] = {}
        if "retrieval_build_state" in ret_tables:
            state = {
                str(r[0]): str(r[1])
                for r in conn.execute(
                    f"SELECT key, value FROM {rs}.retrieval_build_state"
                ).fetchall()
            }
        win_total = (
            int(conn.execute(f"SELECT count(*) FROM {rs}.retrieval_windows").fetchone()[0])
            if "retrieval_windows" in ret_tables
            else 0
        )
        win_emb = (
            int(
                conn.execute(
                    f"SELECT count(*) FROM {rs}.retrieval_windows WHERE embedded=1"
                ).fetchone()[0]
            )
            if "retrieval_windows" in ret_tables
            else 0
        )
        vb_total = (
            int(conn.execute(f"SELECT count(*) FROM {rs}.roshrak_voice_bank").fetchone()[0])
            if "roshrak_voice_bank" in ret_tables
            else 0
        )
        vb_emb = (
            int(
                conn.execute(
                    f"SELECT count(*) FROM {rs}.roshrak_voice_bank WHERE embedded=1"
                ).fetchone()[0]
            )
            if "roshrak_voice_bank" in ret_tables
            else 0
        )
        ec_schema = _event_cards_schema(conn)
        ec_total = (
            int(conn.execute(f"SELECT count(*) FROM {ec_schema}.event_cards").fetchone()[0])
            if ec_schema is not None
            else 0
        )
        mo_schema = _msg_order_schema(conn)
        mo_total = (
            int(conn.execute(f"SELECT count(*) FROM {mo_schema}.msg_order").fetchone()[0])
            if mo_schema is not None
            else 0
        )
        return {
            "db_path": str(db_path),
            "retrieval_db_path": str(p_ret) if p_ret is not None else "(co-located)",
            "has_sqlite_vec": has_vec,
            "event_cards_table_present": ec_schema is not None,
            "event_cards_schema": ec_schema,
            "event_cards_count": ec_total,
            "msg_order": {"total": mo_total, "schema": mo_schema},
            "retrieval_windows": {"total": win_total, "embedded": win_emb},
            "roshrak_voice_bank": {"total": vb_total, "embedded": vb_emb},
            "state": state,
        }
    finally:
        conn.close()


def _format_cli_output(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(
        f"Query: {result['query']!r} | Sender: {result['sender'] or '(none)'} | "
        f"Latency: {result['latency_ms']:.2f} ms | sqlite-vec: {result['has_sqlite_vec']}"
    )
    lines.append(
        f"Event Cards ({len(result['event_cards'])}, status={result['event_cards_status']}):"
    )
    if result["event_cards"]:
        for idx, card in enumerate(result["event_cards"], start=1):
            name = card.get("name") or card.get("title") or f"card#{idx}"
            dates = card.get("date_display") or card.get("dates") or card.get("date_start") or ""
            outcome = str(card.get("outcome") or card.get("summary") or "")[:140]
            lines.append(f"  {idx}. {name} ({dates}) [score={card.get('score')}] {outcome}")
    else:
        lines.append("  (none)")

    lines.append(f"\nTop Hits ({len(result['hits'])}):")
    for idx, h in enumerate(result["hits"], start=1):
        ranks = f"bm25={h['bm25_rank']} vec={h['vec_rank']}"
        lines.append(
            f"  {idx}. [{h['source']}:{h['channel']}] {h['ts'][:19]} "
            f"score={h['score']:.5f} ({ranks}, rec={h['recency_mult']}x) "
            f"<{h['author']}> {h['snippet'][:140]}"
        )
        lines.append(f"     context_turns={len(h['context_turns'])} (+/-5 around #{h['anchor_msg_id']})")
        for t in h["context_turns"]:
            marker = ">>" if t["is_anchor"] else "  "
            lines.append(f"       {marker} [{t['ts'][:19]}] <{t['author']}> {t['content'][:120]}")

    lines.append(f"\nRoshrak Voice Examples ({len(result['voice_examples'])}):")
    if result["voice_examples"]:
        for idx, v in enumerate(result["voice_examples"], start=1):
            rel = v.get("relevance_score", v.get("score", 0.0))
            lines.append(
                f"  {idx}. [{v['channel']} {v['ts'][:10]} rel={rel:.3f}] "
                f"{v['trigger_author']}: {v['trigger'][:90]}  ==>  Roshrak: {v['reply'][:110]}"
            )
    else:
        lines.append("  (none)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="CFUK Shadow Hybrid Retrieval + Roshrak Voice Bank CLI"
    )
    parser.add_argument("query", nargs="?", default="", help="Search query string")
    parser.add_argument("--sender", default="", help="Optional sender name for voice affinity")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to CFUK memory SQLite DB")
    parser.add_argument(
        "--retrieval-db",
        default=os.environ.get("CFUK_RETRIEVAL_DB", ""),
        help="Optional separate derived retrieval DB path (defaults to CFUK_RETRIEVAL_DB or co-located with --db)",
    )
    parser.add_argument(
        "--responder-log",
        default=str(DEFAULT_RESPONDER_LOG),
        help="Path to mc_chat_responder.log",
    )
    parser.add_argument(
        "--progress-log",
        default=str(DEFAULT_PROGRESS_LOG),
        help="Path to build progress log",
    )
    parser.add_argument("--top-k", type=int, default=5, help="Number of top hits")
    parser.add_argument("--voice-k", type=int, default=4, help="Max voice examples (0-5)")
    parser.add_argument("--build", action="store_true", help="Build/resume indexes and voice bank")
    parser.add_argument("--rebuild", action="store_true", help="Force full rebuild of indexes and voice bank")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Incrementally index new messages (id > last_indexed_msg_id) and embed pending rows",
    )
    parser.add_argument("--batch-size", type=int, default=1000, help="Embedding batch size")
    parser.add_argument("--status", action="store_true", help="Show build status as JSON")
    parser.add_argument(
        "--eval-paraphrase",
        action="store_true",
        help="Run 10-question paraphrase benchmark (BM25-only vs Hybrid recall@5)",
    )
    parser.add_argument("--json", action="store_true", help="Print retrieval output as JSON")
    args = parser.parse_args(argv)
    ret_db = args.retrieval_db.strip() or None

    if args.status:
        print(json.dumps(get_status(args.db, retrieval_db_path=ret_db), indent=2, ensure_ascii=False))
        return 0

    if args.eval_paraphrase:
        report = evaluate_paraphrase_benchmark(db_path=args.db, retrieval_db_path=ret_db, k=5)
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(
                f"Paraphrase Benchmark (N={report['total_queries']}, k={report['k']}, "
                f"elapsed={report['elapsed_ms']:.1f} ms):"
            )
            print(
                f"  BM25-only recall@{report['k']}:   {report['bm25_hits']}/{report['total_queries']} "
                f"({report['bm25_recall_at_k'] * 100:.1f}%)"
            )
            print(
                f"  Vec-only  recall@{report['k']}:   {report['vec_hits']}/{report['total_queries']} "
                f"({report['vec_recall_at_k'] * 100:.1f}%)"
            )
            print(
                f"  Hybrid    recall@{report['k']}:   {report['hybrid_hits']}/{report['total_queries']} "
                f"({report['hybrid_recall_at_k'] * 100:.1f}%)"
            )
            print(
                f"  EventCard recall@{report['k']}:   {report['event_card_hits']}/{report['total_queries']} "
                f"({report['event_card_recall_at_k'] * 100:.1f}%)"
            )
            for row in report["per_query"]:
                print(
                    f"  - [{row['id']}] BM25={'HIT ' if row['bm25_hit'] else 'MISS'} | "
                    f"VEC={'HIT ' if row['vec_hit'] else 'MISS'} | "
                    f"HYB={'HIT ' if row['hybrid_hit'] else 'MISS'} | "
                    f"CARD={'HIT ' if row['event_card_hit'] else 'MISS'} | "
                    f"{row['query']!r}"
                )
        return 0

    if args.refresh:
        summary = refresh_incremental(
            db_path=args.db,
            responder_log=args.responder_log,
            progress_log=args.progress_log,
            batch_size=args.batch_size,
            retrieval_db_path=ret_db,
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if args.build or args.rebuild:
        summary = build_all(
            db_path=args.db,
            responder_log=args.responder_log,
            progress_log=args.progress_log,
            rebuild=args.rebuild,
            batch_size=args.batch_size,
            retrieval_db_path=ret_db,
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if not args.query:
        parser.print_help()
        return 1

    res = retrieve(
        args.query,
        sender=args.sender,
        db_path=args.db,
        retrieval_db_path=ret_db,
        top_k=args.top_k,
        voice_k=args.voice_k,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(_format_cli_output(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
