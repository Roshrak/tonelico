---
name: defuddle
description: "Use when extracting clean reader-mode markdown or JSON from web pages or HTML via the pinned Defuddle CLI."
category: web
platforms: [linux]
metadata:
  hermes:
    tags: [web, markdown, extraction, defuddle, cu-browser]
    related_skills: [computer-use-router, blocked-page-recovery]
---

# Defuddle Web Extractor

Extract primary article/page content into clean markdown or JSON using the locally pinned `defuddle@0.19.13` CLI, avoiding unpinned `npx` downloads and token-heavy HTML boilerplate.

## Installation (Pinned, NixOS-Safe)

Installed pinned under `~/.local/share/defuddle` with lifecycle scripts disabled and linked at `/home/aesc/.local/bin/defuddle`:

```bash
npm install --prefix ~/.local/share/defuddle --ignore-scripts --save-exact defuddle@0.19.13
ln -sfn ~/.local/share/defuddle/node_modules/.bin/defuddle ~/.local/bin/defuddle
```

Always invoke `defuddle` (or `/home/aesc/.local/bin/defuddle`). Never use unpinned `npx defuddle`.

## Core Commands

### 1. Extract a Public URL to Markdown
```bash
defuddle parse "https://example.com" --markdown
```

### 2. Extract and Save to a File (or JSON / Frontmatter)
```bash
defuddle parse "https://example.com" --markdown --frontmatter --output cleaned_page.md
defuddle parse "https://example.com" --json
```

### 3. Parse Local HTML or Stdin
```bash
defuddle parse /path/to/page.html --markdown
cat /path/to/page.html | defuddle parse - --markdown
```

### 4. Custom User-Agent (for simple 403s)
```bash
defuddle parse "https://example.com" --markdown --user-agent "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
```

## Rendered / JS-Heavy Pages (`cu browser` Default Chromium)

When a page requires JavaScript execution, hydration, or an authenticated browser context, render it first with `~/computer-use/bin/cu browser` (default Chromium engine) and pipe the DOM into `defuddle`:

```bash
~/computer-use/bin/cu browser goto "https://example.com"
~/computer-use/bin/cu browser eval "document.documentElement.outerHTML" \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["value"])' \
  | defuddle parse - --markdown
~/computer-use/bin/cu browser stop
```
