#!/usr/bin/env python3
"""
NOTE: Thin compatibility wrapper that delegates OCR to `ocr-router`
(/home/aesc/.local/bin/ocr-router) while preserving the legacy
`~/work files -> ~/scanned result` (+ `~/original file`) sorting flow.
Prefer invoking `ocr-router` directly for new workflows.

Scan Work Files - OCR & Company Sorting Tool
Scans all documents in ~/work files via ocr-router, extracts text,
detects company / organization names, moves original files into
~/original file/<YYYY-MM-DD>/ and writes OCR results into
~/scanned result/<YYYY-MM-DD>/<Company Name>/ with complete text transcripts.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

OCR_ROUTER_BIN = Path("/home/aesc/.local/bin/ocr-router")

DEFAULT_INPUT_DIR = Path("/home/aesc/work files")
DEFAULT_OUTPUT_DIR = Path("/home/aesc/scanned result")
DEFAULT_ORIGINAL_DIR = Path("/home/aesc/original file")

SUPPORTED_EXTS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff",
    ".docx", ".odt", ".txt", ".md",
}

ENGINE_TO_MODE = {
    "local": "local",
    "vnbook": "online",
    "online": "online",
    "auto": "auto",
}


def sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-_,")
    if len(cleaned) > 80:
        cleaned = cleaned[:80].strip(" .-_,")
    return cleaned or "Unsorted"


def _ocr_file_via_router(file_path: Path, engine: str) -> Dict[str, Any]:
    mode = ENGINE_TO_MODE.get(engine, "local")
    with tempfile.TemporaryDirectory(prefix="scan-work-router-") as tmp_out:
        cmd = [
            str(OCR_ROUTER_BIN),
            str(file_path),
            "--mode",
            mode,
            "--copy",
            "--output-root",
            tmp_out,
            "--json",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 and not proc.stdout.strip():
            raise RuntimeError((proc.stderr or f"ocr-router failed with exit {proc.returncode}").strip())
        items = json.loads(proc.stdout)
        if not items:
            raise RuntimeError("ocr-router returned no results")
        item = items[0]
        if "error" in item:
            raise RuntimeError(item["error"])
        out_dir = Path(item["output_dir"])
        meta = item.get("meta") or {}
        txt_path = out_dir / "result.txt"
        text = txt_path.read_text(encoding="utf-8", errors="replace").rstrip("\n") if txt_path.exists() else ""
        lines = text.splitlines() if text else []
        company = sanitize_folder_name(str(meta.get("company") or "Unsorted"))
        return {
            "lines": lines,
            "company": company,
            "meta": meta,
        }


def process_work_files(
    input_dir: Path = DEFAULT_INPUT_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    original_dir: Path = DEFAULT_ORIGINAL_DIR,
    copy_mode: bool = False,
    engine: str = "local",
) -> List[Dict[str, Any]]:
    input_dir = Path(input_dir).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    original_dir = Path(original_dir).expanduser().resolve()

    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    original_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS)

    if not files:
        print("📁 Thư mục [~/work files] hiện chưa có tài liệu nào cần quét.")
        print(f"👉 Hãy chép hoặc chuyển các tài liệu (ảnh, PDF, DOCX) vào: {input_dir}")
        print("👉 Sau đó nói 'scan my file' để tiến hành quét OCR.")
        return []

    today_str = datetime.now().strftime("%Y-%m-%d")
    orig_day_dir = original_dir / today_str
    orig_day_dir.mkdir(parents=True, exist_ok=True)

    result_day_dir = output_dir / today_str
    result_day_dir.mkdir(parents=True, exist_ok=True)

    print(f"🚀 Bắt đầu quét OCR {len(files)} tài liệu trong [{input_dir}]...")
    results: List[Dict[str, Any]] = []

    for file_path in files:
        print(f"\n🔍 Đang xử lý: {file_path.name}")
        try:
            routed = _ocr_file_via_router(file_path, engine=engine)
            lines = routed["lines"]
            detected_company = routed["company"]

            company_result_dir = result_day_dir / detected_company
            company_result_dir.mkdir(parents=True, exist_ok=True)

            dest_orig_file = orig_day_dir / file_path.name
            if dest_orig_file.exists() and not copy_mode:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                dest_orig_file = orig_day_dir / f"{file_path.stem}_{ts}{file_path.suffix}"

            ocr_text_file = company_result_dir / f"{file_path.stem}_ocr.txt"
            ocr_content = "--- OCR TRANSCRIPT ---\n"
            ocr_content += f"Original File: {file_path.name}\n"
            ocr_content += f"Detected Company: {detected_company}\n"
            ocr_content += f"Scan Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            ocr_content += f"Total Lines: {len(lines)}\n"
            ocr_content += f"Original Archived At: {dest_orig_file}\n"
            ocr_content += "----------------------\n\n"
            ocr_content += "\n".join(lines)
            ocr_text_file.write_text(ocr_content, encoding="utf-8")

            if copy_mode:
                shutil.copy2(file_path, dest_orig_file)
                action_verb = "Copied original to"
            else:
                shutil.move(str(file_path), str(dest_orig_file))
                action_verb = "Moved original to"

            print(f"  ✓ Nhận diện công ty: {detected_company}")
            print(f"  ✓ {action_verb}: {dest_orig_file}")
            print(f"  ✓ Kết quả OCR lưu tại: {ocr_text_file} ({len(lines)} dòng)")

            results.append(
                {
                    "file": file_path.name,
                    "company": detected_company,
                    "original_dest": str(dest_orig_file),
                    "ocr_txt": str(ocr_text_file),
                    "lines_count": len(lines),
                    "status": "success",
                }
            )
        except Exception as e:
            print(f"  ✗ Lỗi khi xử lý {file_path.name}: {e}")
            results.append(
                {
                    "file": file_path.name,
                    "error": str(e),
                    "status": "failed",
                }
            )

    print(f"\n🎉 Hoàn thành quét! Đã xử lý {len(results)} file.")
    print(f"📂 File gốc lưu tại: {orig_day_dir}")
    print(f"📂 Kết quả scan lưu tại: {result_day_dir}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan work files and sort by company via ocr-router.")
    parser.add_argument("input_dir_pos", nargs="?", default=None, help="Optional positional input folder override")
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT_DIR), help="Input folder to scan")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output sorted results folder")
    parser.add_argument("--original-dir", default=str(DEFAULT_ORIGINAL_DIR), help="Original files archive folder")
    parser.add_argument("--copy", action="store_true", help="Copy files instead of moving")
    parser.add_argument(
        "--engine",
        choices=["local", "vnbook", "auto", "online"],
        default="local",
        help="OCR mode: 'local' (default), 'vnbook'/'online', or 'auto' (via ocr-router)",
    )
    args = parser.parse_args()

    effective_input = Path(args.input_dir_pos) if args.input_dir_pos else Path(args.input_dir)
    process_work_files(
        input_dir=effective_input,
        output_dir=Path(args.output_dir),
        original_dir=Path(args.original_dir),
        copy_mode=args.copy,
        engine=args.engine,
    )


if __name__ == "__main__":
    main()
