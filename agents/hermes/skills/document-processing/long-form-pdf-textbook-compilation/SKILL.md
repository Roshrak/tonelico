---
name: long-form-pdf-textbook-compilation
description: "Use when compiling or editing multi-chapter PDF books."
version: 0.1.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [pdf, textbook, markdown, chromium, synthesis, multi-chapter, verification]
    related_skills: [pdf, pdf-table-form-processor, vietnamese-document-ocr]
---

# Long-Form Multi-Chapter PDF Textbook Compilation

Compile, extend, and refactor comprehensive multi-chapter Markdown-to-PDF textbooks and legal/technical manuals from large document corpora using streaming high-reasoning LLMs, deterministic pre-render linting, headless Chromium `--print-to-pdf`, and full-PDF verification.

## When to Use

- Building a multi-chapter textbook, training manual, or reference compendium (dozens to hundreds of pages) from a directory of local statutes, docs, and supplemental web sources.
- Adding new chapters or refactoring scope/terminology across an existing multi-chapter book before re-exporting PDF.
- **Don't use for:** short 1–2 page reports, AcroForm generation/filling, or merging/splitting existing PDFs (use `pdf`); or extracting tables from existing PDFs to DOCX/CSV (use `pdf-table-form-processor`).

## Prerequisites

- Python venv with `markdown-it-py`, `mdit-py-plugins`, and `pypdf`.
- Poppler CLI tools (`pdftotext`, `pdftoppm`) and headless `chromium` for HTML-to-PDF printing.
- A streaming chat-completions endpoint (`stream: true`) for long-chapter generation and parallel chunk refactoring.

## Procedure

1. **Prepare and Deduplicate the Source Corpus (`prepared_sources/`):**
   - Extract heterogeneous source files (`.pdf`, `.docx`, `.xlsx`, `.html`, `.md`, `.txt`) into clean plain text in a staging workspace before prompting.
   - When gathering supplemental primary texts, fetch structured HTML/text pages directly and parse complex HTML tables with Python `HTMLParser` into compact digests; check PDFs with `pdftotext` and rasterize image-only scans via `pdftoppm -png -r 200` + `vision_analyze` so empty text layers are never mistaken for blank documents.
   - *Done when* every required source exists as clean, deduplicated text in `prepared_sources/`.

2. **Generate Chapters with Streaming Continuation:**
   - Generate each chapter (plus a global overview once chapter structure settles) via streaming SSE calls, keeping source payloads scoped to that chapter's domain.
   - Run an automated completeness check on each chapter (detecting abrupt trailing lines, missing concluding case studies/Q&A sections, or missing planned subsections) and invoke continuation prompts anchored at the last complete heading until every section finishes cleanly.
   - *Done when* every planned chapter ends with a complete concluding section and matches the target outline.

3. **Refactor Scope Across the Whole Corpus (When Generalizing or Removing Terms):**
   - Never limit a scope change to the dedicated chapter alone; earlier chapters and overviews frequently bake project names, site codes, or specific locations into examples and case studies.
   - Audit **every** file (`00_overview.md`, all chapter files, and the PDF renderer's cover/metadata strings) with case-insensitive regex for the retired terms, acronyms, project codes, and coupled geographic names.
   - Split affected chapters on `##`/`###` boundaries and **group each Case Study prompt together with its adjacent Solution/Analysis subsection** inside a single rewrite chunk — rewriting them separately causes company names, calculated figures, and distances to diverge between problem and answer.
   - Cache every rewritten chunk to disk before parallel execution (`clean_cache/<stem>_<start>_<end>.md`), reject and retry any worker response that still matches the retired-term regex, and assert identical `##`/`###` heading counts (`before == after`) after reassembly.
   - *Done when* full-corpus regex across all Markdown and build scripts returns zero retired matches and heading counts remain intact.

4. **Lint Markdown, Tables, Math, and Scripts Before Rendering:**
   Run a deterministic Python validator across all chapters before invoking Chromium, aborting on any failure:
   - **Stray non-target-script characters:** Scan for unintended foreign blocks (e.g. Cyrillic `[\u0400-\u04FF]`, CJK `[\u4e00-\u9fff]`, Hangul `[\uac00-\ud7af]`) — multilingual reasoning models occasionally emit stray foreign tokens inside technical prose.
   - **Table column parity:** Verify every Markdown table row has identical column counts; replace any literal `|` inside inline code cells with `<code>...&#124;...</code>` (not raw backticks) because Markdown-It splits unescaped `|` inside backtick spans within table rows into extra columns.
   - **Balanced fences and math:** Assert even counts of triple-backtick code fences and even non-escaped inline `$` counts per line.
   - **TOC and page-layout hygiene:** Use `html.unescape` when extracting TOC titles from rendered HTML headings, mark the TOC heading as `<div class="toc-title">` rather than `<h1/h2>` so it never indexes itself, enforce `word-break: normal` on `table` cells, and size `.cover-page` explicitly to one `@page` height (`297mm` for A4) to prevent overflow onto page 2.
   - *Done when* the pre-render linter reports zero errors across every file.

5. **Render PDF via Headless Chromium and Verify Both Text Layer and Layout:**
   - Render Markdown → single HTML → PDF via headless `chromium --headless --print-to-pdf`.
   - Extract the entire compiled PDF text (`pdftotext <out.pdf> -`) and verify page count (`pypdf.PdfReader`), expected chapter headings, zero retired terms, and zero stray foreign-script characters in the final PDF itself.
   - Rasterize representative pages (cover, TOC edges, new chapter openings, dense multi-column tables, final page) via `pdftoppm -png` and inspect them with `vision_analyze` for clipping, broken columns, or page-break overflow.
   - *Done when* `pdftotext` assertions show zero violations and visual inspection passes on cover, TOC, tables, and final page.

## Pitfalls

- **Assuming a chapter rewrite removed a retired term everywhere:** Shared overview tables, cover metadata, and cross-chapter case studies often retain the old framing; always grep all source files and the final `pdftotext` stream rather than trusting per-chapter edits.
- **Splitting Case Studies from their Solutions during parallel rewrites:** Rewriting the problem and solution chunks independently causes entity names and numeric assumptions to disagree; always merge paired problem/solution chunks before sending to the model.
- **Unescaped pipes inside inline backtick code in Markdown tables:** Markdown-It parses `|` inside backticks as a cell separator, silently shifting trailing columns; rewrite table-cell inline code containing `|` to HTML `<code>...&#124;...</code>`.
- **Relying on `file_size` or text-only checks for dense HTML-to-PDF builds:** CSS wrapping bugs (such as split columns or 2-page cover overflow) are invisible in Markdown diffs; always spot-check rasterized pages with `vision_analyze` after the final render.

## Verification

- [ ] Every chapter file and renderer config passes the pre-render lint (0 retired terms, 0 stray foreign-script chars, 0 table-column mismatches, balanced fences and `$` delimiters).
- [ ] Heading counts (`#`–`###`) remain preserved across any refactoring pass.
- [ ] `pdftotext <out.pdf> -` confirms expected chapter titles are present and retired terms / stray scripts equal `0`.
- [ ] `vision_analyze` on rendered PNGs of the cover, TOC, dense tables, and last page shows clean wrapping and zero clipping.
