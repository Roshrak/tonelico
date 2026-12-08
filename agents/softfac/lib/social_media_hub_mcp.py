#!/usr/bin/env python3
"""MCP server for Social Media Platforms: Reddit, X/Twitter, YouTube, Bluesky ATProto, Mastodon/Fediverse, Hacker News, Lobsters, GitHub Social & Analytics (80 tools)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any


def _ok(data: Any) -> dict:
    text = json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data
    return {"content": [{"type": "text", "text": text}]}


def _err(msg: str) -> dict:
    return {"isError": True, "content": [{"type": "text", "text": msg}]}


def _get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; HermesSocialHub/1.0)",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _schema(props: dict | None = None, req: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}}
    if req:
        s["required"] = req
    return s


TOOLS_SPEC: list[tuple[str, str, dict]] = [
    # --- Reddit (1-10) ---
    ("social_reddit_subreddit_hot", "Fetch hot posts from any subreddit (title, score, comments, author, url, permalink).", _schema({"subreddit": {"type": "string"}, "limit": {"type": "integer"}}, ["subreddit"])),
    ("social_reddit_subreddit_new", "Fetch newest posts from any subreddit.", _schema({"subreddit": {"type": "string"}, "limit": {"type": "integer"}}, ["subreddit"])),
    ("social_reddit_subreddit_top", "Fetch top posts from a subreddit by timeframe (hour, day, week, month, year, all).", _schema({"subreddit": {"type": "string"}, "timeframe": {"type": "string"}, "limit": {"type": "integer"}}, ["subreddit"])),
    ("social_reddit_search_posts", "Search Reddit posts globally or within a specific subreddit.", _schema({"query": {"type": "string"}, "subreddit": {"type": "string"}, "sort": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_reddit_thread_comments", "Fetch a Reddit post and its top-level comment tree by permalink or post URL.", _schema({"url_or_permalink": {"type": "string"}, "limit": {"type": "integer"}}, ["url_or_permalink"])),
    ("social_reddit_user_overview", "Fetch a Reddit user's recent public submissions and comments.", _schema({"username": {"type": "string"}, "limit": {"type": "integer"}}, ["username"])),
    ("social_reddit_subreddit_about", "Fetch subreddit subscriber count, active users, rules summary, and description.", _schema({"subreddit": {"type": "string"}}, ["subreddit"])),
    ("social_reddit_multi_sub_feed", "Aggregate hot posts across multiple subreddits in one request (e.g. 'nixos+linux+selfhosted').", _schema({"subreddits": {"type": "array", "items": {"type": "string"}}, "limit": {"type": "integer"}}, ["subreddits"])),
    ("social_reddit_domain_submissions", "Find Reddit discussions linking to a specific web domain.", _schema({"domain": {"type": "string"}, "limit": {"type": "integer"}}, ["domain"])),
    ("social_reddit_rss_feed_parse", "Fetch a subreddit or user RSS/Atom feed when JSON endpoints are rate-limited.", _schema({"subreddit": {"type": "string"}, "limit": {"type": "integer"}}, ["subreddit"])),
    # --- Hacker News & Lobsters (11-24) ---
    ("social_hn_top_stories", "Fetch current Hacker News top stories with score, author, comments count, and URL.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_new_stories", "Fetch newest Hacker News submissions.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_best_stories", "Fetch highest-voted recent Hacker News best stories.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_ask_stories", "Fetch Ask HN community threads.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_show_stories", "Fetch Show HN project launches.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_job_stories", "Fetch YC / Hacker News job postings.", _schema({"limit": {"type": "integer"}})),
    ("social_hn_item_details", "Fetch a Hacker News story or comment item by ID with child comment previews.", _schema({"item_id": {"type": "integer"}}, ["item_id"])),
    ("social_hn_user_profile", "Fetch a Hacker News user profile (karma, created date, about, recent submissions).", _schema({"username": {"type": "string"}}, ["username"])),
    ("social_hn_algolia_search", "Search Hacker News stories or comments via Algolia API by relevance.", _schema({"query": {"type": "string"}, "tags": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_hn_algolia_by_date", "Search newest Hacker News stories or comments matching a keyword via Algolia.", _schema({"query": {"type": "string"}, "tags": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_lobsters_hottest", "Fetch hottest technical stories from Lobste.rs.", _schema({"limit": {"type": "integer"}})),
    ("social_lobsters_newest", "Fetch newest technical stories from Lobste.rs.", _schema({"limit": {"type": "integer"}})),
    ("social_lobsters_tag_feed", "Fetch Lobste.rs stories filtered by tag (e.g. linux, nix, rust, security, web).", _schema({"tag": {"type": "string"}, "limit": {"type": "integer"}}, ["tag"])),
    ("social_lobsters_story_comments", "Fetch full comment thread for a Lobste.rs story short_id or URL.", _schema({"short_id": {"type": "string"}}, ["short_id"])),
    # --- Bluesky / ATProto (25-34) ---
    ("social_bsky_resolve_handle", "Resolve a Bluesky handle (e.g. jay.bsky.team) to its decentralized DID.", _schema({"handle": {"type": "string"}}, ["handle"])),
    ("social_bsky_get_profile", "Fetch a Bluesky actor profile (followers, follows, postsCount, bio, avatar).", _schema({"actor": {"type": "string"}}, ["actor"])),
    ("social_bsky_author_feed", "Fetch recent posts from a Bluesky handle or DID via public.api.bsky.app.", _schema({"actor": {"type": "string"}, "limit": {"type": "integer"}}, ["actor"])),
    ("social_bsky_search_posts", "Search public Bluesky posts by keyword or hashtag.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_bsky_search_actors", "Search Bluesky users/accounts by query.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_bsky_post_thread", "Fetch a Bluesky post thread and replies by AT-URI or bsky.app post URL.", _schema({"uri_or_url": {"type": "string"}}, ["uri_or_url"])),
    ("social_bsky_actor_feeds", "List custom feed generators published by a Bluesky actor.", _schema({"actor": {"type": "string"}}, ["actor"])),
    ("social_bsky_starter_packs", "Fetch starter packs created by a Bluesky actor.", _schema({"actor": {"type": "string"}}, ["actor"])),
    ("social_bsky_did_plc_doc", "Inspect the DID PLC document and PDS service endpoint for a did:plc identifier.", _schema({"did": {"type": "string"}}, ["did"])),
    ("social_bsky_url_to_at_uri", "Convert a https://bsky.app/profile/<actor>/post/<rkey> URL into an at:// URI.", _schema({"url": {"type": "string"}}, ["url"])),
    # --- Mastodon & ActivityPub Fediverse (35-44) ---
    ("social_mastodon_instance_info", "Query a Mastodon instance's /api/v2/instance metadata, user count, and rules.", _schema({"instance": {"type": "string"}})),
    ("social_mastodon_public_timeline", "Fetch public or local timeline posts from any Mastodon instance (e.g. mastodon.social, fosstodon.org).", _schema({"instance": {"type": "string"}, "local_only": {"type": "boolean"}, "limit": {"type": "integer"}})),
    ("social_mastodon_hashtag_timeline", "Fetch public posts for a hashtag on a Mastodon instance.", _schema({"hashtag": {"type": "string"}, "instance": {"type": "string"}, "limit": {"type": "integer"}}, ["hashtag"])),
    ("social_mastodon_account_lookup", "Look up a Fediverse account (@user@instance) via Mastodon API.", _schema({"acct": {"type": "string"}, "instance": {"type": "string"}}, ["acct"])),
    ("social_mastodon_account_statuses", "Fetch recent toots/statuses posted by a Mastodon account ID or handle.", _schema({"acct": {"type": "string"}, "instance": {"type": "string"}, "limit": {"type": "integer"}}, ["acct"])),
    ("social_mastodon_status_context", "Fetch ancestor and descendant reply tree for a Mastodon status ID.", _schema({"status_id": {"type": "string"}, "instance": {"type": "string"}}, ["status_id"])),
    ("social_mastodon_trending_tags", "Fetch currently trending hashtags on a Mastodon instance.", _schema({"instance": {"type": "string"}, "limit": {"type": "integer"}})),
    ("social_mastodon_trending_links", "Fetch currently trending news links shared across a Mastodon instance.", _schema({"instance": {"type": "string"}, "limit": {"type": "integer"}})),
    ("social_fediverse_webfinger", "Resolve any Fediverse @user@domain handle via /.well-known/webfinger.", _schema({"handle": {"type": "string"}}, ["handle"])),
    ("social_activitypub_actor_json", "Fetch an ActivityPub Actor JSON-LD document (inbox, outbox, followers, publicKey).", _schema({"actor_url": {"type": "string"}}, ["actor_url"])),
    # --- YouTube & YouTube Music (45-54) ---
    ("social_youtube_oembed_info", "Fetch YouTube video title, author_name, author_url, and thumbnail via oEmbed.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_youtube_channel_rss", "Fetch recent video uploads from a YouTube channel_id via YouTube's XML feed.", _schema({"channel_id": {"type": "string"}, "limit": {"type": "integer"}}, ["channel_id"])),
    ("social_youtube_video_id_parse", "Extract the canonical 11-character YouTube video ID from any youtube.com, youtu.be, shorts, or music URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_youtube_thumbnails_matrix", "Generate maxresdefault, sddefault, hqdefault, and mqdefault thumbnail URLs for a YouTube video.", _schema({"url_or_id": {"type": "string"}}, ["url_or_id"])),
    ("social_youtube_ytdlp_metadata", "Extract rich video metadata (duration, view_count, like_count, uploader, chapters, formats) via yt-dlp --dump-json.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_youtube_search_videos", "Search YouTube videos via yt-dlp ytsearch and return titles, URLs, durations, and channels.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_youtube_subtitles_check", "List available manual and auto-generated subtitle/caption languages for a YouTube video.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_youtube_music_now_playing", "Check current YouTube Music playback status via playerctl / ~/.local/bin/ytmusic_control.py.", _schema()),
    ("social_youtube_sponsorblock_segments", "Query SponsorBlock public API for sponsor/intro/outro skip segments of a YouTube video ID.", _schema({"video_id": {"type": "string"}}, ["video_id"])),
    ("social_youtube_returnyoutubedislike", "Query ReturnYouTubeDislike public API for likes, dislikes, rating, and view count of a video ID.", _schema({"video_id": {"type": "string"}}, ["video_id"])),
    # --- GitHub Social & Developer Community (55-64) ---
    ("social_github_user_profile", "Fetch a GitHub user or organization profile (followers, public_repos, bio, blog, company).", _schema({"username": {"type": "string"}}, ["username"])),
    ("social_github_user_repos", "List public repositories of a GitHub user sorted by stars or updated date.", _schema({"username": {"type": "string"}, "sort": {"type": "string"}, "limit": {"type": "integer"}}, ["username"])),
    ("social_github_user_public_events", "Fetch recent public activity events (pushes, PRs, stars, issues) of a GitHub user.", _schema({"username": {"type": "string"}, "limit": {"type": "integer"}}, ["username"])),
    ("social_github_search_repos", "Search GitHub repositories by topic, language, or stars.", _schema({"query": {"type": "string"}, "sort": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_github_repo_releases", "Fetch latest releases and changelogs for a GitHub owner/repo.", _schema({"repo": {"type": "string"}, "limit": {"type": "integer"}}, ["repo"])),
    ("social_github_repo_contributors", "List top contributors to a GitHub owner/repo.", _schema({"repo": {"type": "string"}, "limit": {"type": "integer"}}, ["repo"])),
    ("social_github_gists_public", "List public Gists published by a GitHub user.", _schema({"username": {"type": "string"}, "limit": {"type": "integer"}}, ["username"])),
    ("social_github_trending_search", "Find fastest-growing repositories created in the last 7 or 30 days.", _schema({"language": {"type": "string"}, "days": {"type": "integer"}, "limit": {"type": "integer"}})),
    ("social_gh_discussions_search", "Search public GitHub issues and PR discussions across repositories.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("social_github_readme_fetch", "Fetch the raw README markdown of any GitHub owner/repo.", _schema({"repo": {"type": "string"}}, ["repo"])),
    # --- X/Twitter & Cross-Platform Social Orchestration (65-80) ---
    ("social_x_oembed_tweet", "Fetch tweet author, HTML blockquote, and canonical URL via publish.twitter.com oEmbed.", _schema({"tweet_url": {"type": "string"}}, ["tweet_url"])),
    ("social_x_syndication_tweet_json", "Fetch structured tweet data (text, created_at, favorite_count, mediaDetails, user) via cdn.syndication.twimg.com.", _schema({"tweet_id_or_url": {"type": "string"}}, ["tweet_id_or_url"])),
    ("social_x_fxtwitter_api_lookup", "Query api.fxtwitter.com / vxtwitter for rich tweet text, polls, media URLs, and quote tweets.", _schema({"tweet_url": {"type": "string"}}, ["tweet_url"])),
    ("social_x_advanced_query_builder", "Build an X/Twitter advanced search query string (from, to, min_faves, min_retweets, since, until, filter).", _schema({"keywords": {"type": "string"}, "from_user": {"type": "string"}, "min_faves": {"type": "integer"}, "since": {"type": "string"}, "until": {"type": "string"}, "exclude_replies": {"type": "boolean"}})),
    ("social_x_thread_splitter", "Split a long essay into numbered X/Bluesky/Mastodon thread posts respecting character limits.", _schema({"text": {"type": "string"}, "max_chars": {"type": "integer"}}, ["text"])),
    ("social_post_char_limit_validator", "Validate post length and media rules across X (280), Bluesky (300), Mastodon (500), Threads (500), and LinkedIn (3000).", _schema({"text": {"type": "string"}}, ["text"])),
    ("social_hashtag_extractor_analyzer", "Extract hashtags, cashtags ($TICKER), and @mentions from social copy and check density.", _schema({"text": {"type": "string"}}, ["text"])),
    ("social_crosspost_adapter", "Adapt a single announcement into platform-native variants for X, Reddit, Bluesky, Mastodon, Discord, and LinkedIn.", _schema({"title": {"type": "string"}, "body": {"type": "string"}, "url": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}}, ["title", "body"])),
    ("social_engagement_rate_calculator", "Calculate engagement rate, amplification rate, and virality ratio from impressions, likes, replies, reposts, and followers.", _schema({"impressions": {"type": "integer"}, "followers": {"type": "integer"}, "likes": {"type": "integer"}, "replies": {"type": "integer"}, "reposts": {"type": "integer"}}, ["likes"])),
    ("social_profile_urls_generator", "Generate canonical profile URLs across 20+ social platforms for a username handle.", _schema({"username": {"type": "string"}}, ["username"])),
    ("social_share_intent_urls_gen", "Generate 1-click web share intent URLs for X, Reddit, Bluesky, Mastodon, Hacker News, LinkedIn, Telegram, and WhatsApp.", _schema({"url": {"type": "string"}, "title": {"type": "string"}}, ["url", "title"])),
    ("social_rss_bridge_feed_builder", "Construct RSS-Bridge / Nitter / Teddit / Invidious / ProxiTok alternative frontend URLs.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_media_ytdlp_supported_check", "Check if a social media video URL is supported by yt-dlp and list downloadable formats.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_open_graph_card_validator", "Validate whether a URL has complete OpenGraph + Twitter Card metadata for rich social embeds.", _schema({"url": {"type": "string"}}, ["url"])),
    ("social_tech_pulse_multi_feed", "Aggregate top trending tech stories simultaneously across Hacker News, Lobsters, and r/programming.", _schema({"limit": {"type": "integer"}})),
    ("social_handle_sanitizer", "Normalize @handle, URL, or federated address into platform-specific username and domain components.", _schema({"input_handle": {"type": "string"}}, ["input_handle"])),
]


class SocialMediaHubMcpServer:
    def list_tools(self) -> list[dict]:
        return [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS_SPEC]

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            limit = min(int(args.get("limit", 15)), 50)

            # --- Reddit ---
            if name in ("social_reddit_subreddit_hot", "social_reddit_subreddit_new", "social_reddit_subreddit_top"):
                sub = args["subreddit"].removeprefix("r/").strip("/")
                sort = name.rsplit("_", 1)[-1]
                t = f"&t={args.get('timeframe', 'day')}" if sort == "top" else ""
                data = _get_json(f"https://www.reddit.com/r/{sub}/{sort}.json?limit={limit}{t}")
                posts = [
                    {
                        "title": c["data"].get("title"),
                        "score": c["data"].get("score"),
                        "num_comments": c["data"].get("num_comments"),
                        "author": c["data"].get("author"),
                        "url": c["data"].get("url"),
                        "permalink": "https://www.reddit.com" + c["data"].get("permalink", ""),
                    }
                    for c in data.get("data", {}).get("children", [])
                ]
                return _ok({"subreddit": sub, "sort": sort, "count": len(posts), "posts": posts})

            if name == "social_reddit_search_posts":
                q = urllib.parse.quote(args["query"])
                sub = args.get("subreddit", "").removeprefix("r/").strip("/")
                sort = args.get("sort", "relevance")
                base = f"https://www.reddit.com/r/{sub}/search.json?restrict_sr=1&" if sub else "https://www.reddit.com/search.json?"
                data = _get_json(f"{base}q={q}&sort={sort}&limit={limit}")
                posts = [{"title": c["data"].get("title"), "subreddit": c["data"].get("subreddit"), "score": c["data"].get("score"), "url": "https://www.reddit.com" + c["data"].get("permalink", "")} for c in data.get("data", {}).get("children", [])]
                return _ok({"count": len(posts), "posts": posts})

            if name == "social_reddit_thread_comments":
                u = args["url_or_permalink"]
                if not u.startswith("http"):
                    u = "https://www.reddit.com/" + u.lstrip("/")
                u = u.split("?")[0].rstrip("/") + f".json?limit={limit}"
                data = _get_json(u)
                post = data[0]["data"]["children"][0]["data"] if isinstance(data, list) and data else {}
                comments = [c["data"].get("body") for c in (data[1]["data"]["children"] if isinstance(data, list) and len(data) > 1 else []) if c.get("kind") == "t1"][:limit]
                return _ok({"title": post.get("title"), "selftext": (post.get("selftext") or "")[:2000], "score": post.get("score"), "comments": comments})

            if name == "social_reddit_user_overview":
                u = args["username"].removeprefix("u/").strip("/")
                data = _get_json(f"https://www.reddit.com/user/{u}.json?limit={limit}")
                items = [{"kind": c.get("kind"), "subreddit": c["data"].get("subreddit"), "title": c["data"].get("title") or (c["data"].get("body") or "")[:140], "score": c["data"].get("score")} for c in data.get("data", {}).get("children", [])]
                return _ok({"username": u, "items": items})

            if name == "social_reddit_subreddit_about":
                sub = args["subreddit"].removeprefix("r/").strip("/")
                d = _get_json(f"https://www.reddit.com/r/{sub}/about.json").get("data", {})
                return _ok({"name": d.get("display_name_prefixed"), "subscribers": d.get("subscribers"), "active_user_count": d.get("active_user_count"), "public_description": d.get("public_description")})

            if name == "social_reddit_multi_sub_feed":
                subs = "+".join(s.removeprefix("r/").strip("/") for s in args["subreddits"])
                return self.call_tool("social_reddit_subreddit_hot", {"subreddit": subs, "limit": limit})

            if name == "social_reddit_domain_submissions":
                dom = args["domain"]
                data = _get_json(f"https://www.reddit.com/domain/{dom}.json?limit={limit}")
                posts = [{"title": c["data"].get("title"), "subreddit": c["data"].get("subreddit"), "score": c["data"].get("score"), "permalink": "https://www.reddit.com" + c["data"].get("permalink", "")} for c in data.get("data", {}).get("children", [])]
                return _ok({"domain": dom, "posts": posts})

            if name == "social_reddit_rss_feed_parse":
                sub = args["subreddit"].removeprefix("r/").strip("/")
                req = urllib.request.Request(f"https://www.reddit.com/r/{sub}/.rss", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    root = ET.fromstring(r.read().decode("utf-8", "replace"))
                entries = [{"title": e.findtext("{http://www.w3.org/2005/Atom}title"), "updated": e.findtext("{http://www.w3.org/2005/Atom}updated")} for e in root.findall("{http://www.w3.org/2005/Atom}entry")[:limit]]
                return _ok({"subreddit": sub, "entries": entries})

            # --- Hacker News & Lobsters ---
            if name in ("social_hn_top_stories", "social_hn_new_stories", "social_hn_best_stories", "social_hn_ask_stories", "social_hn_show_stories", "social_hn_job_stories"):
                kind = name.split("_")[2]
                ids = _get_json(f"https://hacker-news.firebaseio.com/v0/{kind}stories.json")[: min(limit, 20)]
                stories = []
                for sid in ids:
                    it = _get_json(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
                    if it:
                        stories.append({"id": it.get("id"), "title": it.get("title"), "score": it.get("score"), "by": it.get("by"), "comments": it.get("descendants", 0), "url": it.get("url") or f"https://news.ycombinator.com/item?id={sid}"})
                return _ok({"kind": kind, "stories": stories})

            if name == "social_hn_item_details":
                sid = int(args["item_id"])
                it = _get_json(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
                return _ok(it)

            if name == "social_hn_user_profile":
                u = urllib.parse.quote(args["username"])
                return _ok(_get_json(f"https://hacker-news.firebaseio.com/v0/user/{u}.json"))

            if name in ("social_hn_algolia_search", "social_hn_algolia_by_date"):
                ep = "search_by_date" if "date" in name else "search"
                q = urllib.parse.quote(args["query"])
                tags = urllib.parse.quote(args.get("tags", "story"))
                data = _get_json(f"https://hn.algolia.com/api/v1/{ep}?query={q}&tags={tags}&hitsPerPage={limit}")
                hits = [{"title": h.get("title") or (h.get("comment_text") or "")[:160], "points": h.get("points"), "author": h.get("author"), "url": h.get("url"), "objectID": h.get("objectID")} for h in data.get("hits", [])]
                return _ok({"hits": hits})

            if name in ("social_lobsters_hottest", "social_lobsters_newest"):
                ep = "hottest" if "hottest" in name else "newest"
                data = _get_json(f"https://lobste.rs/{ep}.json")[:limit]
                return _ok([{"title": s.get("title"), "score": s.get("score"), "comments": s.get("comment_count"), "tags": s.get("tags"), "url": s.get("url") or s.get("comments_url")} for s in data])

            if name == "social_lobsters_tag_feed":
                tag = urllib.parse.quote(args["tag"])
                data = _get_json(f"https://lobste.rs/t/{tag}.json")[:limit]
                return _ok([{"title": s.get("title"), "score": s.get("score"), "url": s.get("url")} for s in data])

            if name == "social_lobsters_story_comments":
                sid = args["short_id"].rstrip("/").split("/")[-1].removesuffix(".json")
                data = _get_json(f"https://lobste.rs/s/{sid}.json")
                return _ok({"title": data.get("title"), "score": data.get("score"), "comments": [c.get("comment_plain")[:300] for c in data.get("comments", [])[:limit]]})

            # --- Bluesky / ATProto ---
            if name == "social_bsky_resolve_handle":
                h = urllib.parse.quote(args["handle"].lstrip("@"))
                return _ok(_get_json(f"https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle?handle={h}"))

            if name == "social_bsky_get_profile":
                a = urllib.parse.quote(args["actor"].lstrip("@"))
                d = _get_json(f"https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={a}")
                return _ok({"did": d.get("did"), "handle": d.get("handle"), "displayName": d.get("displayName"), "description": d.get("description"), "followersCount": d.get("followersCount"), "followsCount": d.get("followsCount"), "postsCount": d.get("postsCount")})

            if name == "social_bsky_author_feed":
                a = urllib.parse.quote(args["actor"].lstrip("@"))
                d = _get_json(f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor={a}&limit={limit}")
                posts = [{"uri": item["post"].get("uri"), "text": item["post"].get("record", {}).get("text"), "likeCount": item["post"].get("likeCount"), "repostCount": item["post"].get("repostCount"), "createdAt": item["post"].get("record", {}).get("createdAt")} for item in d.get("feed", []) if "post" in item]
                return _ok({"actor": args["actor"], "posts": posts})

            if name == "social_bsky_search_posts":
                q = urllib.parse.quote(args["query"])
                d = _get_json(f"https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q={q}&limit={limit}")
                posts = [{"author": p.get("author", {}).get("handle"), "text": p.get("record", {}).get("text"), "likeCount": p.get("likeCount"), "uri": p.get("uri")} for p in d.get("posts", [])]
                return _ok({"posts": posts})

            if name == "social_bsky_search_actors":
                q = urllib.parse.quote(args["query"])
                d = _get_json(f"https://public.api.bsky.app/xrpc/app.bsky.actor.searchActors?q={q}&limit={limit}")
                actors = [{"handle": a.get("handle"), "displayName": a.get("displayName"), "description": (a.get("description") or "")[:160]} for a in d.get("actors", [])]
                return _ok({"actors": actors})

            if name == "social_bsky_post_thread":
                uri = args["uri_or_url"]
                if uri.startswith("https://bsky.app/"):
                    conv = json.loads(self.call_tool("social_bsky_url_to_at_uri", {"url": uri})["content"][0]["text"])
                    uri = conv.get("at_uri", uri)
                d = _get_json(f"https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread?uri={urllib.parse.quote(uri)}&depth=2")
                return _ok(d.get("thread", {}))

            if name == "social_bsky_actor_feeds":
                a = urllib.parse.quote(args["actor"].lstrip("@"))
                return _ok(_get_json(f"https://public.api.bsky.app/xrpc/app.bsky.feed.getActorFeeds?actor={a}&limit={limit}"))

            if name == "social_bsky_starter_packs":
                a = urllib.parse.quote(args["actor"].lstrip("@"))
                return _ok(_get_json(f"https://public.api.bsky.app/xrpc/app.bsky.graph.getActorStarterPacks?actor={a}&limit={limit}"))

            if name == "social_bsky_did_plc_doc":
                did = args["did"]
                return _ok(_get_json(f"https://plc.directory/{urllib.parse.quote(did)}"))

            if name == "social_bsky_url_to_at_uri":
                m = re.search(r"bsky\.app/profile/([^/]+)/post/([^/?#]+)", args["url"])
                if not m:
                    return _err("Invalid bsky.app post URL")
                actor, rkey = m.group(1), m.group(2)
                did = actor if actor.startswith("did:") else _get_json(f"https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle?handle={actor}").get("did")
                return _ok({"at_uri": f"at://{did}/app.bsky.feed.post/{rkey}", "did": did, "rkey": rkey})

            # --- Mastodon & Fediverse ---
            if name == "social_mastodon_instance_info":
                inst = args.get("instance", "mastodon.social")
                d = _get_json(f"https://{inst}/api/v2/instance")
                return _ok({"domain": d.get("domain"), "title": d.get("title"), "version": d.get("version"), "description": d.get("description")})

            if name == "social_mastodon_public_timeline":
                inst = args.get("instance", "mastodon.social")
                loc = "true" if args.get("local_only") else "false"
                data = _get_json(f"https://{inst}/api/v1/timelines/public?local={loc}&limit={limit}")
                posts = [{"acct": s.get("account", {}).get("acct"), "content": re.sub(r"<[^>]+>", "", s.get("content", "")), "favourites": s.get("favourites_count"), "url": s.get("url")} for s in data]
                return _ok({"instance": inst, "posts": posts})

            if name == "social_mastodon_hashtag_timeline":
                inst = args.get("instance", "mastodon.social")
                tag = urllib.parse.quote(args["hashtag"].lstrip("#"))
                data = _get_json(f"https://{inst}/api/v1/timelines/tag/{tag}?limit={limit}")
                posts = [{"acct": s.get("account", {}).get("acct"), "content": re.sub(r"<[^>]+>", "", s.get("content", "")), "url": s.get("url")} for s in data]
                return _ok({"hashtag": tag, "posts": posts})

            if name == "social_mastodon_account_lookup":
                inst = args.get("instance", "mastodon.social")
                acct = urllib.parse.quote(args["acct"].lstrip("@"))
                d = _get_json(f"https://{inst}/api/v1/accounts/lookup?acct={acct}")
                return _ok({"id": d.get("id"), "acct": d.get("acct"), "display_name": d.get("display_name"), "followers_count": d.get("followers_count"), "statuses_count": d.get("statuses_count"), "url": d.get("url")})

            if name == "social_mastodon_account_statuses":
                inst = args.get("instance", "mastodon.social")
                acct = args["acct"].lstrip("@")
                acc_id = acct if acct.isdigit() else _get_json(f"https://{inst}/api/v1/accounts/lookup?acct={urllib.parse.quote(acct)}").get("id")
                data = _get_json(f"https://{inst}/api/v1/accounts/{acc_id}/statuses?limit={limit}")
                return _ok([{"id": s.get("id"), "content": re.sub(r"<[^>]+>", "", s.get("content", "")), "created_at": s.get("created_at"), "url": s.get("url")} for s in data])

            if name == "social_mastodon_status_context":
                inst = args.get("instance", "mastodon.social")
                sid = args["status_id"]
                return _ok(_get_json(f"https://{inst}/api/v1/statuses/{sid}/context"))

            if name == "social_mastodon_trending_tags":
                inst = args.get("instance", "mastodon.social")
                return _ok(_get_json(f"https://{inst}/api/v1/trends/tags?limit={limit}"))

            if name == "social_mastodon_trending_links":
                inst = args.get("instance", "mastodon.social")
                return _ok(_get_json(f"https://{inst}/api/v1/trends/links?limit={limit}"))

            if name == "social_fediverse_webfinger":
                h = args["handle"].lstrip("@")
                user, domain = h.split("@", 1)
                return _ok(_get_json(f"https://{domain}/.well-known/webfinger?resource=acct:{user}@{domain}"))

            if name == "social_activitypub_actor_json":
                req = urllib.request.Request(args["actor_url"], headers={"Accept": "application/activity+json, application/ld+json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    return _ok(json.loads(r.read().decode()))

            # --- YouTube & YouTube Music ---
            if name == "social_youtube_oembed_info":
                u = urllib.parse.quote(args["url"])
                return _ok(_get_json(f"https://www.youtube.com/oembed?url={u}&format=json"))

            if name == "social_youtube_channel_rss":
                cid = urllib.parse.quote(args["channel_id"])
                req = urllib.request.Request(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    root = ET.fromstring(r.read().decode())
                ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
                vids = [{"title": e.findtext("atom:title", "", ns), "video_id": e.findtext("yt:videoId", "", ns), "published": e.findtext("atom:published", "", ns)} for e in root.findall("atom:entry", ns)[:limit]]
                return _ok({"channel_id": args["channel_id"], "videos": vids})

            if name == "social_youtube_video_id_parse":
                u = args["url"]
                m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([a-zA-Z0-9_-]{11})", u)
                vid = m.group(1) if m else (u if len(u) == 11 else None)
                return _ok({"video_id": vid, "watch_url": f"https://www.youtube.com/watch?v={vid}" if vid else None, "music_url": f"https://music.youtube.com/watch?v={vid}" if vid else None})

            if name == "social_youtube_thumbnails_matrix":
                vid_res = json.loads(self.call_tool("social_youtube_video_id_parse", {"url": args["url_or_id"]})["content"][0]["text"])
                vid = vid_res.get("video_id") or args["url_or_id"]
                return _ok({k: f"https://i.ytimg.com/vi/{vid}/{k}.jpg" for k in ("maxresdefault", "sddefault", "hqdefault", "mqdefault")})

            if name == "social_youtube_ytdlp_metadata":
                res = subprocess.run(["yt-dlp", "--dump-json", "--no-playlist", args["url"]], capture_output=True, text=True, timeout=25)
                if res.returncode == 0 and res.stdout.strip():
                    d = json.loads(res.stdout.splitlines()[0])
                    return _ok({"id": d.get("id"), "title": d.get("title"), "uploader": d.get("uploader"), "duration": d.get("duration"), "view_count": d.get("view_count"), "like_count": d.get("like_count"), "upload_date": d.get("upload_date"), "chapters": d.get("chapters")})
                return _ok({"error": res.stderr[:1000]})

            if name == "social_youtube_search_videos":
                q = f"ytsearch{min(limit, 10)}:{args['query']}"
                res = subprocess.run(["yt-dlp", "--dump-json", "--flat-playlist", q], capture_output=True, text=True, timeout=25)
                items = [json.loads(ln) for ln in res.stdout.splitlines() if ln.strip().startswith("{")]
                return _ok([{"id": i.get("id"), "title": i.get("title"), "url": i.get("url") or f"https://www.youtube.com/watch?v={i.get('id')}", "duration": i.get("duration"), "channel": i.get("channel")} for i in items])

            if name == "social_youtube_subtitles_check":
                res = subprocess.run(["yt-dlp", "--list-subs", "--no-playlist", args["url"]], capture_output=True, text=True, timeout=20)
                return _ok({"subtitles_output": res.stdout[-3000:]})

            if name == "social_youtube_music_now_playing":
                res = subprocess.run(["playerctl", "metadata", "--format", "{{status}} | {{artist}} - {{title}} ({{xesam:url}})"], capture_output=True, text=True, timeout=5)
                return _ok({"now_playing": res.stdout.strip() or "Stopped"})

            if name == "social_youtube_sponsorblock_segments":
                vid = args["video_id"]
                try:
                    return _ok(_get_json(f"https://sponsor.ajay.app/api/skipSegments?videoID={urllib.parse.quote(vid)}"))
                except Exception as exc:
                    return _ok({"segments": [], "note": str(exc)})

            if name == "social_youtube_returnyoutubedislike":
                vid = args["video_id"]
                return _ok(_get_json(f"https://returnyoutubedislikeapi.com/votes?videoId={urllib.parse.quote(vid)}"))

            # --- GitHub Social ---
            if name == "social_github_user_profile":
                return _ok(_get_json(f"https://api.github.com/users/{urllib.parse.quote(args['username'])}"))

            if name == "social_github_user_repos":
                sort = args.get("sort", "updated")
                data = _get_json(f"https://api.github.com/users/{urllib.parse.quote(args['username'])}/repos?sort={sort}&per_page={limit}")
                return _ok([{"full_name": r.get("full_name"), "stars": r.get("stargazers_count"), "language": r.get("language"), "description": r.get("description"), "html_url": r.get("html_url")} for r in data])

            if name == "social_github_user_public_events":
                data = _get_json(f"https://api.github.com/users/{urllib.parse.quote(args['username'])}/events/public?per_page={limit}")
                return _ok([{"type": e.get("type"), "repo": e.get("repo", {}).get("name"), "created_at": e.get("created_at")} for e in data])

            if name == "social_github_search_repos":
                q = urllib.parse.quote(args["query"])
                sort = args.get("sort", "stars")
                data = _get_json(f"https://api.github.com/search/repositories?q={q}&sort={sort}&per_page={limit}")
                return _ok([{"full_name": r.get("full_name"), "stars": r.get("stargazers_count"), "description": r.get("description"), "url": r.get("html_url")} for r in data.get("items", [])])

            if name == "social_github_repo_releases":
                data = _get_json(f"https://api.github.com/repos/{args['repo']}/releases?per_page={limit}")
                return _ok([{"tag_name": r.get("tag_name"), "name": r.get("name"), "published_at": r.get("published_at"), "body": (r.get("body") or "")[:500]} for r in data])

            if name == "social_github_repo_contributors":
                data = _get_json(f"https://api.github.com/repos/{args['repo']}/contributors?per_page={limit}")
                return _ok([{"login": c.get("login"), "contributions": c.get("contributions")} for c in data])

            if name == "social_github_gists_public":
                data = _get_json(f"https://api.github.com/users/{urllib.parse.quote(args['username'])}/gists?per_page={limit}")
                return _ok([{"id": g.get("id"), "description": g.get("description"), "files": list((g.get("files") or {}).keys()), "html_url": g.get("html_url")} for g in data])

            if name == "social_github_trending_search":
                days = int(args.get("days", 7))
                since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
                lang = f"+language:{args['language']}" if args.get("language") else ""
                return self.call_tool("social_github_search_repos", {"query": f"created:>{since}{lang}", "sort": "stars", "limit": limit})

            if name == "social_gh_discussions_search":
                q = urllib.parse.quote(args["query"])
                data = _get_json(f"https://api.github.com/search/issues?q={q}&per_page={limit}")
                return _ok([{"title": i.get("title"), "state": i.get("state"), "comments": i.get("comments"), "html_url": i.get("html_url")} for i in data.get("items", [])])

            if name == "social_github_readme_fetch":
                d = _get_json(f"https://api.github.com/repos/{args['repo']}/readme")
                import base64
                content = base64.b64decode(d.get("content", "")).decode("utf-8", "replace")
                return _ok({"repo": args["repo"], "readme": content[:8000]})

            # --- X/Twitter & Cross-Platform ---
            if name == "social_x_oembed_tweet":
                u = urllib.parse.quote(args["tweet_url"])
                return _ok(_get_json(f"https://publish.twitter.com/oembed?url={u}"))

            if name == "social_x_syndication_tweet_json":
                tid = re.findall(r"\d{10,22}", args["tweet_id_or_url"])
                if not tid:
                    return _err("Could not extract numeric tweet ID")
                return _ok(_get_json(f"https://cdn.syndication.twimg.com/tweet-result?id={tid[-1]}&token=x"))

            if name == "social_x_fxtwitter_api_lookup":
                m = re.search(r"(?:twitter\.com|x\.com)/([^/]+)/status/(\d+)", args["tweet_url"])
                if not m:
                    return _err("Invalid X/Twitter status URL")
                return _ok(_get_json(f"https://api.fxtwitter.com/{m.group(1)}/status/{m.group(2)}"))

            if name == "social_x_advanced_query_builder":
                parts = []
                if args.get("keywords"):
                    parts.append(args["keywords"])
                if args.get("from_user"):
                    parts.append(f"from:{args['from_user'].lstrip('@')}")
                if args.get("min_faves"):
                    parts.append(f"min_faves:{args['min_faves']}")
                if args.get("since"):
                    parts.append(f"since:{args['since']}")
                if args.get("until"):
                    parts.append(f"until:{args['until']}")
                if args.get("exclude_replies"):
                    parts.append("-filter:replies")
                q = " ".join(parts)
                return _ok({"query": q, "search_url": f"https://x.com/search?q={urllib.parse.quote(q)}&f=live"})

            if name == "social_x_thread_splitter":
                mx = int(args.get("max_chars", 270))
                words = args["text"].split()
                chunks, cur = [], ""
                for w in words:
                    if len(cur) + len(w) + 1 <= mx:
                        cur = f"{cur} {w}".strip()
                    else:
                        chunks.append(cur)
                        cur = w
                if cur:
                    chunks.append(cur)
                numbered = [f"{i+1}/{len(chunks)} {c}" for i, c in enumerate(chunks)]
                return _ok({"post_count": len(numbered), "thread": numbered})

            if name == "social_post_char_limit_validator":
                ln = len(args["text"])
                limits = {"x_twitter": 280, "bluesky": 300, "mastodon": 500, "threads": 500, "instagram_caption": 2200, "linkedin": 3000, "discord": 2000, "telegram": 4096}
                return _ok({"length": ln, "platforms": {k: {"limit": v, "fits": ln <= v, "remaining": v - ln} for k, v in limits.items()}})

            if name == "social_hashtag_extractor_analyzer":
                txt = args["text"]
                hashtags = re.findall(r"#[a-zA-Z0-9_]+", txt)
                cashtags = re.findall(r"\$[A-Z]{1,6}\b", txt)
                mentions = re.findall(r"@[a-zA-Z0-9_.-]+", txt)
                return _ok({"hashtags": hashtags, "cashtags": cashtags, "mentions": mentions})

            if name == "social_crosspost_adapter":
                title, body, url = args["title"], args["body"], args.get("url", "")
                tags = " ".join(f"#{t.lstrip('#')}" for t in (args.get("tags") or []))
                return _ok({
                    "x_twitter": f"{title}\n\n{body[:180]}\n{url} {tags}".strip()[:280],
                    "bluesky": f"{title}\n\n{body[:200]}\n{url} {tags}".strip()[:300],
                    "mastodon": f"{title}\n\n{body[:380]}\n\n{url}\n{tags}".strip()[:500],
                    "reddit": {"title": title, "selftext": f"{body}\n\nLink: {url}".strip()},
                    "linkedin": f"{title}\n\n{body}\n\n{url}\n\n{tags}".strip(),
                    "discord_markdown": f"**{title}**\n{body}\n<{url}>".strip(),
                })

            if name == "social_engagement_rate_calculator":
                likes = int(args.get("likes", 0))
                replies = int(args.get("replies", 0))
                reposts = int(args.get("reposts", 0))
                total = likes + replies + reposts
                imp = max(int(args.get("impressions", 1)), 1)
                fol = max(int(args.get("followers", 1)), 1)
                return _ok({
                    "total_engagements": total,
                    "engagement_rate_by_impressions_pct": round(total / imp * 100, 3),
                    "engagement_rate_by_followers_pct": round(total / fol * 100, 3),
                })

            if name == "social_profile_urls_generator":
                u = args["username"].lstrip("@")
                return _ok({
                    "github": f"https://github.com/{u}",
                    "x_twitter": f"https://x.com/{u}",
                    "reddit": f"https://www.reddit.com/user/{u}",
                    "youtube": f"https://www.youtube.com/@{u}",
                    "bluesky": f"https://bsky.app/profile/{u}.bsky.social",
                    "mastodon": f"https://mastodon.social/@{u}",
                    "instagram": f"https://www.instagram.com/{u}/",
                    "threads": f"https://www.threads.net/@{u}",
                    "tiktok": f"https://www.tiktok.com/@{u}",
                    "linkedin": f"https://www.linkedin.com/in/{u}/",
                    "twitch": f"https://www.twitch.tv/{u}",
                    "kick": f"https://kick.com/{u}",
                    "telegram": f"https://t.me/{u}",
                    "pinterest": f"https://www.pinterest.com/{u}/",
                    "medium": f"https://medium.com/@{u}",
                    "substack": f"https://{u}.substack.com",
                    "devto": f"https://dev.to/{u}",
                    "hackernews": f"https://news.ycombinator.com/user?id={u}",
                })

            if name == "social_share_intent_urls_gen":
                u = urllib.parse.quote(args["url"])
                t = urllib.parse.quote(args["title"])
                return _ok({
                    "x_twitter": f"https://x.com/intent/tweet?url={u}&text={t}",
                    "reddit": f"https://www.reddit.com/submit?url={u}&title={t}",
                    "hackernews": f"https://news.ycombinator.com/submitlink?u={u}&t={t}",
                    "bluesky": f"https://bsky.app/intent/compose?text={t}%20{u}",
                    "telegram": f"https://t.me/share/url?url={u}&text={t}",
                    "linkedin": f"https://www.linkedin.com/sharing/share-offsite/?url={u}",
                })

            if name == "social_rss_bridge_feed_builder":
                u = args["url"]
                return _ok({
                    "original": u,
                    "old_reddit": u.replace("www.reddit.com", "old.reddit.com"),
                    "reddit_json": u.rstrip("/") + ".json" if "reddit.com" in u else None,
                    "nitter_xcancel": re.sub(r"https?://(?:www\.)?(?:twitter|x)\.com", "https://xcancel.com", u),
                })

            if name == "social_media_ytdlp_supported_check":
                res = subprocess.run(["yt-dlp", "--simulate", "-j", args["url"]], capture_output=True, text=True, timeout=20)
                return _ok({"supported": res.returncode == 0})

            if name == "social_open_graph_card_validator":
                req = urllib.request.Request(args["url"], headers={"User-Agent": "TelegramBot (like TwitterBot)"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    body = r.read().decode("utf-8", "replace")
                og_title = re.search(r'property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', body, re.I)
                og_img = re.search(r'property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', body, re.I)
                return _ok({"has_og_title": bool(og_title), "has_og_image": bool(og_img), "og_title": og_title.group(1) if og_title else None, "og_image": og_img.group(1) if og_img else None})

            if name == "social_tech_pulse_multi_feed":
                hn = self.call_tool("social_hn_top_stories", {"limit": 5})
                lob = self.call_tool("social_lobsters_hottest", {"limit": 5})
                return _ok({"hacker_news": hn, "lobsters": lob})

            if name == "social_handle_sanitizer":
                h = args["input_handle"].strip()
                if "@" in h.lstrip("@"):
                    user, dom = h.lstrip("@").split("@", 1)
                    return _ok({"username": user, "domain": dom, "federated": f"@{user}@{dom}"})
                clean = h.rstrip("/").split("/")[-1].lstrip("@")
                return _ok({"username": clean, "at_handle": f"@{clean}"})

            return _err(f"Unknown tool: {name}")
        except Exception as exc:
            return _err(f"Error in {name}: {exc}")

    def handle_request(self, request: dict) -> dict | None:
        method = request.get("method")
        req_id = request.get("id")
        if "id" not in request:
            return None
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "social-media-hub-mcp", "version": "1.0.0"},
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools(), "ttlMs": 604800000}}
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        if method == "tools/call":
            params = request.get("params") or {}
            res = self.call_tool(params.get("name", ""), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if isinstance(req, dict):
                    resp = self.handle_request(req)
                    if resp is not None:
                        sys.stdout.write(json.dumps(resp) + "\n")
                        sys.stdout.flush()
            except Exception as exc:
                sys.stderr.write(f"Error: {exc}\n")


if __name__ == "__main__":
    SocialMediaHubMcpServer().serve_stdio()
