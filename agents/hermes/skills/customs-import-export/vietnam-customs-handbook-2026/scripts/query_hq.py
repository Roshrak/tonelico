#!/usr/bin/env python3
"""Fast query helper for Vietnam Customs Knowledge Vault (~/.hermes/knowledge/nghiep-vu-hai-quan/)."""
from __future__ import annotations

import argparse
import pathlib
import re
import sqlite3
import sys
import unicodedata

KNOWLEDGE_DIR = pathlib.Path("/home/aesc/.hermes/knowledge/nghiep-vu-hai-quan")
DB_PATH = KNOWLEDGE_DIR / "hq_fts.db"
CHAPTERS_DIR = KNOWLEDGE_DIR / "chapters"
DOCS_DIR = pathlib.Path("/home/aesc/Documents/Nghiep-vu-Hai-quan")


def strip_vn(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def fts_sanitize(q: str) -> str:
    tokens = re.findall(r"[\w\d]+", q, flags=re.UNICODE)
    if not tokens:
        return q
    return " ".join(f'"{t}"' for t in tokens)


def cmd_search(args: argparse.Namespace) -> int:
    conn = sqlite3.connect(str(DB_PATH))
    has_plain = (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='docs_plain_fts'"
        ).fetchone()
        is not None
    )
    where_kind = "AND kind = ?" if args.kind else ""
    params_extra = [args.kind] if args.kind else []

    if has_plain and not args.exact_diacritics:
        table = "docs_plain_fts"
        q = fts_sanitize(strip_vn(args.query))
    else:
        table = "docs_fts"
        q = fts_sanitize(args.query)

    sql = f"""
        SELECT kind, source_name, locator, title, body
        FROM {table}
        WHERE {table} MATCH ? {where_kind}
        ORDER BY bm25({table})
        LIMIT ?
    """
    rows = conn.execute(sql, [q, *params_extra, args.limit]).fetchall()
    if not rows:
        print(f"No matches for: {args.query}")
        return 1

    # Always display original accented body from docs_fts
    for idx, (kind, src, loc, title, _) in enumerate(rows, 1):
        orig = conn.execute(
            "SELECT title, body FROM docs_fts WHERE kind=? AND source_name=? AND locator=?",
            (kind, src, loc),
        ).fetchone()
        orig_title = orig[0] if orig else title
        orig_body = orig[1] if orig else ""
        snippet = orig_body[: args.chars].strip()
        print(f"[{idx}] ({kind}) {src} [{loc}] — {orig_title}")
        print(snippet)
        print("-" * 70)
    return 0


def cmd_page(args: argparse.Namespace) -> int:
    conn = sqlite3.connect(str(DB_PATH))
    row = conn.execute(
        "SELECT title, body FROM docs_fts WHERE kind='pdf_page' AND locator=?",
        (f"page:{args.page}",),
    ).fetchone()
    if not row:
        print(f"Page {args.page} not found.")
        return 1
    print(f"=== {row[0]} ===")
    print(row[1])
    return 0


def cmd_section(args: argparse.Namespace) -> int:
    files = sorted(CHAPTERS_DIR.glob("*.md"))
    matches = [f for f in files if args.chapter.lower() in f.name.lower()]
    if not matches:
        print(f"No chapter matching '{args.chapter}'. Available: {[f.name for f in files]}")
        return 1
    target = matches[0]
    lines = target.read_text(encoding="utf-8").splitlines()
    pat = re.compile(args.pattern, re.IGNORECASE)
    pat_plain = strip_vn(args.pattern)
    found = 0
    for i, ln in enumerate(lines):
        if pat.search(ln) or pat_plain in strip_vn(ln):
            print(f">>> {target.name}:{i+1} {ln}")
            end = min(len(lines), i + 1 + args.lines)
            for j in range(i + 1, end):
                print(lines[j])
            print("=" * 70)
            found += 1
            if found >= args.max_hits:
                break
    if not found:
        print(f"Pattern '{args.pattern}' not found in {target.name}")
        return 1
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Query Vietnam Customs Knowledge Vault")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("search", help="Full-text search (accent-insensitive by default)")
    ps.add_argument("query")
    ps.add_argument("--kind", choices=["chapter_section", "original_doc", "pdf_page", "prepared_source"])
    ps.add_argument("--limit", type=int, default=5)
    ps.add_argument("--chars", type=int, default=900)
    ps.add_argument("--exact-diacritics", action="store_true")
    ps.set_defaults(func=cmd_search)

    pp = sub.add_parser("page", help="Read exact page of hq.pdf (1..765)")
    pp.add_argument("page", type=int)
    pp.set_defaults(func=cmd_page)

    psec = sub.add_parser("section", help="Read matching section inside chapters/*.md")
    psec.add_argument("chapter", help="Substring of chapter filename, e.g. '17' or '06_thong_tu'")
    psec.add_argument("pattern", help="Heading or regex/text to match")
    psec.add_argument("--lines", type=int, default=60)
    psec.add_argument("--max-hits", type=int, default=2)
    psec.set_defaults(func=cmd_section)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
