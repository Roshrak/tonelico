---
name: screen-region-ocr-automation
description: "Capture Wayland screenshots and read GUI text via PaddleOCR."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [screenshot, grim, ocr, computer-use, vision]
---

# Screen Capture & Live GUI OCR Automation

## When to Use
- Reading text from a desktop window, dialog box, game HUD, or image-based UI where accessibility tree nodes are unavailable.

## Tools & MCP Integration
- `mcp_desktop_computer_use_mcp_cu_take_screenshot`: Captures full screen or `X,Y WxH` region via `grim`.
- `mcp_desktop_computer_use_mcp_cu_screenshot_ocr`: Captures screenshot and immediately extracts all visible text lines via PaddleOCR.
- `vision_analyze`: Inspects the captured PNG visually with optional pixel region cropping.

## Procedure
1. First check whether `cu desktop windows`, `cu desktop state`, app logs, or DOM (`cu browser text`/`eval`) can answer the question without ANY screenshot.
2. If screen text is genuinely unreadable via IPC/logs, focus the target window (`cu desktop focus`) and run local OCR (`cu desktop screenshot <path> --window <title> --ocr` or `paddleocr`).
3. Only call `vision_analyze` as an absolute last resort for non-text visual layout/icons — single serialized call, downscaled JPEG (`<=1280px`), strictly via `aistudio2api` (`https://aistudio.hh18.dpdns.org/v1`) or local `:8007` (NEVER `agy.hh18.dpdns.org`).
4. Ground your next GUI click or keystroke in the exact extracted coordinates/text.

## Verification
- Screenshot file exists in `/home/aesc/.hermes/cache/scratch/` and extracted OCR text is non-empty.
