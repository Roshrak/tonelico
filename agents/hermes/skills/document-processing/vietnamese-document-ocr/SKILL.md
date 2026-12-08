---
name: vietnamese-document-ocr
description: "Extract and clean Vietnamese/bilingual OCR text & entities."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [ocr, vietnamese, diacritics, entities, bilingual]
---

# Vietnamese & Bilingual Document OCR Processor

## When to Use
- Reading scanned Vietnamese administrative, legal, academic, or commercial documents where red stamps or scan noise affect diacritics.
- Extracting structured entities (Công ty, Mã số thuế, Số quyết định, Ngày ký, Người ký) from OCR transcripts.

## Tools & MCP Integration
- **Primary Vietnamese OCR App & CLI**: `/home/aesc/.local/bin/vn-ocr` (backed by `/home/aesc/.local/lib/vn_ocr.py`, Tesseract 5.5.3 LSTM `tessdata_best` `vie+eng` at 300 DPI + PDF Digital/OCR Fusion + Vietnamese Administrative Diacritic Normalizer + optional Gemini Vision `--engine vision`).
  - File/PDF/Folder OCR: `vn-ocr <path>` or `vn-ocr <path> --json`
  - Wayland Screen/Region Vietnamese OCR to Clipboard: `vn-ocr --region` or `vn-ocr --screen`
  - Wayland Clipboard Image Vietnamese OCR: `vn-ocr --clipboard`
- `mcp__doc_scanner_mcp__doc_ocr_file`: Runs `vn-ocr` on images/PDFs/DOCX/ODT and returns lines + Vietnamese entities.
- `mcp__doc_scanner_mcp__doc_detect_entities`: Extracts Vietnamese/English company names, 10/13-digit MST tax codes, dates, and URLs.
- `mcp__doc_scanner_mcp__doc_extract_tables_from_text`: Converts OCR lines into key-value pairs.
- `vision_analyze`: Inspects cropped regions (signatures, seals) when handwritten or stamped text needs visual verification.

## Procedure
1. Run `/home/aesc/.local/bin/vn-ocr <path> --json` or `mcp__doc_scanner_mcp__doc_ocr_file` (or read existing transcript from `~/scanned result/`).
2. For handwritten numbers, faded red seals (`con dấu đỏ`), or complex tables, run `/home/aesc/.local/bin/vn-ocr <path> --engine vision` or `vision_analyze`.
3. Extract entities and key-value fields with `mcp__doc_scanner_mcp__doc_detect_entities` and `mcp__doc_scanner_mcp__doc_extract_tables_from_text`.

## Verification
- All company names, tax codes, certificate numbers, and dates match the raw document evidence with zero fabricated fields.
