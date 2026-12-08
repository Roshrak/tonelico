---
name: agy-document-study-orchestration
description: "Ingest docs and run Study Herd via AGY Control MCP."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [agy-control, study-herd, document-ingest, evidence-search, teaching, pdf]
    category: research
    related_skills: [teach, pdf-table-form-processor]
---

# AGY Document Corpus & Study Herd Orchestration

Use when ingesting local document corpora or running study sessions via AGY Control MCP (`mcp__agy_control__*`). Indexes PDFs/DOCX, locks page scopes, delegates extraction, and initializes Study Herd while respecting on-demand OCR gates.

## When to Use

- Ingesting a local directory of study/reference documents (`.pdf`, `.docx`, `.txt`, `.md`, `.html`) for grounded Q&A, exam prep, or multi-session teaching.
- Running `mcp__agy_control__agy_document_ingest`, `agy_scope_create`, `agy_evidence_search`, `agy_document_delegate`, or `agy_study_*` tools.

## Procedure

1. **Filter & Ingest Corpus (`mcp__agy_control__agy_document_ingest`):**
   - List all files in the target directory via `search_files(target="files")`.
   - Pass only supported extensions (`.pdf`, `.docx`, `.txt`, `.md`, `.html`) in `paths: [{source_id, path}]` to `mcp__agy_control__agy_document_ingest(collection_id=..., profile="study")`.
   - **Pitfall — Legacy `.doc` files:** Exclude `.doc` binary files from `agy_document_ingest` — `.doc` is unsupported by the ingest indexer and causes the entire ingest batch to fail; read `.doc` files directly with `read_file`.
   - Wait for completion with `mcp__agy_control__agy_wait(run_id=..., timeout_seconds=60)` and note the exact `page_count` returned for each `source_id`.

2. **Extract Embedded PDF Text When `read_file` Hits `NeedsOcrError`:**
   - **Pitfall — Sparse PDF cover pages trigger `NeedsOcrError`:** `read_file` on slide decks or manuals with sparse cover pages may return `NeedsOcrError` even when the rest of the PDF has a full text layer. When on-demand OCR is gated off, call `mcp__doc_scanner_mcp__doc_read_pdf_text(file_path=..., ocr_if_empty=False)` (or use `pypdfium2` in `execute_code`) to read the embedded text layer without launching OCR.

3. **Create Locked Scopes (`mcp__agy_control__agy_scope_create`):**
   - Call `mcp__agy_control__agy_scope_create(collection_id=..., profile="study", selectors=[{source_id, page_start: 1, page_end: <exact_page_count>}])`.
   - **Pitfall — Out-of-range `page_end`:** Never guess `page_end` (e.g. `60`); `agy_scope_create` rejects any `page_end` exceeding the indexed `page_count` of that `source_id`. Always use the exact `page_count` returned by `agy_wait` on the ingest run.

4. **Search Evidence & Delegate Clerical Extraction:**
   - Query indexed chunks via `mcp__agy_control__agy_evidence_search(collection_id=..., scope_id=..., query=..., mode="ordered_scope", limit=12, token_budget=8000)`.
   - When delegating clerical extraction via `mcp__agy_control__agy_document_delegate`, pass both `scope_id` and the `bundle_id` returned by `agy_evidence_search`, and set `role` strictly to one of the valid enums:
     `ocr-cleanup`, `transcript-cleanup`, `locator-map`, `table-normalize`, `field-extract`, `exam-transcribe`, `cross-source-align`, `contradiction-map`, or `coverage-check`.
   - **Pitfall — MCP burst rate limit:** Avoid firing more than 2–3 `agy_document_delegate` calls in a single parallel batch, as burst errors trigger a temporary client pause.

5. **Initialize & Track Study Herd Sessions (`mcp__agy_control__agy_study_*`):**
   - Before calling `mcp__agy_control__agy_study_session_start(subject_id=..., collection_id=..., scope_id=..., mode="teach-deep", commander_model=..., active_concept_ids=[...])`, ensure `/home/aesc/resources/study-herd/subjects/<subject_id>/` contains all three required metadata files:
     * `subject.yaml` (`subject`, `display_name`, `language`, `exam_policy.slides_are_exam_axis`, `learning_defaults.application_question_per_topic`)
     * `concept-map.json` (`{"subject": "<subject_id>", "concepts": [{"id": "...", "label": "...", "tier": "core"}]}`)
     * `source-manifest.yaml` (`subject: <subject_id>`, `sources: [{id, kind, include, path}]`)
   - Validate the active session with `mcp__agy_control__agy_study_preflight(session_id=...)` and inspect concept mastery with `mcp__agy_control__agy_study_progress(subject_id=...)` (note: `agy_study_progress` takes `subject_id`, not `session_id`).
   - Record user retrieval attempts via `mcp__agy_control__agy_study_record_attempt`.

## Verification

- [ ] `agy_document_ingest` succeeded for all supported files and legacy `.doc` files were read via `read_file`
- [ ] `agy_scope_create` used exact `page_count` bounds for each `source_id`
- [ ] `/home/aesc/resources/study-herd/subjects/<subject_id>/` has `subject.yaml`, `concept-map.json`, and `source-manifest.yaml` before `agy_study_session_start`
