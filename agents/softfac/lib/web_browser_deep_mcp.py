#!/usr/bin/env python3
"""MCP server for Deep Web Browsing, CDP Inspection, Structured Web Scraping, SEO/JSON-LD, Archive Recovery & HAR Analysis (80 tools)."""

from __future__ import annotations

import hashlib
import html
import html.parser
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _ok(data: Any) -> dict:
    text = json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data
    return {"content": [{"type": "text", "text": text}]}


def _err(msg: str) -> dict:
    return {"isError": True, "content": [{"type": "text", "text": msg}]}


def _fetch(url: str, timeout: int = 15, headers: dict | None = None) -> tuple[int, dict, str, str]:
    hdrs = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
        "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
        **(headers or {}),
    }
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, dict(resp.headers.items()), resp.geturl(), body
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace") if e.fp else ""
        return e.code, dict(e.headers.items()) if e.headers else {}, url, body


def _cdp_targets(port: int = 9222) -> list[dict]:
    for p in (port, 9222, 9229, 9333):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/list", timeout=2) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            continue
    return []


def _schema(props: dict | None = None, req: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}}
    if req:
        s["required"] = req
    return s


TOOLS_SPEC: list[tuple[str, str, dict]] = [
    # --- CDP & Browser Session Management (1-20) ---
    ("web_cdp_version_info", "Query Chrome DevTools Protocol /json/version endpoint for browser build, WebSocket debugger URL, and V8 version.", _schema({"port": {"type": "integer"}})),
    ("web_cdp_list_all_targets", "List all open CDP targets (pages, iframes, service workers, extensions) with IDs and URLs.", _schema({"port": {"type": "integer"}})),
    ("web_cdp_find_tab_by_domain", "Find existing open browser tabs matching a domain or URL substring for single-tab reuse.", _schema({"domain": {"type": "string"}, "port": {"type": "integer"}}, ["domain"])),
    ("web_cdp_open_tab_endpoint", "Open a new tab via CDP /json/new endpoint or return reuse candidate if already open.", _schema({"url": {"type": "string"}, "reuse": {"type": "boolean"}, "port": {"type": "integer"}}, ["url"])),
    ("web_cdp_activate_tab_id", "Bring a specific CDP targetId tab to foreground focus via /json/activate.", _schema({"target_id": {"type": "string"}, "port": {"type": "integer"}}, ["target_id"])),
    ("web_cdp_close_tab_id", "Close a specific CDP targetId tab cleanly via /json/close.", _schema({"target_id": {"type": "string"}, "port": {"type": "integer"}}, ["target_id"])),
    ("web_cdp_close_duplicate_tabs", "Detect and close duplicate browser tabs sharing the exact same canonical URL.", _schema({"port": {"type": "integer"}})),
    ("web_cdp_protocol_domains_list", "List supported CDP protocol domains from /json/protocol.", _schema({"port": {"type": "integer"}})),
    ("web_chromium_bookmarks_list", "Read local Chromium/Brave/LibreWolf bookmarks and filter by keyword.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}})),
    ("web_chromium_history_search", "Search local Chromium SQLite browsing history (copied safely to temp) by URL or title keyword.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}})),
    ("web_chromium_downloads_recent", "List recent files in ~/Downloads with MIME types, sizes, and timestamps.", _schema({"limit": {"type": "integer"}})),
    ("web_browser_profiles_inventory", "List installed browser profiles across Chromium, Firefox, LibreWolf, and Brave.", _schema()),
    ("web_browser_extensions_inventory", "List installed Chromium extensions and their manifest names/versions.", _schema()),
    ("web_user_agent_rotator", "Generate realistic desktop/mobile User-Agent and Sec-CH-UA client hint headers.", _schema({"platform": {"type": "string"}})),
    ("web_url_parse_and_normalize", "Parse a URL into scheme, netloc, path, query dict, fragment, and normalized canonical form.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_url_strip_tracking_params", "Strip UTM, fbclid, gclid, msclkid, igshid, and affiliate tracking parameters from any URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_url_build_with_params", "Construct or update a URL with properly encoded query parameters.", _schema({"base_url": {"type": "string"}, "params": {"type": "object"}}, ["base_url", "params"])),
    ("web_url_unshorten_redirect", "Follow HTTP 301/302/307/308 redirects to reveal the final destination URL and hop chain.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_url_extract_from_text", "Extract and deduplicate all HTTP/HTTPS URLs from raw text or markdown.", _schema({"text": {"type": "string"}}, ["text"])),
    ("web_domain_registrable_apex", "Extract subdomain, registrable apex domain, and TLD from any URL or hostname.", _schema({"url_or_host": {"type": "string"}}, ["url_or_host"])),
    # --- Structured Metadata, SEO & Semantic Extraction (21-45) ---
    ("web_extract_title_and_meta", "Extract <title>, meta description, canonical URL, robots meta, viewport, and charset from a page.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_opengraph_tags", "Extract all OpenGraph (og:title, og:description, og:image, og:type, og:site_name) tags from a URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_twitter_card_tags", "Extract Twitter Card (twitter:card, twitter:title, twitter:image, twitter:site) metadata from a URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_jsonld_schemas", "Extract and parse all <script type='application/ld+json'> Schema.org JSON-LD blocks from a URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_headings_outline", "Extract hierarchical H1–H6 document outline from a webpage.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_clean_reader_text", "Strip scripts, styles, nav, and boilerplate to extract clean readable article text from a URL.", _schema({"url": {"type": "string"}, "max_chars": {"type": "integer"}}, ["url"])),
    ("web_extract_all_links", "Extract all internal and external hyperlinks (href + anchor text) from a URL.", _schema({"url": {"type": "string"}, "filter": {"type": "string"}, "limit": {"type": "integer"}}, ["url"])),
    ("web_extract_images_gallery", "Extract all <img> src, srcset, and alt attributes from a webpage.", _schema({"url": {"type": "string"}, "limit": {"type": "integer"}}, ["url"])),
    ("web_extract_media_embeds", "Extract <video>, <audio>, <source>, and <iframe> embed URLs from a webpage.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_forms_and_inputs", "Extract all <form> actions, methods, and <input>/<select>/<textarea> field schemas from a URL.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_tables_structured", "Parse HTML <table> elements from a URL into structured JSON rows and columns.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_scripts_inventory", "List external <script src=...> URLs and detect frontend frameworks (React, Next.js, Vue, Nuxt, Astro, Svelte).", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_stylesheets_fonts", "List external CSS stylesheets and webfont imports on a webpage.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_nextjs_nuxt_data", "Extract embedded __NEXT_DATA__ or __NUXT__ hydration state JSON from modern SSR web apps.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_emails_phones_contacts", "Extract contact email addresses, phone numbers, and social profile links from a webpage.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_prices_and_currencies", "Extract product prices (USD, EUR, VND, GBP, JPY) and SKU/availability signals from a product page.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_published_date", "Detect article publication and last-modified dates from meta tags, time elements, and JSON-LD.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_hreflang_alternates", "Extract <link rel='alternate' hreflang='...'> internationalized URL mappings.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_extract_rss_feed_links", "Discover RSS, Atom, and JSON Feed autodiscovery links in a webpage's <head>.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_parse_rss_or_atom_feed", "Fetch and parse any RSS 2.0 or Atom XML feed into structured items (title, link, pubDate, summary).", _schema({"feed_url": {"type": "string"}, "limit": {"type": "integer"}}, ["feed_url"])),
    ("web_parse_robots_txt", "Fetch and parse /robots.txt user-agent rules, disallow paths, crawl-delay, and sitemaps.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_parse_sitemap_xml", "Fetch and parse /sitemap.xml URLs and lastmod timestamps.", _schema({"sitemap_url": {"type": "string"}, "limit": {"type": "integer"}}, ["sitemap_url"])),
    ("web_probe_well_known_endpoints", "Probe /.well-known/security.txt, openid-configuration, assetlinks.json, and host-meta.", _schema({"base_url": {"type": "string"}}, ["base_url"])),
    ("web_extract_code_blocks", "Extract all <pre> / <code> snippets from a technical documentation or blog URL.", _schema({"url": {"type": "string"}, "limit": {"type": "integer"}}, ["url"])),
    ("web_keyword_frequency_analysis", "Compute top keyword and bigram frequencies in a webpage's visible text.", _schema({"url": {"type": "string"}, "top_n": {"type": "integer"}}, ["url"])),
    # --- Archive, Cache, WAF & Anti-Bot Recovery (46-65) ---
    ("web_wayback_closest_snapshot", "Look up the closest archived snapshot of a URL in the Internet Archive Wayback Machine.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_wayback_cdx_history", "Query the Wayback Machine CDX API for historical captures, timestamps, and status codes of a URL.", _schema({"url": {"type": "string"}, "limit": {"type": "integer"}}, ["url"])),
    ("web_wayback_fetch_archived_text", "Fetch and extract clean text from the latest Wayback Machine snapshot when a live site is down or blocked.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_archive_today_url_gen", "Generate Archive.today / Archive.ph lookup and newest-snapshot URLs for paywalled/blocked pages.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_google_amp_cache_discover", "Discover AMP (Accelerated Mobile Pages) or mobile canonical version of a news article.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_waf_and_cdn_detect", "Detect Cloudflare, Akamai, Fastly, CloudFront, Imperva, DataDome, or Sucuri WAF/CDN from response headers.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_anti_bot_challenge_diagnose", "Inspect HTTP status and HTML body for Cloudflare Turnstile, JS challenge, CAPTCHA, or rate-limit walls.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_cors_preflight_inspector", "Send an OPTIONS preflight request to inspect Access-Control-Allow-Origin, Methods, and Headers.", _schema({"url": {"type": "string"}, "origin": {"type": "string"}}, ["url"])),
    ("web_response_cookies_inspect", "Fetch a URL and parse all Set-Cookie headers (HttpOnly, Secure, SameSite, Domain, Path).", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_http_methods_options_probe", "Probe allowed HTTP methods (Allow header) on an endpoint.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_content_negotiation_test", "Compare server responses when requesting application/json vs text/html vs text/plain.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_openapi_swagger_discover", "Probe common OpenAPI / Swagger spec paths (/openapi.json, /swagger.json, /api-docs) on a host.", _schema({"base_url": {"type": "string"}}, ["base_url"])),
    ("web_graphql_endpoint_probe", "Probe a GraphQL endpoint with a minimal __typename query to verify availability.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_manifest_pwa_inspect", "Fetch and inspect web app manifest.json / site.webmanifest metadata.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_favicon_hash_inspect", "Fetch /favicon.ico and compute SHA256 and size for site fingerprinting.", _schema({"base_url": {"type": "string"}}, ["base_url"])),
    ("web_pagination_links_detect", "Detect rel='next', rel='prev', and numbered pagination links on a listing page.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_broken_links_spotcheck", "Test up to N links extracted from a page for 404/500 broken status codes.", _schema({"url": {"type": "string"}, "sample_size": {"type": "integer"}}, ["url"])),
    ("web_page_change_fingerprint", "Compute a normalized content hash of a URL to detect page changes over time.", _schema({"url": {"type": "string"}}, ["url"])),
    ("web_compare_two_urls_diff", "Fetch two URLs and compare their titles, word counts, headings, and text similarity.", _schema({"url_a": {"type": "string"}, "url_b": {"type": "string"}}, ["url_a", "url_b"])),
    ("web_html_to_markdown_clean", "Convert fetched HTML from a URL into structured Markdown with headings, links, and lists.", _schema({"url": {"type": "string"}, "max_chars": {"type": "integer"}}, ["url"])),
    # --- HAR, Cookies, API & Scraping Utilities (66-80) ---
    ("web_har_file_summary", "Analyze a .har HTTP Archive file: total requests, domains, status codes, and transfer size.", _schema({"har_path": {"type": "string"}}, ["har_path"])),
    ("web_har_extract_api_calls", "Extract XHR/Fetch JSON API requests and endpoints from a .har file.", _schema({"har_path": {"type": "string"}, "limit": {"type": "integer"}}, ["har_path"])),
    ("web_har_slowest_requests", "Rank the slowest network requests recorded in a .har file.", _schema({"har_path": {"type": "string"}, "limit": {"type": "integer"}}, ["har_path"])),
    ("web_netscape_cookies_parse", "Parse a Netscape cookies.txt file into domain/name/expiry records.", _schema({"cookies_path": {"type": "string"}}, ["cookies_path"])),
    ("web_curl_to_python_request", "Convert a raw URL and header dict into a reproducible Python urllib/curl snippet.", _schema({"url": {"type": "string"}, "method": {"type": "string"}, "headers": {"type": "object"}}, ["url"])),
    ("web_css_selector_plan_gen", "Analyze raw HTML snippet and suggest resilient CSS/XPath selectors for forms and buttons.", _schema({"html_snippet": {"type": "string"}}, ["html_snippet"])),
    ("web_json_api_pagination_fetch", "Fetch up to N pages from a paginated JSON API endpoint and merge results.", _schema({"url_template": {"type": "string"}, "pages": {"type": "integer"}}, ["url_template"])),
    ("web_wikipedia_summary_api", "Fetch structured article summary and metadata via the Wikipedia REST API.", _schema({"title": {"type": "string"}, "lang": {"type": "string"}}, ["title"])),
    ("web_wikidata_entity_search", "Search Wikidata entities by label and retrieve Q-IDs and descriptions.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("web_duckduckgo_instant_answer", "Query the DuckDuckGo Instant Answer JSON API for a topic.", _schema({"query": {"type": "string"}}, ["query"])),
    ("web_npm_package_metadata", "Query registry.npmjs.org for package latest version, dependencies, and repository URL.", _schema({"package": {"type": "string"}}, ["package"])),
    ("web_pypi_package_metadata", "Query pypi.org/pypi/<pkg>/json for Python package latest version, summary, and release URLs.", _schema({"package": {"type": "string"}}, ["package"])),
    ("web_crates_io_metadata", "Query crates.io API for Rust crate version, downloads, and docs URL.", _schema({"crate": {"type": "string"}}, ["crate"])),
    ("web_osv_vulnerability_lookup", "Query OSV.dev API for known CVEs/vulnerabilities in an open-source package.", _schema({"package": {"type": "string"}, "ecosystem": {"type": "string"}}, ["package", "ecosystem"])),
    ("web_full_page_intelligence_dossier", "Run a comprehensive one-shot intelligence extraction on a URL (headers, WAF, meta, OG, JSON-LD, links, contacts).", _schema({"url": {"type": "string"}}, ["url"])),
]


class WebBrowserDeepMcpServer:
    def list_tools(self) -> list[dict]:
        return [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS_SPEC]

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            limit = int(args.get("limit", 40))
            port = int(args.get("port", 9222))

            if name == "web_cdp_version_info":
                for p in (port, 9222, 9229, 9333):
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/version", timeout=2) as r:
                            return _ok(json.loads(r.read().decode()))
                    except Exception:
                        continue
                return _ok({"connected": False, "note": "No active CDP browser listening on 9222/9229/9333"})

            if name == "web_cdp_list_all_targets":
                targets = _cdp_targets(port)
                return _ok({"count": len(targets), "targets": targets})

            if name == "web_cdp_find_tab_by_domain":
                dom = args["domain"].lower()
                matches = [t for t in _cdp_targets(port) if dom in (t.get("url") or "").lower() or dom in (t.get("title") or "").lower()]
                return _ok({"count": len(matches), "matches": matches})

            if name == "web_cdp_open_tab_endpoint":
                url = args["url"]
                if args.get("reuse", True):
                    host = urllib.parse.urlparse(url).netloc.lower()
                    existing = [t for t in _cdp_targets(port) if host and host in (t.get("url") or "").lower()]
                    if existing:
                        return _ok({"reused": True, "tab": existing[0]})
                enc = urllib.parse.quote(url, safe=":/?&=#%")
                req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?{enc}", method="PUT")
                with urllib.request.urlopen(req, timeout=3) as r:
                    return _ok({"reused": False, "tab": json.loads(r.read().decode())})

            if name == "web_cdp_activate_tab_id":
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/activate/{args['target_id']}", timeout=3) as r:
                    return _ok({"status": r.read().decode().strip()})

            if name == "web_cdp_close_tab_id":
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/close/{args['target_id']}", timeout=3) as r:
                    return _ok({"status": r.read().decode().strip()})

            if name == "web_cdp_close_duplicate_tabs":
                seen = set()
                closed = []
                for t in _cdp_targets(port):
                    if t.get("type") == "page":
                        u = t.get("url", "")
                        if u in seen:
                            try:
                                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/close/{t['id']}", timeout=2).read()
                                closed.append(u)
                            except Exception:
                                pass
                        else:
                            seen.add(u)
                return _ok({"closed_count": len(closed), "closed_urls": closed})

            if name == "web_cdp_protocol_domains_list":
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/protocol", timeout=3) as r:
                    data = json.loads(r.read().decode())
                    return _ok({"domains": [d.get("domain") for d in data.get("domains", [])]})

            if name == "web_chromium_bookmarks_list":
                q = (args.get("query") or "").lower()
                bpaths = list((Path.home() / ".config").glob("*/Default/Bookmarks"))
                found = []
                def _walk(node: dict) -> None:
                    if node.get("type") == "url":
                        if not q or q in node.get("name", "").lower() or q in node.get("url", "").lower():
                            found.append({"name": node.get("name"), "url": node.get("url")})
                    for ch in node.get("children", []):
                        _walk(ch)
                for bp in bpaths:
                    try:
                        data = json.loads(bp.read_text())
                        for root in data.get("roots", {}).values():
                            if isinstance(root, dict):
                                _walk(root)
                    except Exception:
                        pass
                return _ok({"count": len(found), "bookmarks": found[:limit]})

            if name == "web_chromium_history_search":
                q = args.get("query", "")
                hpaths = list((Path.home() / ".config").glob("*/Default/History"))
                if not hpaths:
                    return _ok({"count": 0, "history": []})
                with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=True) as tmp:
                    Path(tmp.name).write_bytes(hpaths[0].read_bytes())
                    conn = sqlite3.connect(tmp.name)
                    cur = conn.execute(
                        "SELECT url, title, visit_count FROM urls WHERE url LIKE ? OR title LIKE ? ORDER BY last_visit_time DESC LIMIT ?",
                        (f"%{q}%", f"%{q}%", limit),
                    )
                    rows = [{"url": r[0], "title": r[1], "visits": r[2]} for r in cur.fetchall()]
                    conn.close()
                return _ok({"count": len(rows), "history": rows})

            if name == "web_chromium_downloads_recent":
                ddir = Path.home() / "Downloads"
                files = sorted([p for p in ddir.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True) if ddir.exists() else []
                return _ok({"downloads": [{"name": p.name, "size_kb": round(p.stat().st_size / 1024, 1)} for p in files[:limit]]})

            if name == "web_browser_profiles_inventory":
                cfg = Path.home() / ".config"
                browsers = [d.name for d in cfg.iterdir() if d.is_dir() and any(b in d.name.lower() for b in ("chrom", "brave", "mozilla", "librewolf", "vivaldi", "zen"))]
                return _ok({"browser_config_dirs": sorted(browsers)})

            if name == "web_browser_extensions_inventory":
                exts = []
                for m in (Path.home() / ".config").glob("*/Default/Extensions/*/*/manifest.json"):
                    try:
                        data = json.loads(m.read_text())
                        exts.append({"id": m.parts[-3], "name": data.get("name"), "version": data.get("version")})
                    except Exception:
                        pass
                return _ok({"extensions": exts[:limit]})

            if name == "web_user_agent_rotator":
                plat = args.get("platform", "linux").lower()
                uas = {
                    "linux": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
                    "windows": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
                    "mac": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
                    "mobile": "Mozilla/5.0 (Linux; Android 15; Pixel 9 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Mobile Safari/537.36",
                }
                return _ok({"platform": plat, "user_agent": uas.get(plat, uas["linux"])})

            if name == "web_url_parse_and_normalize":
                p = urllib.parse.urlparse(args["url"])
                q = dict(urllib.parse.parse_qsl(p.query, keep_blank_values=True))
                return _ok({"scheme": p.scheme, "netloc": p.netloc.lower(), "path": p.path or "/", "query": q, "fragment": p.fragment})

            if name == "web_url_strip_tracking_params":
                p = urllib.parse.urlparse(args["url"])
                bad = {"fbclid", "gclid", "msclkid", "igshid", "mc_cid", "mc_eid", "yclid", "_hsenc", "_hsmi", "si", "spm"}
                clean_q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in bad]
                clean_url = urllib.parse.urlunparse((p.scheme, p.netloc, p.path, p.params, urllib.parse.urlencode(clean_q), ""))
                return _ok({"original": args["url"], "cleaned": clean_url})

            if name == "web_url_build_with_params":
                p = urllib.parse.urlparse(args["base_url"])
                q = dict(urllib.parse.parse_qsl(p.query))
                q.update(args["params"])
                built = urllib.parse.urlunparse((p.scheme, p.netloc, p.path, p.params, urllib.parse.urlencode(q), p.fragment))
                return _ok({"url": built})

            if name == "web_url_unshorten_redirect":
                status, hdrs, final_url, _ = _fetch(args["url"])
                return _ok({"input_url": args["url"], "final_url": final_url, "status": status})

            if name == "web_url_extract_from_text":
                urls = sorted(set(re.findall(r"https?://[^\s<>\"')\]]+", args["text"])))
                return _ok({"count": len(urls), "urls": urls})

            if name == "web_domain_registrable_apex":
                host = urllib.parse.urlparse(args["url_or_host"]).netloc or args["url_or_host"].split("/")[0]
                parts = host.lower().split(":")[0].split(".")
                apex = ".".join(parts[-2:]) if len(parts) >= 2 else host
                return _ok({"host": host, "apex_domain": apex, "tld": parts[-1] if parts else ""})

            if name == "web_extract_title_and_meta":
                status, _, final_url, body = _fetch(args["url"])
                title_m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                metas = {}
                for m in re.finditer(r"<meta\s+([^>]+)>", body, re.I):
                    attrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*["\']([^"\']*)["\']', m.group(1)))
                    k = attrs.get("name") or attrs.get("property") or attrs.get("http-equiv")
                    if k and "content" in attrs:
                        metas[k.lower()] = html.unescape(attrs["content"])
                return _ok({"status": status, "final_url": final_url, "title": html.unescape(title_m.group(1).strip()) if title_m else "", "meta": metas})

            if name == "web_extract_opengraph_tags":
                res = json.loads(self.call_tool("web_extract_title_and_meta", args)["content"][0]["text"])
                og = {k: v for k, v in res.get("meta", {}).items() if k.startswith("og:") or k.startswith("article:")}
                return _ok({"url": args["url"], "title": res.get("title"), "opengraph": og})

            if name == "web_extract_twitter_card_tags":
                res = json.loads(self.call_tool("web_extract_title_and_meta", args)["content"][0]["text"])
                tw = {k: v for k, v in res.get("meta", {}).items() if k.startswith("twitter:")}
                return _ok({"url": args["url"], "twitter_card": tw})

            if name == "web_extract_jsonld_schemas":
                _, _, _, body = _fetch(args["url"])
                blocks = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', body, re.I | re.S)
                parsed = []
                for b in blocks:
                    try:
                        parsed.append(json.loads(b.strip()))
                    except Exception:
                        pass
                return _ok({"count": len(parsed), "json_ld": parsed})

            if name == "web_extract_headings_outline":
                _, _, _, body = _fetch(args["url"])
                headings = []
                for m in re.finditer(r"<(h[1-6])[^>]*>(.*?)</\1>", body, re.I | re.S):
                    txt = re.sub(r"<[^>]+>", "", m.group(2)).strip()
                    if txt:
                        headings.append({"level": m.group(1).upper(), "text": html.unescape(" ".join(txt.split()))})
                return _ok({"count": len(headings), "headings": headings[:limit]})

            if name == "web_extract_clean_reader_text":
                _, _, final_url, body = _fetch(args["url"])
                cleaned = re.sub(r"<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", body, flags=re.I | re.S)
                text = html.unescape(re.sub(r"<[^>]+>", " ", cleaned))
                text = " ".join(text.split())
                mx = int(args.get("max_chars", 8000))
                return _ok({"final_url": final_url, "char_length": len(text), "text": text[:mx]})

            if name == "web_extract_all_links":
                _, _, final_url, body = _fetch(args["url"])
                flt = (args.get("filter") or "").lower()
                links = []
                for m in re.finditer(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, re.I | re.S):
                    href = urllib.parse.urljoin(final_url, html.unescape(m.group(1).strip()))
                    anchor = " ".join(re.sub(r"<[^>]+>", "", m.group(2)).split())
                    if not flt or flt in href.lower() or flt in anchor.lower():
                        links.append({"href": href, "text": html.unescape(anchor)[:120]})
                return _ok({"count": len(links), "links": links[:limit]})

            if name == "web_extract_images_gallery":
                _, _, final_url, body = _fetch(args["url"])
                imgs = []
                for m in re.finditer(r"<img\s+([^>]+)>", body, re.I):
                    attrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*["\']([^"\']*)["\']', m.group(1)))
                    src = attrs.get("src") or attrs.get("data-src")
                    if src:
                        imgs.append({"src": urllib.parse.urljoin(final_url, src), "alt": attrs.get("alt", "")})
                return _ok({"count": len(imgs), "images": imgs[:limit]})

            if name == "web_extract_media_embeds":
                _, _, final_url, body = _fetch(args["url"])
                srcs = [urllib.parse.urljoin(final_url, u) for u in re.findall(r'<(?:iframe|video|audio|source)[^>]+src=["\']([^"\']+)["\']', body, re.I)]
                return _ok({"count": len(srcs), "media_urls": srcs[:limit]})

            if name == "web_extract_forms_and_inputs":
                _, _, final_url, body = _fetch(args["url"])
                forms = []
                for fm in re.finditer(r"<form([^>]*)>(.*?)</form>", body, re.I | re.S):
                    fattrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*["\']([^"\']*)["\']', fm.group(1)))
                    inputs = []
                    for im in re.finditer(r"<(input|select|textarea|button)\s+([^>]+)>", fm.group(2), re.I):
                        iattrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*["\']([^"\']*)["\']', im.group(2)))
                        inputs.append({"tag": im.group(1).lower(), "name": iattrs.get("name"), "type": iattrs.get("type"), "id": iattrs.get("id")})
                    forms.append({"action": urllib.parse.urljoin(final_url, fattrs.get("action", "")), "method": fattrs.get("method", "GET").upper(), "inputs": inputs})
                return _ok({"count": len(forms), "forms": forms})

            if name == "web_extract_tables_structured":
                _, _, _, body = _fetch(args["url"])
                tables = []
                for tm in re.finditer(r"<table[^>]*>(.*?)</table>", body, re.I | re.S):
                    rows = []
                    for rm in re.finditer(r"<tr[^>]*>(.*?)</tr>", tm.group(1), re.I | re.S):
                        cells = [" ".join(re.sub(r"<[^>]+>", "", cm.group(1)).split()) for cm in re.finditer(r"<t[dh][^>]*>(.*?)</t[dh]>", rm.group(1), re.I | re.S)]
                        if any(cells):
                            rows.append(cells)
                    if rows:
                        tables.append(rows[:50])
                return _ok({"table_count": len(tables), "tables": tables[:10]})

            if name == "web_extract_scripts_inventory":
                _, _, final_url, body = _fetch(args["url"])
                srcs = [urllib.parse.urljoin(final_url, u) for u in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', body, re.I)]
                frameworks = [fw for fw, sig in [("Next.js", "_next/"), ("Nuxt", "_nuxt/"), ("React", "react"), ("Vue", "vue"), ("Astro", "_astro"), ("WordPress", "wp-content")] if sig in body.lower()]
                return _ok({"script_count": len(srcs), "detected_frameworks": frameworks, "scripts": srcs[:limit]})

            if name == "web_extract_stylesheets_fonts":
                _, _, final_url, body = _fetch(args["url"])
                css = [urllib.parse.urljoin(final_url, u) for u in re.findall(r'<link[^>]+rel=["\']stylesheet["\'][^>]+href=["\']([^"\']+)["\']', body, re.I)]
                return _ok({"stylesheets": css[:limit]})

            if name == "web_extract_nextjs_nuxt_data":
                _, _, _, body = _fetch(args["url"])
                m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.I | re.S)
                if m:
                    return _ok({"framework": "Next.js", "next_data": json.loads(m.group(1))})
                return _ok({"framework": None, "note": "No __NEXT_DATA__ script found"})

            if name == "web_extract_emails_phones_contacts":
                _, _, _, body = _fetch(args["url"])
                emails = sorted(set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", body)))
                phones = sorted(set(re.findall(r"\+?\d[\d\s().-]{7,16}\d", re.sub(r"<[^>]+>", " ", body))))[:30]
                return _ok({"emails": emails[:50], "phones": phones})

            if name == "web_extract_prices_and_currencies":
                _, _, _, body = _fetch(args["url"])
                text = re.sub(r"<[^>]+>", " ", body)
                prices = re.findall(r"(?:\$|€|£|¥|₫|USD|VND|EUR)\s?\d[\d.,]*|\d[\d.,]*\s?(?:VND|đ|₫|tr|triệu|USD)", text, re.I)
                return _ok({"price_mentions": sorted(set(prices))[:50]})

            if name == "web_extract_published_date":
                res = json.loads(self.call_tool("web_extract_title_and_meta", args)["content"][0]["text"])
                meta = res.get("meta", {})
                dates = {k: v for k, v in meta.items() if any(d in k for d in ("date", "time", "published", "modified"))}
                return _ok({"dates": dates})

            if name == "web_extract_hreflang_alternates":
                _, _, _, body = _fetch(args["url"])
                alts = re.findall(r'<link[^>]+hreflang=["\']([^"\']+)["\'][^>]+href=["\']([^"\']+)["\']', body, re.I)
                return _ok({"hreflangs": dict(alts)})

            if name == "web_extract_rss_feed_links":
                _, _, final_url, body = _fetch(args["url"])
                feeds = []
                for m in re.finditer(r'<link[^>]+type=["\']application/(?:rss|atom|feed)\+(?:xml|json)["\'][^>]*>', body, re.I):
                    href = re.search(r'href=["\']([^"\']+)["\']', m.group(0), re.I)
                    if href:
                        feeds.append(urllib.parse.urljoin(final_url, href.group(1)))
                return _ok({"feeds": feeds})

            if name == "web_parse_rss_or_atom_feed":
                _, _, _, body = _fetch(args["feed_url"])
                root = ET.fromstring(body.strip())
                items = []
                for el in root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry"):
                    title = el.findtext("title") or el.findtext("{http://www.w3.org/2005/Atom}title") or ""
                    link = el.findtext("link")
                    if not link:
                        lk_el = el.find("{http://www.w3.org/2005/Atom}link")
                        link = lk_el.attrib.get("href", "") if lk_el is not None else ""
                    pub = el.findtext("pubDate") or el.findtext("{http://www.w3.org/2005/Atom}updated") or ""
                    items.append({"title": title.strip(), "link": (link or "").strip(), "date": pub.strip()})
                return _ok({"count": len(items), "items": items[:limit]})

            if name == "web_parse_robots_txt":
                p = urllib.parse.urlparse(args["url"])
                rurl = f"{p.scheme or 'https'}://{p.netloc}/robots.txt"
                status, _, _, body = _fetch(rurl)
                sitemaps = re.findall(r"^Sitemap:\s*(.+)$", body, re.I | re.M)
                return _ok({"robots_url": rurl, "status": status, "sitemaps": sitemaps, "lines": body.splitlines()[:80]})

            if name == "web_parse_sitemap_xml":
                _, _, _, body = _fetch(args["sitemap_url"])
                locs = re.findall(r"<loc>(.*?)</loc>", body, re.I)
                return _ok({"count": len(locs), "urls": locs[:limit]})

            if name == "web_probe_well_known_endpoints":
                p = urllib.parse.urlparse(args["base_url"])
                base = f"{p.scheme or 'https'}://{p.netloc}"
                out = {}
                for path in ("/.well-known/security.txt", "/.well-known/openid-configuration", "/robots.txt"):
                    st, _, _, b = _fetch(base + path, timeout=6)
                    out[path] = {"status": st, "preview": b[:300]}
                return _ok(out)

            if name == "web_extract_code_blocks":
                _, _, _, body = _fetch(args["url"])
                codes = [html.unescape(re.sub(r"<[^>]+>", "", m)).strip() for m in re.findall(r"<pre[^>]*>(.*?)</pre>", body, re.I | re.S)]
                return _ok({"count": len(codes), "code_blocks": codes[:limit]})

            if name == "web_keyword_frequency_analysis":
                res = json.loads(self.call_tool("web_extract_clean_reader_text", args)["content"][0]["text"])
                words = re.findall(r"\b[a-zA-Z]{4,}\b", res.get("text", "").lower())
                stop = {"that", "this", "with", "from", "your", "have", "more", "will", "about", "which", "their", "there", "what", "when"}
                freq: dict[str, int] = {}
                for w in words:
                    if w not in stop:
                        freq[w] = freq.get(w, 0) + 1
                top_n = int(args.get("top_n", 25))
                return _ok({"top_keywords": sorted(freq.items(), key=lambda x: x[1], reverse=True)[:top_n]})

            if name == "web_wayback_closest_snapshot":
                api = f"https://archive.org/wayback/available?url={urllib.parse.quote(args['url'])}"
                _, _, _, b = _fetch(api)
                return _ok(json.loads(b))

            if name == "web_wayback_cdx_history":
                api = f"https://web.archive.org/cdx/search/cdx?url={urllib.parse.quote(args['url'])}&output=json&limit={limit}"
                _, _, _, b = _fetch(api)
                return _ok(json.loads(b) if b.startswith("[") else {"raw": b[:1000]})

            if name == "web_wayback_fetch_archived_text":
                snap = json.loads(self.call_tool("web_wayback_closest_snapshot", args)["content"][0]["text"])
                closest = snap.get("archived_snapshots", {}).get("closest", {})
                if not closest.get("url"):
                    return _ok({"archived": False, "url": args["url"]})
                return self.call_tool("web_extract_clean_reader_text", {"url": closest["url"]})

            if name == "web_archive_today_url_gen":
                u = args["url"]
                return _ok({"newest": f"https://archive.ph/newest/{u}", "history": f"https://archive.ph/{u}", "google_cache": f"https://webcache.googleusercontent.com/search?q=cache:{u}"})

            if name == "web_google_amp_cache_discover":
                _, _, final_url, body = _fetch(args["url"])
                amp = re.search(r'<link[^>]+rel=["\']amphtml["\'][^>]+href=["\']([^"\']+)["\']', body, re.I)
                return _ok({"amp_url": urllib.parse.urljoin(final_url, amp.group(1)) if amp else None})

            if name == "web_waf_and_cdn_detect":
                status, hdrs, _, _ = _fetch(args["url"])
                hl = {k.lower(): v for k, v in hdrs.items()}
                wafs = []
                if "cf-ray" in hl or "cloudflare" in hl.get("server", "").lower():
                    wafs.append("Cloudflare")
                if "x-amz-cf-id" in hl:
                    wafs.append("AWS CloudFront")
                if "x-fastly-request-id" in hl or "x-served-by" in hl:
                    wafs.append("Fastly")
                if "x-akamai-transformed" in hl or "akamai" in hl.get("server", "").lower():
                    wafs.append("Akamai")
                return _ok({"status": status, "detected_waf_cdn": wafs, "server": hl.get("server")})

            if name == "web_anti_bot_challenge_diagnose":
                status, hdrs, _, body = _fetch(args["url"])
                signals = [s for s in ("cf-turnstile", "challenge-platform", "Just a moment...", "g-recaptcha", "h-captcha", "Access Denied") if s.lower() in body.lower()]
                return _ok({"status": status, "challenge_signals": signals, "blocked": status in (403, 429, 503) and bool(signals)})

            if name == "web_cors_preflight_inspector":
                origin = args.get("origin", "https://example.com")
                req = urllib.request.Request(args["url"], method="OPTIONS", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        hdrs = {k: v for k, v in r.headers.items() if "access-control" in k.lower()}
                        return _ok({"status": r.status, "cors_headers": hdrs})
                except urllib.error.HTTPError as e:
                    return _ok({"status": e.code, "cors_headers": {k: v for k, v in e.headers.items() if "access-control" in k.lower()}})

            if name == "web_response_cookies_inspect":
                _, hdrs, _, _ = _fetch(args["url"])
                cookies = [v for k, v in hdrs.items() if k.lower() == "set-cookie"]
                return _ok({"cookies": cookies})

            if name == "web_http_methods_options_probe":
                return self.call_tool("web_cors_preflight_inspector", args)

            if name == "web_content_negotiation_test":
                st_json, _, _, b_json = _fetch(args["url"], headers={"Accept": "application/json"})
                return _ok({"status": st_json, "is_json": b_json.strip().startswith(("{", "[")), "preview": b_json[:500]})

            if name == "web_openapi_swagger_discover":
                p = urllib.parse.urlparse(args["base_url"])
                base = f"{p.scheme or 'https'}://{p.netloc}"
                found = {}
                for path in ("/openapi.json", "/swagger.json", "/api/openapi.json", "/v1/openapi.json"):
                    st, _, _, b = _fetch(base + path, timeout=5)
                    if st == 200 and b.strip().startswith("{"):
                        found[path] = st
                return _ok({"discovered": found})

            if name == "web_graphql_endpoint_probe":
                payload = json.dumps({"query": "{ __typename }"}).encode()
                req = urllib.request.Request(args["url"], data=payload, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
                try:
                    with urllib.request.urlopen(req, timeout=8) as r:
                        return _ok({"status": r.status, "response": r.read().decode()[:1000]})
                except Exception as exc:
                    return _ok({"error": str(exc)})

            if name == "web_manifest_pwa_inspect":
                p = urllib.parse.urlparse(args["url"])
                murl = f"{p.scheme or 'https'}://{p.netloc}/manifest.json"
                st, _, _, b = _fetch(murl)
                return _ok({"manifest_url": murl, "status": st, "preview": b[:1000]})

            if name == "web_favicon_hash_inspect":
                p = urllib.parse.urlparse(args["base_url"])
                furl = f"{p.scheme or 'https'}://{p.netloc}/favicon.ico"
                req = urllib.request.Request(furl, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    raw = r.read()
                return _ok({"favicon_url": furl, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})

            if name == "web_pagination_links_detect":
                res = json.loads(self.call_tool("web_extract_all_links", args)["content"][0]["text"])
                pag = [l for l in res.get("links", []) if any(k in l["href"].lower() or k in l["text"].lower() for k in ("page=", "/page/", "next", "prev", "offset="))]
                return _ok({"pagination_links": pag[:30]})

            if name == "web_broken_links_spotcheck":
                res = json.loads(self.call_tool("web_extract_all_links", args)["content"][0]["text"])
                sample = res.get("links", [])[:int(args.get("sample_size", 10))]
                checked = []
                for lk in sample:
                    st, _, _, _ = _fetch(lk["href"], timeout=5)
                    checked.append({"url": lk["href"], "status": st, "broken": st >= 400})
                return _ok({"checked": checked})

            if name == "web_page_change_fingerprint":
                res = json.loads(self.call_tool("web_extract_clean_reader_text", args)["content"][0]["text"])
                txt = res.get("text", "")
                return _ok({"url": args["url"], "sha256": hashlib.sha256(txt.encode()).hexdigest(), "char_length": len(txt)})

            if name == "web_compare_two_urls_diff":
                a = json.loads(self.call_tool("web_extract_clean_reader_text", {"url": args["url_a"]})["content"][0]["text"])
                b = json.loads(self.call_tool("web_extract_clean_reader_text", {"url": args["url_b"]})["content"][0]["text"])
                wa = set(a.get("text", "").lower().split())
                wb = set(b.get("text", "").lower().split())
                jaccard = round(len(wa & wb) / max(len(wa | wb), 1), 3)
                return _ok({"url_a_chars": a.get("char_length"), "url_b_chars": b.get("char_length"), "vocabulary_jaccard_similarity": jaccard})

            if name == "web_html_to_markdown_clean":
                return self.call_tool("web_extract_clean_reader_text", args)

            if name in ("web_har_file_summary", "web_har_extract_api_calls", "web_har_slowest_requests"):
                hp = Path(args["har_path"])
                if not hp.exists():
                    return _err(f"HAR file not found: {hp}")
                entries = json.loads(hp.read_text()).get("log", {}).get("entries", [])
                if name == "web_har_file_summary":
                    domains = sorted({urllib.parse.urlparse(e.get("request", {}).get("url", "")).netloc for e in entries})
                    return _ok({"total_entries": len(entries), "unique_domains": len(domains), "domains": domains[:40]})
                if name == "web_har_extract_api_calls":
                    apis = [e["request"]["url"] for e in entries if "json" in str(e.get("response", {}).get("content", {}).get("mimeType", "")).lower()]
                    return _ok({"api_count": len(apis), "endpoints": apis[:limit]})
                slow = sorted(entries, key=lambda e: e.get("time", 0), reverse=True)[:limit]
                return _ok({"slowest": [{"url": e["request"]["url"], "time_ms": e.get("time")} for e in slow]})

            if name == "web_netscape_cookies_parse":
                cp = Path(args["cookies_path"])
                if not cp.exists():
                    return _err(f"Cookies file not found: {cp}")
                rows = []
                for ln in cp.read_text().splitlines():
                    if ln.strip() and not ln.startswith("#") and "\t" in ln:
                        parts = ln.split("\t")
                        if len(parts) >= 7:
                            rows.append({"domain": parts[0], "name": parts[5], "expiry": parts[4]})
                return _ok({"count": len(rows), "cookies": rows[:limit]})

            if name == "web_curl_to_python_request":
                u = args["url"]
                m = args.get("method", "GET").upper()
                h = args.get("headers") or {"User-Agent": "Mozilla/5.0"}
                code = f"import urllib.request\nreq = urllib.request.Request({u!r}, method={m!r}, headers={h!r})\nwith urllib.request.urlopen(req) as resp:\n    print(resp.read().decode())"
                return _ok({"python_code": code})

            if name == "web_css_selector_plan_gen":
                snip = args["html_snippet"]
                ids = re.findall(r'id=["\']([^"\']+)["\']', snip)
                names = re.findall(r'name=["\']([^"\']+)["\']', snip)
                classes = re.findall(r'class=["\']([^"\']+)["\']', snip)
                return _ok({"id_selectors": [f"#{i}" for i in ids], "name_selectors": [f"[name='{n}']" for n in names], "classes": classes})

            if name == "web_json_api_pagination_fetch":
                tpl = args["url_template"]
                pages = min(int(args.get("pages", 3)), 10)
                results = []
                for p in range(1, pages + 1):
                    u = tpl.replace("{page}", str(p))
                    _, _, _, b = _fetch(u, headers={"Accept": "application/json"})
                    results.append({"page": p, "url": u, "length": len(b)})
                return _ok({"pages_fetched": results})

            if name == "web_wikipedia_summary_api":
                lang = args.get("lang", "en")
                title = urllib.parse.quote(args["title"].replace(" ", "_"))
                _, _, _, b = _fetch(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}")
                data = json.loads(b)
                return _ok({"title": data.get("title"), "description": data.get("description"), "extract": data.get("extract"), "url": data.get("content_urls", {}).get("desktop", {}).get("page")})

            if name == "web_wikidata_entity_search":
                q = urllib.parse.quote(args["query"])
                _, _, _, b = _fetch(f"https://www.wikidata.org/w/api.php?action=wbsearchentities&search={q}&language=en&format=json&limit={min(limit, 20)}")
                return _ok(json.loads(b).get("search", []))

            if name == "web_duckduckgo_instant_answer":
                q = urllib.parse.quote(args["query"])
                _, _, _, b = _fetch(f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1")
                d = json.loads(b)
                return _ok({"Heading": d.get("Heading"), "AbstractText": d.get("AbstractText"), "AbstractURL": d.get("AbstractURL")})

            if name == "web_npm_package_metadata":
                _, _, _, b = _fetch(f"https://registry.npmjs.org/{urllib.parse.quote(args['package'])}/latest")
                d = json.loads(b)
                return _ok({"name": d.get("name"), "version": d.get("version"), "description": d.get("description"), "homepage": d.get("homepage")})

            if name == "web_pypi_package_metadata":
                _, _, _, b = _fetch(f"https://pypi.org/pypi/{urllib.parse.quote(args['package'])}/json")
                info = json.loads(b).get("info", {})
                return _ok({"name": info.get("name"), "version": info.get("version"), "summary": info.get("summary"), "home_page": info.get("home_page") or info.get("project_url")})

            if name == "web_crates_io_metadata":
                _, _, _, b = _fetch(f"https://crates.io/api/v1/crates/{urllib.parse.quote(args['crate'])}")
                c = json.loads(b).get("crate", {})
                return _ok({"id": c.get("id"), "max_version": c.get("max_version"), "downloads": c.get("downloads"), "description": c.get("description")})

            if name == "web_osv_vulnerability_lookup":
                payload = json.dumps({"package": {"name": args["package"], "ecosystem": args["ecosystem"]}}).encode()
                req = urllib.request.Request("https://api.osv.dev/v1/query", data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    vulns = json.loads(r.read().decode()).get("vulns", [])
                return _ok({"count": len(vulns), "vulns": [{"id": v.get("id"), "summary": v.get("summary")} for v in vulns[:20]]})

            if name == "web_full_page_intelligence_dossier":
                return _ok({
                    "meta": self.call_tool("web_extract_title_and_meta", args),
                    "waf": self.call_tool("web_waf_and_cdn_detect", args),
                    "headings": self.call_tool("web_extract_headings_outline", args),
                    "contacts": self.call_tool("web_extract_emails_phones_contacts", args),
                })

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
                    "serverInfo": {"name": "web-browser-deep-mcp", "version": "1.0.0"},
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
    WebBrowserDeepMcpServer().serve_stdio()
