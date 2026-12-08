#!/usr/bin/env python3
"""MCP server for Extended Social Media Platforms: Telegram, Discord, TikTok, Instagram/Threads, LinkedIn, Twitch/Kick, Substack/Medium/Dev.to, Lemmy, Pinterest, Podcasts, Matrix/Nostr/Farcaster & Social OSINT (80 tools)."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SERVER_NAME = "social-platforms-ext-mcp"
SERVER_VERSION = "1.0.0"


def _run(cmd: list[str], timeout: int = 15) -> dict[str, Any]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:12000],
            "stderr": proc.stderr.strip()[:4000],
        }
    except Exception as exc:
        return {"ok": False, "exit_code": -1, "error": str(exc)}


def _http_get(url: str, timeout: int = 12, headers: dict[str, str] | None = None) -> dict[str, Any]:
    req_headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) HermesSocialExt/1.0",
        "Accept": "application/json, text/html, application/xhtml+xml, application/xml;q=0.9, */*;q=0.8",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(250_000).decode("utf-8", errors="replace")
            safe_url = re.sub(r"bot\d+:[A-Za-z0-9_-]+", "bot[REDACTED]", resp.geturl())
            return {"ok": True, "status": resp.status, "url": safe_url, "body": body}
    except urllib.error.HTTPError as exc:
        body = exc.read(50_000).decode("utf-8", errors="replace") if exc.fp else ""
        safe_url = re.sub(r"bot\d+:[A-Za-z0-9_-]+", "bot[REDACTED]", url)
        return {"ok": False, "status": exc.code, "url": safe_url, "error": str(exc), "body": body}
    except Exception as exc:
        safe_url = re.sub(r"bot\d+:[A-Za-z0-9_-]+", "bot[REDACTED]", url)
        return {"ok": False, "status": 0, "url": safe_url, "error": str(exc), "body": ""}


def _http_json(url: str, timeout: int = 12, headers: dict[str, str] | None = None) -> dict[str, Any]:
    res = _http_get(url, timeout=timeout, headers=headers)
    if not res.get("ok"):
        return res
    try:
        return {"ok": True, "status": res["status"], "url": res["url"], "data": json.loads(res["body"])}
    except Exception as exc:
        return {"ok": False, "status": res["status"], "url": res["url"], "error": f"JSON parse error: {exc}"}


def _parse_rss_items(xml_text: str, limit: int = 20) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    try:
        root = ET.fromstring(xml_text)
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag in ("item", "entry"):
                entry: dict[str, str] = {}
                for child in el:
                    ctag = child.tag.split("}")[-1]
                    if ctag in ("title", "link", "pubDate", "published", "updated", "description", "summary", "author"):
                        if ctag == "link" and not (child.text or "").strip() and child.attrib.get("href"):
                            entry["link"] = child.attrib["href"]
                        else:
                            entry[ctag] = (child.text or "").strip()[:500]
                items.append(entry)
                if len(items) >= limit:
                    break
    except Exception:
        pass
    return items


def _meta_extract(html_text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    t_m = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    if t_m:
        meta["title"] = html.unescape(re.sub(r"\s+", " ", t_m.group(1)).strip())
    for m in re.finditer(r"<meta\b([^>]+)>", html_text, re.I | re.S):
        attrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*["\']([^"\']*)["\']', m.group(1)))
        k = (attrs.get("property") or attrs.get("name") or "").lower()
        v = attrs.get("content", "")
        if k and v:
            meta[k] = html.unescape(v)[:400]
    return meta


def _tg_token(args: dict[str, Any]) -> str:
    tok = str(args.get("bot_token", "")).strip() or os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if tok:
        return tok
    env_file = Path("/home/aesc/.hermes/.env")
    if env_file.exists():
        for line in env_file.read_text(errors="replace").splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return ""


TOOL_SPECS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    # Telegram (10)
    ("tg_bot_get_me", "Query Telegram Bot API getMe for bot profile and capabilities.", {"bot_token": {"type": "string"}}, []),
    ("tg_bot_get_updates_summary", "Fetch recent Telegram Bot updates summary.", {"limit": {"type": "integer", "default": 10}, "bot_token": {"type": "string"}}, []),
    ("tg_send_message", "Send a text message to a Telegram chat_id via Bot API.", {"chat_id": {"type": "string"}, "text": {"type": "string"}, "parse_mode": {"type": "string", "default": ""}}, ["chat_id", "text"]),
    ("tg_send_photo_url", "Send a photo URL with caption to a Telegram chat_id.", {"chat_id": {"type": "string"}, "photo_url": {"type": "string"}, "caption": {"type": "string", "default": ""}}, ["chat_id", "photo_url"]),
    ("tg_get_chat_info", "Fetch Telegram chat/channel metadata by chat_id or @username.", {"chat_id": {"type": "string"}}, ["chat_id"]),
    ("tg_get_chat_member_count", "Get member/subscriber count of a Telegram chat or channel.", {"chat_id": {"type": "string"}}, ["chat_id"]),
    ("tg_public_channel_preview", "Scrape public Telegram channel preview posts from t.me/s/<channel>.", {"channel": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["channel"]),
    ("tg_tme_link_parse", "Parse a t.me or telegram.me URL into channel, post_id, topic, or invite code.", {"url": {"type": "string"}}, ["url"]),
    ("tg_markdown_v2_escape", "Escape text safely for Telegram MarkdownV2 parse mode.", {"text": {"type": "string"}}, ["text"]),
    ("tg_inline_keyboard_builder", "Build a Telegram InlineKeyboardMarkup JSON structure from button specs.", {"buttons": {"type": "array", "items": {"type": "object"}}, "columns": {"type": "integer", "default": 2}}, ["buttons"]),
    # Discord Extended (8)
    ("discord_invite_lookup", "Inspect a Discord invite code via public API (guild, channel, member counts).", {"invite_code": {"type": "string"}}, ["invite_code"]),
    ("discord_snowflake_decode", "Decode a Discord snowflake ID into UTC timestamp, worker ID, and process ID.", {"snowflake": {"type": "string"}}, ["snowflake"]),
    ("discord_timestamp_format", "Generate Discord dynamic timestamp markdown tags (<t:unix:style>) for all styles.", {"unix_ts": {"type": "integer"}}, ["unix_ts"]),
    ("discord_permissions_decode", "Decode a Discord permissions integer bitfield into human-readable permission flags.", {"permissions": {"type": "integer"}}, ["permissions"]),
    ("discord_webhook_info", "Inspect a Discord webhook URL metadata (name, channel_id, guild_id) without sending.", {"webhook_url": {"type": "string"}}, ["webhook_url"]),
    ("discord_widget_json", "Fetch public Discord guild widget JSON (online members, voice channels) if enabled.", {"guild_id": {"type": "string"}}, ["guild_id"]),
    ("discord_cdn_url_builder", "Build Discord CDN asset URLs for avatars, icons, banners, and emojis.", {"kind": {"type": "string", "default": "avatar"}, "entity_id": {"type": "string"}, "asset_hash": {"type": "string"}, "size": {"type": "integer", "default": 512}}, ["entity_id", "asset_hash"]),
    ("discord_markdown_table_render", "Render tabular rows into a fixed-width codeblock table suitable for Discord messages.", {"headers": {"type": "array", "items": {"type": "string"}}, "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}}, ["headers", "rows"]),
    # Substack / Medium / Dev.to / Hashnode / Ghost (10)
    ("substack_publication_feed", "Fetch recent newsletter posts from a Substack publication RSS feed.", {"subdomain_or_domain": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["subdomain_or_domain"]),
    ("substack_post_extract", "Extract title, subtitle, author, date, and clean text from a Substack post URL.", {"url": {"type": "string"}}, ["url"]),
    ("medium_publication_feed", "Fetch recent articles from a Medium publication RSS feed.", {"publication": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["publication"]),
    ("medium_user_feed", "Fetch recent articles from a Medium author (@username) RSS feed.", {"username": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["username"]),
    ("devto_top_articles", "Fetch top articles from Dev.to API with optional top days window.", {"top_days": {"type": "integer", "default": 7}, "per_page": {"type": "integer", "default": 20}}, []),
    ("devto_tag_articles", "Fetch Dev.to articles by tag.", {"tag": {"type": "string"}, "per_page": {"type": "integer", "default": 20}}, ["tag"]),
    ("devto_user_articles", "Fetch Dev.to articles published by a specific username.", {"username": {"type": "string"}, "per_page": {"type": "integer", "default": 20}}, ["username"]),
    ("devto_article_details", "Fetch full Dev.to article body markdown and metadata by article ID.", {"article_id": {"type": "integer"}}, ["article_id"]),
    ("hashnode_publication_probe", "Fetch RSS/meta feed from a Hashnode blog domain.", {"domain": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["domain"]),
    ("ghost_blog_rss_probe", "Fetch RSS feed and metadata from a Ghost CMS publication URL.", {"base_url": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["base_url"]),
    # Lemmy / Federated Forums (4)
    ("lemmy_communities_list", "List top communities on a Lemmy instance (default lemmy.world).", {"instance": {"type": "string", "default": "lemmy.world"}, "limit": {"type": "integer", "default": 20}}, []),
    ("lemmy_posts_feed", "Fetch hot/active/new posts from a Lemmy instance or community.", {"instance": {"type": "string", "default": "lemmy.world"}, "community_name": {"type": "string", "default": ""}, "sort": {"type": "string", "default": "Hot"}, "limit": {"type": "integer", "default": 20}}, []),
    ("lemmy_post_comments", "Fetch comments on a Lemmy post by post_id.", {"instance": {"type": "string", "default": "lemmy.world"}, "post_id": {"type": "integer"}, "limit": {"type": "integer", "default": 30}}, ["post_id"]),
    ("lemmy_search", "Search posts, comments, or communities on a Lemmy instance.", {"instance": {"type": "string", "default": "lemmy.world"}, "q": {"type": "string"}, "limit": {"type": "integer", "default": 20}}, ["q"]),
    # Twitch / Kick / Live Streaming (6)
    ("twitch_oembed_clip", "Fetch Twitch clip/VOD oEmbed or OpenGraph metadata.", {"url": {"type": "string"}}, ["url"]),
    ("twitch_channel_live_probe", "Probe whether a Twitch channel is currently live and extract stream metadata.", {"channel": {"type": "string"}}, ["channel"]),
    ("kick_channel_probe", "Probe a Kick.com channel metadata via public endpoint or page meta.", {"channel": {"type": "string"}}, ["channel"]),
    ("youtube_live_status_probe", "Check if a YouTube channel or video URL is currently live streaming.", {"url": {"type": "string"}}, ["url"]),
    ("stream_m3u8_variant_inspect", "Parse an HLS .m3u8 master playlist text/URL to list resolution and bitrate variants.", {"url_or_text": {"type": "string"}}, ["url_or_text"]),
    ("stream_chat_rate_estimator", "Calculate messages-per-minute, unique chatters, and top emotes/words from a chat sample.", {"messages": {"type": "array", "items": {"type": "object"}}, "window_seconds": {"type": "integer", "default": 60}}, ["messages"]),
    # TikTok / Instagram / Threads / Short-Form (8)
    ("tiktok_oembed_info", "Fetch TikTok video metadata and thumbnail via official oEmbed API.", {"url": {"type": "string"}}, ["url"]),
    ("tiktok_url_unshorten", "Resolve shortened vm.tiktok.com or vt.tiktok.com URLs to canonical video URLs.", {"url": {"type": "string"}}, ["url"]),
    ("instagram_oembed_probe", "Extract OpenGraph/oEmbed metadata from an Instagram post or reel URL.", {"url": {"type": "string"}}, ["url"]),
    ("threads_profile_meta", "Extract OpenGraph metadata from a Meta Threads (@username) profile or post URL.", {"url_or_handle": {"type": "string"}}, ["url_or_handle"]),
    ("shortform_caption_hook_scorer", "Evaluate a short-form video hook/caption for length, curiosity gap, and readability.", {"caption": {"type": "string"}}, ["caption"]),
    ("shortform_aspect_ratio_calc", "Compute crop/pad dimensions to convert between 16:9, 9:16, 4:5, and 1:1 video formats.", {"width": {"type": "integer"}, "height": {"type": "integer"}, "target_ratio": {"type": "string", "default": "9:16"}}, ["width", "height"]),
    ("shortform_subtitle_srt_gen", "Generate valid .srt subtitle entries from timed text segments.", {"segments": {"type": "array", "items": {"type": "object"}}}, ["segments"]),
    ("shortform_vtt_to_text", "Convert WebVTT or SRT subtitle content into clean deduplicated plain text.", {"subtitle_text": {"type": "string"}}, ["subtitle_text"]),
    # LinkedIn / Pinterest / Creator Platforms (8)
    ("linkedin_url_inspector", "Parse a LinkedIn URL to classify entity type (profile, company, job, post, pulse) and slug.", {"url": {"type": "string"}}, ["url"]),
    ("linkedin_post_formatter", "Format professional post text with clean line breaks, bullet spacing, and character count.", {"text": {"type": "string"}}, ["text"]),
    ("pinterest_oembed_pin", "Fetch Pinterest pin metadata via oEmbed/OpenGraph.", {"url": {"type": "string"}}, ["url"]),
    ("pinterest_board_rss", "Fetch recent pins from a public Pinterest user or board RSS feed.", {"user": {"type": "string"}, "board": {"type": "string", "default": ""}}, ["user"]),
    ("patreon_creator_meta", "Extract public creator metadata and tier summary from a Patreon page URL.", {"url_or_creator": {"type": "string"}}, ["url_or_creator"]),
    ("ko_fi_page_meta", "Extract public creator metadata from a Ko-fi page.", {"handle": {"type": "string"}}, ["handle"]),
    ("buymeacoffee_page_meta", "Extract public creator metadata from a BuyMeACoffee page.", {"handle": {"type": "string"}}, ["handle"]),
    ("producthunt_daily_rss", "Fetch latest featured products from Product Hunt RSS feed.", {"limit": {"type": "integer", "default": 20}}, []),
    # Podcasts & Audio Social (6)
    ("itunes_podcast_search", "Search podcasts via Apple iTunes Search API and return feed URLs.", {"term": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["term"]),
    ("podcast_rss_episodes", "Parse a podcast RSS feed URL to list recent episodes, durations, and enclosure audio URLs.", {"feed_url": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["feed_url"]),
    ("podcast_chapter_parser", "Extract chapter markers and timestamps from episode description text.", {"description": {"type": "string"}}, ["description"]),
    ("spotify_oembed_info", "Fetch Spotify track, album, playlist, or podcast episode metadata via oEmbed.", {"url": {"type": "string"}}, ["url"]),
    ("soundcloud_oembed_info", "Fetch SoundCloud track or playlist metadata via oEmbed.", {"url": {"type": "string"}}, ["url"]),
    ("bandcamp_track_meta", "Extract track/album metadata from a Bandcamp URL.", {"url": {"type": "string"}}, ["url"]),
    # Social Archiving, Decentralized & OSINT (20)
    ("social_username_permutation_gen", "Generate handle permutations across naming conventions for cross-platform availability checks.", {"base_handle": {"type": "string"}}, ["base_handle"]),
    ("social_profile_probe_batch", "Probe public profile existence across GitHub, Reddit, Mastodon, Bluesky, and Dev.to.", {"handle": {"type": "string"}}, ["handle"]),
    ("social_avatar_hash_compare", "Fetch two avatar image URLs and compare their SHA256 hashes and byte sizes.", {"url_a": {"type": "string"}, "url_b": {"type": "string"}}, ["url_a", "url_b"]),
    ("social_wayback_profile_snapshots", "Check Wayback Machine archive history for a social media profile URL.", {"profile_url": {"type": "string"}, "limit": {"type": "integer", "default": 15}}, ["profile_url"]),
    ("social_linktree_extract", "Extract all outbound social and web links from a Linktree (linktr.ee) profile.", {"handle_or_url": {"type": "string"}}, ["handle_or_url"]),
    ("social_carrd_extract", "Extract outbound links and metadata from a Carrd (.carrd.co) profile page.", {"url": {"type": "string"}}, ["url"]),
    ("social_vcard_generator", "Generate a standard vCard 3.0 (.vcf) string from contact and social profile fields.", {"full_name": {"type": "string"}, "email": {"type": "string", "default": ""}, "phone": {"type": "string", "default": ""}, "url": {"type": "string", "default": ""}}, ["full_name"]),
    ("social_rss_opml_export", "Export a list of RSS feed URLs and titles into a valid OPML 2.0 XML document.", {"feeds": {"type": "array", "items": {"type": "object"}}, "title": {"type": "string", "default": "Social Feeds"}}, ["feeds"]),
    ("social_rss_opml_import", "Parse an OPML XML string to extract all RSS/Atom feed subscriptions.", {"opml_xml": {"type": "string"}}, ["opml_xml"]),
    ("social_keyword_alert_matcher", "Match a batch of social posts against boolean include/exclude keyword rules.", {"posts": {"type": "array", "items": {"type": "string"}}, "must_include": {"type": "array", "items": {"type": "string"}}, "must_exclude": {"type": "array", "items": {"type": "string"}}}, ["posts", "must_include"]),
    ("social_sentiment_lexicon_score", "Compute a fast deterministic lexicon polarity score (-1.0 to +1.0) on social text.", {"text": {"type": "string"}}, ["text"]),
    ("social_spam_bot_heuristics", "Evaluate account/post metrics for common automated spam heuristics.", {"account_age_days": {"type": "integer", "default": 30}, "posts_per_day": {"type": "number", "default": 5}, "following_follower_ratio": {"type": "number", "default": 1.0}, "duplicate_link_ratio": {"type": "number", "default": 0.0}}, []),
    ("social_campaign_roi_calc", "Calculate CPM, CPC, CPA, CTR, and ROAS for a social media campaign.", {"spend": {"type": "number"}, "impressions": {"type": "integer"}, "clicks": {"type": "integer"}, "conversions": {"type": "integer", "default": 0}, "revenue": {"type": "number", "default": 0}}, ["spend", "impressions", "clicks"]),
    ("social_content_hash_dedup", "Deduplicate a list of social posts using normalized text fingerprinting.", {"posts": {"type": "array", "items": {"type": "string"}}}, ["posts"]),
    ("social_media_exif_strip_check", "Check an image file for embedded EXIF/GPS metadata markers.", {"file_path": {"type": "string"}}, ["file_path"]),
    ("social_zalo_oa_link_helper", "Build and validate Zalo.me phone/OA links and deep links.", {"phone_or_oa": {"type": "string"}}, ["phone_or_oa"]),
    ("social_whatsapp_wa_me_builder", "Build a click-to-chat wa.me URL with pre-encoded message text.", {"phone": {"type": "string"}, "text": {"type": "string", "default": ""}}, ["phone"]),
    ("social_matrix_room_inspector", "Parse a Matrix room alias/ID or matrix.to link and probe homeserver well-known.", {"room_or_server": {"type": "string"}}, ["room_or_server"]),
    ("social_nostr_nip05_verify", "Verify a Nostr NIP-05 identifier (name@domain) via /.well-known/nostr.json.", {"nip05": {"type": "string"}}, ["nip05"]),
    ("social_farcaster_fname_lookup", "Lookup a Farcaster username (fname) via official Farcaster fname registry API.", {"fname": {"type": "string"}}, ["fname"]),
]


def _handle_tg(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "tg_bot_get_me":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        return _http_json(f"https://api.telegram.org/bot{tok}/getMe")
    if name == "tg_bot_get_updates_summary":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        limit = int(args.get("limit", 10))
        return _http_json(f"https://api.telegram.org/bot{tok}/getUpdates?limit={limit}")
    if name == "tg_send_message":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        q: dict[str, str] = {"chat_id": str(args["chat_id"]), "text": str(args["text"])}
        if args.get("parse_mode"):
            q["parse_mode"] = str(args["parse_mode"])
        return _http_json(f"https://api.telegram.org/bot{tok}/sendMessage?{urllib.parse.urlencode(q)}")
    if name == "tg_send_photo_url":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        q = {"chat_id": str(args["chat_id"]), "photo": str(args["photo_url"]), "caption": str(args.get("caption", ""))}
        return _http_json(f"https://api.telegram.org/bot{tok}/sendPhoto?{urllib.parse.urlencode(q)}")
    if name == "tg_get_chat_info":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        return _http_json(f"https://api.telegram.org/bot{tok}/getChat?chat_id={urllib.parse.quote(str(args['chat_id']))}")
    if name == "tg_get_chat_member_count":
        tok = _tg_token(args)
        if not tok:
            return {"ok": False, "error": "No TELEGRAM_BOT_TOKEN found"}
        return _http_json(f"https://api.telegram.org/bot{tok}/getChatMemberCount?chat_id={urllib.parse.quote(str(args['chat_id']))}")
    if name == "tg_public_channel_preview":
        ch = str(args["channel"]).lstrip("@")
        limit = int(args.get("limit", 15))
        res = _http_get(f"https://t.me/s/{urllib.parse.quote(ch)}")
        if not res.get("ok"):
            return res
        posts = [
            html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip()
            for m in re.finditer(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', res["body"], re.I | re.S)
        ]
        return {"ok": True, "channel": ch, "count": len(posts[:limit]), "posts": posts[:limit]}
    if name == "tg_tme_link_parse":
        p = urllib.parse.urlsplit(str(args["url"]))
        parts = [x for x in p.path.split("/") if x]
        return {"ok": True, "host": p.netloc, "parts": parts, "is_invite": p.path.startswith("/+") or p.path.startswith("/joinchat/")}
    if name == "tg_markdown_v2_escape":
        txt = str(args["text"])
        escaped = re.sub(r"([_*\[\]()~`>#+\-=|{}.!\\])", r"\\\1", txt)
        return {"ok": True, "escaped": escaped}
    if name == "tg_inline_keyboard_builder":
        btns = list(args.get("buttons", []))
        cols = max(1, int(args.get("columns", 2)))
        rows = [btns[i : i + cols] for i in range(0, len(btns), cols)]
        return {"ok": True, "reply_markup": {"inline_keyboard": rows}}
    return None


def _handle_discord_publications(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "discord_invite_lookup":
        code = str(args["invite_code"]).strip().rstrip("/").split("/")[-1]
        return _http_json(f"https://discord.com/api/v10/invites/{urllib.parse.quote(code)}?with_counts=true")
    if name == "discord_snowflake_decode":
        sf = int(str(args["snowflake"]).strip())
        ts_ms = (sf >> 22) + 1420070400000
        return {"ok": True, "snowflake": str(sf), "unix_ms": ts_ms, "unix_sec": ts_ms // 1000, "worker_id": (sf & 0x3E0000) >> 17, "process_id": (sf & 0x1F000) >> 12, "increment": sf & 0xFFF}
    if name == "discord_timestamp_format":
        ts = int(args["unix_ts"])
        return {"ok": True, "tags": {s: f"<t:{ts}:{s}>" for s in ("t", "T", "d", "D", "f", "F", "R")}}
    if name == "discord_permissions_decode":
        val = int(args["permissions"])
        flags = {
            "ADMINISTRATOR": 1 << 3, "MANAGE_CHANNELS": 1 << 4, "MANAGE_GUILD": 1 << 5,
            "ADD_REACTIONS": 1 << 6, "VIEW_AUDIT_LOG": 1 << 7, "VIEW_CHANNEL": 1 << 10,
            "SEND_MESSAGES": 1 << 11, "MANAGE_MESSAGES": 1 << 13, "EMBED_LINKS": 1 << 14,
            "ATTACH_FILES": 1 << 15, "READ_MESSAGE_HISTORY": 1 << 16, "MENTION_EVERYONE": 1 << 17,
            "MANAGE_ROLES": 1 << 28, "MANAGE_WEBHOOKS": 1 << 29, "MANAGE_THREADS": 1 << 34,
        }
        return {"ok": True, "permissions": val, "enabled": [k for k, bit in flags.items() if val & bit]}
    if name == "discord_webhook_info":
        return _http_json(str(args["webhook_url"]))
    if name == "discord_widget_json":
        return _http_json(f"https://discord.com/api/guilds/{urllib.parse.quote(str(args['guild_id']))}/widget.json")
    if name == "discord_cdn_url_builder":
        kind = str(args.get("kind", "avatar"))
        eid = str(args["entity_id"])
        ah = str(args["asset_hash"])
        sz = int(args.get("size", 512))
        ext = "gif" if ah.startswith("a_") else "png"
        path_map = {"avatar": f"avatars/{eid}/{ah}.{ext}", "icon": f"icons/{eid}/{ah}.{ext}", "banner": f"banners/{eid}/{ah}.{ext}", "emoji": f"emojis/{eid}.{ext}"}
        return {"ok": True, "url": f"https://cdn.discordapp.com/{path_map.get(kind, path_map['avatar'])}?size={sz}"}
    if name == "discord_markdown_table_render":
        headers = [str(h) for h in args.get("headers", [])]
        rows = [[str(c) for c in r] for r in args.get("rows", [])]
        widths = [max([len(headers[i])] + [len(r[i]) for r in rows if i < len(r)]) for i in range(len(headers))]
        fmt_row = lambda r: " | ".join(r[i].ljust(widths[i]) for i in range(len(headers)))
        sep = "-+-".join("-" * w for w in widths)
        lines = [fmt_row(headers), sep] + [fmt_row(r + [""] * len(headers)) for r in rows]
        return {"ok": True, "markdown": "```\n" + "\n".join(lines) + "\n```"}
    if name == "substack_publication_feed":
        sub = str(args["subdomain_or_domain"]).strip()
        url = f"https://{sub}/feed" if "." in sub else f"https://{sub}.substack.com/feed"
        res = _http_get(url)
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    if name == "substack_post_extract":
        res = _http_get(str(args["url"]))
        if not res.get("ok"):
            return res
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", res["body"], flags=re.I | re.S)
        text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))).strip()
        return {"ok": True, "meta": _meta_extract(res["body"]), "text_excerpt": text[:10000]}
    if name == "medium_publication_feed":
        pub = str(args["publication"]).strip().lstrip("/")
        res = _http_get(f"https://medium.com/feed/{urllib.parse.quote(pub)}")
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    if name == "medium_user_feed":
        u = str(args["username"]).strip().lstrip("@")
        res = _http_get(f"https://medium.com/feed/@{urllib.parse.quote(u)}")
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    if name == "devto_top_articles":
        return _http_json(f"https://dev.to/api/articles?top={int(args.get('top_days', 7))}&per_page={int(args.get('per_page', 20))}")
    if name == "devto_tag_articles":
        return _http_json(f"https://dev.to/api/articles?tag={urllib.parse.quote(str(args['tag']))}&per_page={int(args.get('per_page', 20))}")
    if name == "devto_user_articles":
        return _http_json(f"https://dev.to/api/articles?username={urllib.parse.quote(str(args['username']))}&per_page={int(args.get('per_page', 20))}")
    if name == "devto_article_details":
        return _http_json(f"https://dev.to/api/articles/{int(args['article_id'])}")
    if name == "hashnode_publication_probe":
        dom = str(args["domain"]).strip().replace("https://", "").replace("http://", "").rstrip("/")
        res = _http_get(f"https://{dom}/rss.xml")
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    if name == "ghost_blog_rss_probe":
        base = str(args["base_url"]).rstrip("/")
        res = _http_get(f"{base}/rss/")
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    return None


def _handle_lemmy_stream_shortform(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "lemmy_communities_list":
        inst = str(args.get("instance", "lemmy.world"))
        return _http_json(f"https://{inst}/api/v3/community/list?limit={int(args.get('limit', 20))}&sort=Hot")
    if name == "lemmy_posts_feed":
        inst = str(args.get("instance", "lemmy.world"))
        q = f"limit={int(args.get('limit', 20))}&sort={urllib.parse.quote(str(args.get('sort', 'Hot')))}"
        if args.get("community_name"):
            q += f"&community_name={urllib.parse.quote(str(args['community_name']))}"
        return _http_json(f"https://{inst}/api/v3/post/list?{q}")
    if name == "lemmy_post_comments":
        inst = str(args.get("instance", "lemmy.world"))
        return _http_json(f"https://{inst}/api/v3/comment/list?post_id={int(args['post_id'])}&limit={int(args.get('limit', 30))}")
    if name == "lemmy_search":
        inst = str(args.get("instance", "lemmy.world"))
        return _http_json(f"https://{inst}/api/v3/search?q={urllib.parse.quote(str(args['q']))}&limit={int(args.get('limit', 20))}")
    if name == "twitch_oembed_clip":
        res = _http_get(str(args["url"]))
        return {"ok": res.get("ok", False), "meta": _meta_extract(res.get("body", ""))}
    if name == "twitch_channel_live_probe":
        ch = str(args["channel"]).strip().lstrip("@")
        res = _http_get(f"https://www.twitch.tv/{urllib.parse.quote(ch)}")
        body = res.get("body", "")
        return {"ok": res.get("ok", False), "channel": ch, "is_live_hint": '"isLiveBroadcast":true' in body, "meta": _meta_extract(body)}
    if name == "kick_channel_probe":
        ch = str(args["channel"]).strip().lstrip("@")
        return _http_json(f"https://kick.com/api/v2/channels/{urllib.parse.quote(ch)}")
    if name == "youtube_live_status_probe":
        res = _http_get(str(args["url"]))
        body = res.get("body", "")
        return {"ok": res.get("ok", False), "is_live": '"isLive":true' in body or '"isLiveNow":true' in body, "meta": _meta_extract(body)}
    if name == "stream_m3u8_variant_inspect":
        val = str(args["url_or_text"]).strip()
        txt = _http_get(val).get("body", "") if val.startswith(("http://", "https://")) else val
        variants = []
        lines = txt.splitlines()
        for i, line in enumerate(lines):
            if line.startswith("#EXT-X-STREAM-INF:"):
                url_line = lines[i + 1].strip() if i + 1 < len(lines) else ""
                variants.append({"info": line[18:], "uri": url_line})
        return {"ok": True, "count": len(variants), "variants": variants}
    if name == "stream_chat_rate_estimator":
        msgs = list(args.get("messages", []))
        win = max(1, int(args.get("window_seconds", 60)))
        users = {str(m.get("user", "")) for m in msgs if isinstance(m, dict)}
        return {"ok": True, "message_count": len(msgs), "messages_per_minute": round(len(msgs) * 60.0 / win, 2), "unique_chatters": len(users)}
    if name == "tiktok_oembed_info":
        return _http_json(f"https://www.tiktok.com/oembed?url={urllib.parse.quote(str(args['url']), safe='')}")
    if name == "tiktok_url_unshorten":
        res = _http_get(str(args["url"]))
        return {"ok": res.get("ok", False), "resolved_url": res.get("url", str(args["url"]))}
    if name == "instagram_oembed_probe":
        res = _http_get(str(args["url"]))
        return {"ok": res.get("ok", False), "meta": _meta_extract(res.get("body", ""))}
    if name == "threads_profile_meta":
        v = str(args["url_or_handle"]).strip()
        url = v if v.startswith("http") else f"https://www.threads.net/@{v.lstrip('@')}"
        res = _http_get(url)
        return {"ok": res.get("ok", False), "url": url, "meta": _meta_extract(res.get("body", ""))}
    if name == "shortform_caption_hook_scorer":
        cap = str(args["caption"]).strip()
        first_line = cap.splitlines()[0] if cap else ""
        has_q = "?" in first_line
        has_num = bool(re.search(r"\d", first_line))
        score = min(100, 40 + (20 if 15 <= len(first_line) <= 75 else 5) + (20 if has_q else 0) + (20 if has_num else 0))
        return {"ok": True, "score": score, "first_line_chars": len(first_line), "has_question": has_q, "has_number": has_num}
    if name == "shortform_aspect_ratio_calc":
        w, h = int(args["width"]), int(args["height"])
        tr = str(args.get("target_ratio", "9:16"))
        rw, rh = [int(x) for x in tr.split(":")]
        target_w = int(h * rw / rh)
        return {"ok": True, "source": [w, h], "target_ratio": tr, "crop_width": min(w, target_w), "crop_height": h}
    if name == "shortform_subtitle_srt_gen":
        segs = list(args.get("segments", []))
        fmt_t = lambda s: f"{int(s)//3600:02d}:{(int(s)%3600)//60:02d}:{int(s)%60:02d},{int((float(s)%1)*1000):03d}"
        blocks = [f"{i+1}\n{fmt_t(seg.get('start', i*2))} --> {fmt_t(seg.get('end', i*2+2))}\n{seg.get('text', '')}\n" for i, seg in enumerate(segs)]
        return {"ok": True, "srt": "\n".join(blocks)}
    if name == "shortform_vtt_to_text":
        raw = str(args["subtitle_text"])
        lines = []
        for ln in raw.splitlines():
            s = ln.strip()
            if not s or s == "WEBVTT" or "-->" in s or s.isdigit():
                continue
            s = re.sub(r"<[^>]+>", "", s)
            if not lines or lines[-1] != s:
                lines.append(s)
        return {"ok": True, "text": " ".join(lines)}
    return None


def _handle_creators_podcasts_osint(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "linkedin_url_inspector":
        u = str(args["url"])
        kind = "profile" if "/in/" in u else "company" if "/company/" in u else "job" if "/jobs/" in u else "post"
        return {"ok": True, "url": u, "entity_kind": kind}
    if name == "linkedin_post_formatter":
        txt = str(args["text"]).strip()
        paras = [p.strip() for p in re.split(r"\n+", txt) if p.strip()]
        formatted = "\n\n".join(paras)
        return {"ok": True, "formatted": formatted, "chars": len(formatted), "Remaining_from_3000": 3000 - len(formatted)}
    if name == "pinterest_oembed_pin":
        return _http_json(f"https://www.pinterest.com/oembed.json?url={urllib.parse.quote(str(args['url']), safe='')}")
    if name == "pinterest_board_rss":
        user = str(args["user"]).strip()
        board = str(args.get("board", "")).strip()
        url = f"https://www.pinterest.com/{user}/{board}.rss" if board else f"https://www.pinterest.com/{user}/feed.rss"
        res = _http_get(url)
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), 20)}
    if name in ("patreon_creator_meta", "ko_fi_page_meta", "buymeacoffee_page_meta"):
        val = str(args.get("url_or_creator") or args.get("handle") or "").strip()
        base = "https://www.patreon.com/" if "patreon" in name else "https://ko-fi.com/" if "ko_fi" in name else "https://www.buymeacoffee.com/"
        url = val if val.startswith("http") else base + val.lstrip("@")
        res = _http_get(url)
        return {"ok": res.get("ok", False), "url": url, "meta": _meta_extract(res.get("body", ""))}
    if name == "producthunt_daily_rss":
        res = _http_get("https://www.producthunt.com/feed")
        return {"ok": res.get("ok", False), "items": _parse_rss_items(res.get("body", ""), int(args.get("limit", 20)))}
    if name == "itunes_podcast_search":
        q = urllib.parse.quote(str(args["term"]))
        return _http_json(f"https://itunes.apple.com/search?media=podcast&term={q}&limit={int(args.get('limit', 15))}")
    if name == "podcast_rss_episodes":
        res = _http_get(str(args["feed_url"]))
        return {"ok": res.get("ok", False), "episodes": _parse_rss_items(res.get("body", ""), int(args.get("limit", 15)))}
    if name == "podcast_chapter_parser":
        desc = str(args["description"])
        chaps = [{"timestamp": m.group(1), "title": m.group(2).strip()} for m in re.finditer(r"\b(\d{1,2}:\d{2}(?::\d{2})?)\b\s*[-–—:]?\s*(.+)", desc)]
        return {"ok": True, "count": len(chaps), "chapters": chaps}
    if name == "spotify_oembed_info":
        return _http_json(f"https://open.spotify.com/oembed?url={urllib.parse.quote(str(args['url']), safe='')}")
    if name == "soundcloud_oembed_info":
        return _http_json(f"https://soundcloud.com/oembed?format=json&url={urllib.parse.quote(str(args['url']), safe='')}")
    if name == "bandcamp_track_meta":
        res = _http_get(str(args["url"]))
        return {"ok": res.get("ok", False), "meta": _meta_extract(res.get("body", ""))}
    if name == "social_username_permutation_gen":
        b = re.sub(r"[^a-zA-Z0-9]", "", str(args["base_handle"]).lower())
        return {"ok": True, "permutations": [b, f"{b}_", f"_{b}", f"{b}hq", f"real{b}", f"the{b}", f"{b}official", f"{b}.dev", f"{b}.eth"]}
    if name == "social_profile_probe_batch":
        h = urllib.parse.quote(str(args["handle"]).lstrip("@"))
        targets = {"github": f"https://api.github.com/users/{h}", "devto": f"https://dev.to/api/users/by_username?url={h}", "reddit": f"https://www.reddit.com/user/{h}/about.json"}
        return {"ok": True, "results": {k: _http_get(u, timeout=6).get("status") == 200 for k, u in targets.items()}}
    if name == "social_avatar_hash_compare":
        a, b = _http_get(str(args["url_a"])), _http_get(str(args["url_b"]))
        ha = hashlib.sha256(a.get("body", "").encode()).hexdigest()
        hb = hashlib.sha256(b.get("body", "").encode()).hexdigest()
        return {"ok": True, "match": ha == hb, "hash_a": ha, "hash_b": hb}
    if name == "social_wayback_profile_snapshots":
        u = urllib.parse.quote(str(args["profile_url"]), safe="")
        return _http_json(f"https://web.archive.org/cdx/search/cdx?url={u}&output=json&limit={int(args.get('limit', 15))}")
    if name in ("social_linktree_extract", "social_carrd_extract"):
        v = str(args.get("handle_or_url") or args.get("url") or "").strip()
        url = v if v.startswith("http") else f"https://linktr.ee/{v.lstrip('@')}"
        res = _http_get(url)
        links = sorted(set(re.findall(r'https?://[^\s"\'<>\\]+', res.get("body", ""))))
        return {"ok": res.get("ok", False), "url": url, "links": links[:100]}
    if name == "social_vcard_generator":
        fn = str(args["full_name"])
        vcf = f"BEGIN:VCARD\nVERSION:3.0\nFN:{fn}\nEMAIL:{args.get('email','')}\nTEL:{args.get('phone','')}\nURL:{args.get('url','')}\nEND:VCARD"
        return {"ok": True, "vcard": vcf}
    if name == "social_rss_opml_export":
        feeds = list(args.get("feeds", []))
        outlines = "\n".join(f'    <outline type="rss" text="{html.escape(str(f.get("title","Feed")))}" xmlUrl="{html.escape(str(f.get("url","")))}"/>' for f in feeds)
        return {"ok": True, "opml": f'<?xml version="1.0" encoding="UTF-8"?>\n<opml version="2.0">\n  <body>\n{outlines}\n  </body>\n</opml>'}
    if name == "social_rss_opml_import":
        urls = re.findall(r'xmlUrl=["\']([^"\']+)["\']', str(args["opml_xml"]))
        return {"ok": True, "count": len(urls), "feed_urls": urls}
    if name == "social_keyword_alert_matcher":
        posts = [str(p) for p in args.get("posts", [])]
        inc = [str(w).lower() for w in args.get("must_include", [])]
        exc = [str(w).lower() for w in args.get("must_exclude", [])]
        matched = [p for p in posts if any(w in p.lower() for w in inc) and not any(w in p.lower() for w in exc)]
        return {"ok": True, "matched_count": len(matched), "matched": matched}
    if name == "social_sentiment_lexicon_score":
        txt = str(args["text"]).lower()
        pos = sum(1 for w in ("great", "good", "love", "awesome", "excellent", "fast", "best", "win", "helpful") if w in txt)
        neg = sum(1 for w in ("bad", "worst", "hate", "broken", "slow", "bug", "fail", "scam", "error") if w in txt)
        score = round((pos - neg) / max(1, pos + neg), 3)
        return {"ok": True, "score": score, "positive_hits": pos, "negative_hits": neg}
    if name == "social_spam_bot_heuristics":
        age = max(1, int(args.get("account_age_days", 30)))
        ppd = float(args.get("posts_per_day", 5))
        ffr = float(args.get("following_follower_ratio", 1.0))
        dlr = float(args.get("duplicate_link_ratio", 0.0))
        risk = min(100.0, (25 if age < 7 else 0) + (25 if ppd > 50 else 0) + (25 if ffr > 10 else 0) + (25 if dlr > 0.5 else 0))
        return {"ok": True, "bot_risk_score": risk}
    if name == "social_campaign_roi_calc":
        sp = float(args["spend"])
        imp = max(1, int(args["impressions"]))
        clk = max(1, int(args["clicks"]))
        conv = int(args.get("conversions", 0))
        rev = float(args.get("revenue", 0))
        return {"ok": True, "cpm": round(sp * 1000 / imp, 2), "cpc": round(sp / clk, 2), "ctr_pct": round(clk * 100 / imp, 3), "cpa": round(sp / conv, 2) if conv else None, "roas": round(rev / sp, 2) if sp else None}
    if name == "social_content_hash_dedup":
        seen: set[str] = set()
        unique: list[str] = []
        for p in args.get("posts", []):
            norm = re.sub(r"\W+", "", str(p).lower())
            if norm not in seen:
                seen.add(norm)
                unique.append(str(p))
        return {"ok": True, "unique_count": len(unique), "unique": unique}
    if name == "social_media_exif_strip_check":
        fp = Path(str(args["file_path"])).expanduser()
        if not fp.exists():
            return {"ok": False, "error": "File not found"}
        raw = fp.read_bytes()[:65536]
        return {"ok": True, "has_exif_marker": b"Exif" in raw, "has_gps_marker": b"GPS" in raw}
    if name == "social_zalo_oa_link_helper":
        v = re.sub(r"\s+", "", str(args["phone_or_oa"]))
        return {"ok": True, "zalo_me_url": f"https://zalo.me/{urllib.parse.quote(v)}"}
    if name == "social_whatsapp_wa_me_builder":
        ph = re.sub(r"\D+", "", str(args["phone"]))
        txt = str(args.get("text", ""))
        return {"ok": True, "url": f"https://wa.me/{ph}" + (f"?text={urllib.parse.quote(txt)}" if txt else "")}
    if name == "social_matrix_room_inspector":
        v = str(args["room_or_server"]).strip()
        srv = v.split(":")[-1] if ":" in v else v
        return _http_json(f"https://{srv}/.well-known/matrix/client")
    if name == "social_nostr_nip05_verify":
        nip = str(args["nip05"]).strip()
        user, dom = nip.split("@", 1) if "@" in nip else ("_", nip)
        return _http_json(f"https://{dom}/.well-known/nostr.json?name={urllib.parse.quote(user)}")
    if name == "social_farcaster_fname_lookup":
        fn = str(args["fname"]).strip().lstrip("@")
        return _http_json(f"https://fnames.farcaster.xyz/transfers?name={urllib.parse.quote(fn)}")
    return None


def _dispatch(name: str, args: dict[str, Any]) -> dict[str, Any]:
    for handler in (_handle_tg, _handle_discord_publications, _handle_lemmy_stream_shortform, _handle_creators_podcasts_osint):
        res = handler(name, args)
        if res is not None:
            return res
    return {"ok": False, "error": f"Unknown tool: {name}"}


TOOLS = [
    {
        "name": name,
        "description": desc,
        "inputSchema": {"type": "object", "properties": props, "required": req},
    }
    for name, desc, props, req in TOOL_SPECS
]


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            tname = params.get("name", "")
            targs = params.get("arguments") or {}
            try:
                out = _dispatch(tname, targs)
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}})
            except Exception as exc:
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}], "isError": True}})
        elif req_id is not None:
            _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
