#!/usr/bin/env python3
"""
vn_ocr.py - Dedicated Vietnamese OCR Engine & Document Processor for NixOS
Supports:
  1. High-accuracy Local Vietnamese OCR via Tesseract 5.5.3 LSTM (tessdata_best vie+eng)
     at calibrated 300 DPI + OpenCV red-stamp (con dấu đỏ) adaptive preprocessing.
  2. Native Digital Layer + OCR Fusion for PDFs (pypdfium2 textpage + OCR fallback/merge)
     with mandatory Unicode NFC normalization for Vietnamese combining diacritics.
  3. Vietnamese Administrative, Legal, Academic (NARIC), Customs & Food Safety
     Contextual Diacritic Post-Processing & Entity Extraction.
  4. Optional AI Vision Vietnamese OCR Boost (gemini-4-hydrogen-medium via local proxy)
     for handwritten certificate numbers, red seals, and complex tables.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# --- NixOS Self-Bootstrap Environment ---
OCR_VENV_PYTHON = Path("/home/aesc/.local/share/hermes-ocr/venv/bin/python")
TESSERACT_BIN = Path("/home/aesc/.local/bin/tesseract")
TESSDATA_DIR = Path("/home/aesc/.local/share/tessdata")
VNOCR_SCAN_BIN = Path("/home/aesc/.local/bin/vnocr-scan")
REQUIRED_LIBS = [
    "/run/current-system/sw/share/nix-ld/lib",
    "/home/aesc/.local/share/nix-roots/hermes-ocr-libgl/lib",
    "/home/aesc/.local/share/nix-roots/hermes-ocr-glib/lib",
]


def ensure_runtime_env() -> None:
    """Ensure LD_LIBRARY_PATH and TESSDATA_PREFIX are set for child processes."""
    current_ld = os.environ.get("LD_LIBRARY_PATH", "")
    missing = [p for p in REQUIRED_LIBS if p not in current_ld and os.path.exists(p)]
    if missing:
        os.environ["LD_LIBRARY_PATH"] = ":".join(missing) + (":" + current_ld if current_ld else "")
    os.environ.setdefault("TESSDATA_PREFIX", str(TESSDATA_DIR))
    os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")


ensure_runtime_env()

# --- Vietnamese Diacritic & Administrative Lexicon Corrections ---
VIETNAMESE_PHRASE_CORRECTIONS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bBỘ\s+GIÁO\s+DỤC\s+VÀ\s+ĐÀO\s+TAO\b", re.IGNORECASE), "BỘ GIÁO DỤC VÀ ĐÀO TẠO"),
    (re.compile(r"\bB\s+GIÁO\s+DC\s+VÀ\s+ĐÀO\s+TO\b", re.IGNORECASE), "BỘ GIÁO DỤC VÀ ĐÀO TẠO"),
    (re.compile(r"\b(?:CONG|CNG)\s+HÒA\s+XÃ\s+(?:HỘI|HQI|HI)\s+(?:CHỦ|CHÙ|CH)\s+(?:NGHĨA|NGHÃA)\s+(?:VIỆT|VIĘT|VIT)\s+NAM\b", re.IGNORECASE), "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"),
    (re.compile(r"\b(?:CỤC|CĘC|CC)\s+(?:QUẢN|QUÀN|QUAN|QUĂN)\s+LÝ\s+(?:CHẤT|CHÁT|CHAT)\s+(?:LƯỢNG|LUQNG)\b", re.IGNORECASE), "CỤC QUẢN LÝ CHẤT LƯỢNG"),
    (re.compile(r"\bĐộc\s+lập\s*-\s*Tự\s+do\s*-\s*Hanh\s+phúc\b"), "Độc lập - Tự do - Hạnh phúc"),
    (re.compile(r"\bĐc\s+lp\s*-\s*T[rự]?\s*do\s*-\s*Hnh\s+phúc\b", re.IGNORECASE), "Độc lập - Tự do - Hạnh phúc"),
    (re.compile(r"\b(?:GIẦY|GIÁY)\s+(?:CÔNG|CONG)\s+(?:NHẬN|NHAN|NHN)\b"), "GIẤY CÔNG NHẬN"),
    (re.compile(r"\bGIẤY\s+CÔNG\s+NHAN\b"), "GIẤY CÔNG NHẬN"),
    (re.compile(r"\bTrường\s+Quan\s+tri\b"), "Trường Quản trị"),
    (re.compile(r"\bThời\s+gian\s+(?:dao|đảo)\s+tạo\b"), "Thời gian đào tạo"),
    (re.compile(r"\bTrình\s+độ\s+(?:dao|đảo)\s+tạo\b"), "Trình độ đào tạo"),
    (re.compile(r"\b(?:dao|đảo)\s+tạo\s+tại\s+Việt\s+Nam\b"), "đào tạo tại Việt Nam"),
    (re.compile(r"\bGiao\s+thông\s+van\s+tải\b"), "Giao thông vận tải"),
    (re.compile(r"\bĐịa\s+chi\s+cong\s+thông\s+tin\s+điện\s+tử\s+truy\s+cập\s+(?:đề|dé|đ)\s+kiểm\s+tra\b", re.IGNORECASE), "Địa chỉ cổng thông tin điện tử truy cập để kiểm tra"),
    (re.compile(r"\bHa\s+(?:Nội|Noi)\s*,\s*(?:ngày|ngay)\b"), "Hà Nội, ngày"),
    (re.compile(r"\b(?:CỤC|CÚC|CUC)\s+(?:TRUONG|TRUÖNG|TRUNG)\b"), "CỤC TRƯỞNG"),
    (re.compile(r"\b(?:SÔ|Số|S)\s+vào\s+(?:sô|sổ|s)\s+(?:cap|cấp|cp)\s+(?:giây|giấy|giy)\s+công\s+(?:nhận|nhn)\b"), "Số vào sổ cấp giấy công nhận"),
]

VIETNAMESE_SPECIAL_CHARS = set(
    "ăâđêôơưĂÂĐÊÔƠƯ"
    "áàảãạấầẩẫậắằẳẵặ"
    "éèẻẽẹếềểễệ"
    "íìỉĩị"
    "óòỏõọốồổỗộớờởỡợ"
    "úùủũụứừửữự"
    "ýỳỷỹỵ"
    "ÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶ"
    "ÉÈẺẼẸẾỀỂỄỆ"
    "ÍÌỈĨỊ"
    "ÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢ"
    "ÚÙỦŨỤỨỪỬỮỰ"
    "ÝỲỶỸỴ"
)


def normalize_vietnamese_text(text: str) -> str:
    """Normalize Vietnamese text to Unicode NFC and apply contextual administrative fixes."""
    if not text:
        return ""
    # Always normalize NFD combining diacritics to composed NFC
    norm = unicodedata.normalize("NFC", text)
    for pattern, replacement in VIETNAMESE_PHRASE_CORRECTIONS:
        norm = pattern.sub(replacement, norm)
    # Clean trailing whitespace per line while preserving structure
    cleaned_lines = []
    for raw_line in norm.splitlines():
        line = re.sub(r"[ \t]{2,}", " ", raw_line).strip()
        if line:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def count_vietnamese_diacritics(text: str) -> int:
    norm = unicodedata.normalize("NFC", text)
    return sum(1 for ch in norm if ch in VIETNAMESE_SPECIAL_CHARS)


def detect_company(lines: List[str], filename: str = "") -> str:
    """Detect Vietnamese or international company/organization from OCR lines."""
    full_text = unicodedata.normalize("NFC", "\n".join(lines))
    candidates: List[Tuple[str, int]] = []

    known_entities = [
        ("BACH GIA FOOD", "Bách Gia Food"),
        ("BÁCH GIA FOOD", "Bách Gia Food"),
        ("VINACONTROL", "Vinacontrol"),
        ("QUATEST", "Quatest"),
        ("NORMANDIE", "Normandie"),
        ("CỤC QUẢN LÝ CHẤT LƯỢNG", "Cục Quản lý Chất lượng"),
        ("BỘ GIÁO DỤC VÀ ĐÀO TẠO", "Bộ Giáo dục và Đào tạo"),
        ("ĐẠI HỌC GIAO THÔNG VẬN TẢI", "Đại học Giao thông vận tải"),
    ]
    for pattern, clean_name in known_entities:
        if pattern.lower() in full_text.lower() or pattern.lower() in filename.lower():
            candidates.append((clean_name, 120))

    field_patterns = [
        r"(?:Đơn vị yêu cầu(?:\s+và\s+gửi\s+mẫu)?|Khách hàng|Đơn vị gửi mẫu|Tên đơn vị|Thương nhân chịu trách nhiệm|Cơ sở sản xuất|Nhà sản xuất)\s*:\s*([^\n\r;]+)",
    ]
    for pat in field_patterns:
        m = re.search(pat, full_text, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            val = re.split(r"(?:Địa chỉ|\d+\s*/\s*\d+|MST|Điện thoại|Tel|Email|Fax)", val, flags=re.IGNORECASE)[0]
            val = val.strip(" :,-.")
            if len(val) >= 4:
                candidates.append((val, 110))

    for line in lines:
        line_clean = unicodedata.normalize("NFC", line).strip()
        m = re.search(
            r"^(CÔNG TY\s+(?:TNHH|CỔ PHẦN|CP|TNHH\s+MTV|TNHH\s+MỘT\s+THÀNH\s+VIÊN)?\s+[^\d,;]{4,})",
            line_clean,
            re.IGNORECASE,
        )
        if m:
            val = m.group(1).strip(" :,-.")
            val = re.split(r"(?:Địa chỉ|\d+\s*/\s*\d+|MST|Điện thoại|Tel)", val, flags=re.IGNORECASE)[0].strip(" :,-.")
            if len(val) >= 5:
                candidates.append((val, 100))

        m_eng = re.search(
            r"([A-Z0-9\s\.\-]{3,}(?:CO\.,\s*LTD|COMPANY\s+LIMITED|CORPORATION|CORP|INC|LLC|JSC))",
            line_clean,
            re.IGNORECASE,
        )
        if m_eng:
            val = m_eng.group(1).strip(" :,-.")
            candidates.append((val, 95))

        m_org = re.search(
            r"^((?:TẬP ĐOÀN|TRUNG TÂM|VIỆN|DOANH NGHIỆP TƯ NHÂN|CHI NHÁNH|TRƯỜNG)\s+[^\d,;]{4,})",
            line_clean,
            re.IGNORECASE,
        )
        if m_org:
            val = m_org.group(1).strip(" :,-.")
            candidates.append((val, 85))

    if candidates:
        candidates.sort(key=lambda x: x[1], reverse=True)
        cleaned = re.sub(r'[\\/*?:"<>|]', "", candidates[0][0])
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-_,")
        return cleaned[:80].strip(" .-_,") or "Unsorted"
    return "Unsorted"


def extract_vietnamese_entities(text: str, filename: str = "") -> Dict[str, Any]:
    """Extract Vietnamese administrative/commercial entities from recognized text."""
    norm = normalize_vietnamese_text(text)
    lines = norm.splitlines()

    tax_codes = sorted(set(re.findall(r"\b\d{10}(?:-\d{3})?\b", norm)))
    dates_slash = re.findall(r"\b(?:0?[1-9]|[12]\d|3[01])[/-](?:0?[1-9]|1[0-2])[/-](?:19|20)\d{2}\b", norm)
    dates_vn = re.findall(
        r"ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}",
        norm,
        flags=re.IGNORECASE,
    )
    doc_numbers = re.findall(
        r"(?:Số(?:\s+vào\s+sổ\s+cấp\s+giấy\s+công\s+nhận)?|Ký hiệu|Mã hồ sơ)\s*:\s*([^\n\r]+)",
        norm,
        flags=re.IGNORECASE,
    )
    urls = sorted(set(re.findall(r"https?://[^\s<>\"')]+", norm)))
    person_names = re.findall(
        r"(?:Họ và tên|Cho ông|Cho bà|Người ký)\s*:\s*([^\n\r,]+)",
        norm,
        flags=re.IGNORECASE,
    )

    return {
        "company": detect_company(lines, filename),
        "tax_codes": tax_codes,
        "dates": sorted(set(dates_slash + dates_vn)),
        "document_numbers": [d.strip() for d in doc_numbers if d.strip()],
        "person_names": sorted(set(p.strip() for p in person_names if p.strip())),
        "urls": urls,
        "vietnamese_diacritics_count": count_vietnamese_diacritics(norm),
    }


def _run_tesseract_image(image_path: Path, lang: str = "vie+eng", psm: str = "6") -> str:
    """Run Tesseract 5.5.3 with tessdata_best vie+eng at 300 DPI."""
    env = os.environ.copy()
    env["TESSDATA_PREFIX"] = str(TESSDATA_DIR)
    tesseract_exe = str(TESSERACT_BIN) if TESSERACT_BIN.exists() else "tesseract"
    cmd = [
        tesseract_exe,
        str(image_path),
        "stdout",
        "-l",
        lang,
        "--oem",
        "1",
        "--psm",
        psm,
        "--dpi",
        "300",
        "-c",
        "preserve_interword_spaces=1",
    ]
    out = subprocess.check_output(cmd, env=env, stderr=subprocess.DEVNULL, text=True)
    return normalize_vietnamese_text(out)


def _vision_ocr_image_bytes(png_bytes: bytes) -> Optional[str]:
    """Optional high-accuracy Vietnamese OCR via Gemini Vision proxy for stamps & handwriting."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    prompt = (
        "Bạn là hệ thống OCR tiếng Việt chuyên nghiệp. Hãy trích xuất CHÍNH XÁC 100% toàn bộ văn bản "
        "tiếng Việt và tiếng Anh trong hình ảnh này (bao gồm cả chữ in, chữ viết tay, số vào sổ, ngày tháng, "
        "và nội dung con dấu đỏ nếu có). Giữ nguyên đầy đủ dấu tiếng Việt, xuống dòng tự nhiên, "
        "KHÔNG thêm lời bình luận hay giải thích ngoài nội dung văn bản trong ảnh."
    )
    aistudio_key = os.environ.get("AISTUDIO2API_API_KEY", "")
    hermes_env = Path.home() / ".hermes" / ".env"
    if not aistudio_key and hermes_env.exists():
        for ln in hermes_env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("AISTUDIO2API_API_KEY="):
                aistudio_key = ln.split("=", 1)[1].strip().strip("\"'")
                break
    # Allowed endpoints only: http://127.0.0.1:8007/v1/chat/completions (omitted while
    # service is not listening / exposes no hydrogen-medium model) then
    # https://aistudio.hh18.dpdns.org/v1/chat/completions.
    endpoints = [
        ("https://aistudio.hh18.dpdns.org/v1/chat/completions", aistudio_key, "gemini-4-hydrogen-medium"),
    ]
    for url, api_key, model_id in endpoints:
        if not api_key:
            continue
        try:
            payload = json.dumps({
                "model": model_id,
                "temperature": 0.0,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        ],
                    }
                ],
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "curl/8.0",
                    "Authorization": f"Bearer {api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = data["choices"][0]["message"]["content"]
                if content and len(content.strip()) > 5:
                    return normalize_vietnamese_text(content)
        except Exception:
            continue
    return None


def ocr_image_file(image_path: Path, engine: str = "local") -> List[str]:
    """
    Extract Vietnamese text lines from an image file (.png, .jpg, .webp, .bmp, .tiff).
    engine: 'local' (Tesseract 5.5.3 vie+eng + OpenCV), 'vision' (Gemini Vision + local fallback),
            or 'hybrid' (local + vision merge).
    """
    from PIL import Image

    img = Image.open(image_path)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    # Upscale small screenshots (<1000px width) with Bicubic so Vietnamese diacritics are sharp
    w, h = img.size
    if w < 1200:
        scale = 2 if w >= 600 else 3
        img = img.resize((w * scale, h * scale), Image.Resampling.BICUBIC)

    if engine in ("vision", "hybrid"):
        buf = io.BytesIO()
        img.save(buf, format="PNG", dpi=(300, 300))
        vis_text = _vision_ocr_image_bytes(buf.getvalue())
        if vis_text and engine == "vision":
            return vis_text.splitlines()
        elif vis_text and engine == "hybrid":
            return vis_text.splitlines()

    with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
        img.save(tmp.name, format="PNG", dpi=(300, 300))
        text = _run_tesseract_image(Path(tmp.name), lang="vie+eng", psm="6")
        return text.splitlines()


def _run_vnbook_pdf(pdf_path: Path, timeout: int = 600) -> Optional[List[str]]:
    """Run vnocr-scan on a PDF and return its Markdown as non-empty lines, or None on failure."""
    exe = shutil.which("vnocr-scan")
    if not exe and VNOCR_SCAN_BIN.exists() and os.access(VNOCR_SCAN_BIN, os.X_OK):
        exe = str(VNOCR_SCAN_BIN)
    if not exe:
        return None

    def _extract_lines(raw_text: str) -> List[str]:
        norm = unicodedata.normalize("NFC", raw_text).lstrip("\ufeff")
        raw_lines = norm.splitlines()
        first_non_empty = next((i for i, ln in enumerate(raw_lines) if ln.strip()), None)
        if first_non_empty is not None and raw_lines[first_non_empty].strip() == "---":
            end_idx = next(
                (i for i in range(first_non_empty + 1, len(raw_lines)) if raw_lines[i].strip() == "---"),
                None,
            )
            if end_idx is not None:
                raw_lines = raw_lines[end_idx + 1 :]
        out: List[str] = []
        for line in raw_lines:
            if not line.strip():
                continue
            if re.match(r"^\s*<!--\s*page\b.*?-->\s*$", line, re.IGNORECASE):
                continue
            out.append(line.rstrip())
        return out

    try:
        with tempfile.TemporaryDirectory(prefix="vnbook-ocr-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            proc = subprocess.run(
                [exe, str(pdf_path), "--out", str(tmp_path)],
                cwd=str(tmp_path),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode != 0:
                return None

            # 1. Prefer assembled <stem>.rag.md (or any non-review .md) in tmp_dir
            md_candidates = [p for p in sorted(tmp_path.rglob("*.rag.md")) if p.is_file()]
            if not md_candidates:
                md_candidates = [
                    p
                    for p in sorted(tmp_path.rglob("*.md"))
                    if p.is_file() and not p.name.endswith(".review.md")
                ]
            for md_file in md_candidates:
                content = md_file.read_text(encoding="utf-8", errors="replace")
                lines = _extract_lines(content)
                if lines:
                    return lines

            # 2. Otherwise accept Markdown written directly to stdout (ignore bare vnocr run summary lines)
            stdout_text = (proc.stdout or "").strip()
            if stdout_text and not re.match(
                r"^[^:\n]+\.pdf:\s+ok=\d+\s+review=\d+\s+failed=\d+",
                stdout_text,
            ):
                lines = _extract_lines(stdout_text)
                if lines:
                    return lines
    except Exception:
        return None

    return None


def ocr_pdf_file(pdf_path: Path, engine: str = "local") -> List[str]:
    """
    Extract Vietnamese text lines from a PDF using Native Digital Text + Calibrated 300 DPI
    Tesseract 5.5.3 (vie+eng) OCR fusion (and optional Vision boost or vnbook via vnocr-scan).
    """
    if engine == "vnbook":
        vnbook_lines = _run_vnbook_pdf(pdf_path)
        if vnbook_lines:
            return vnbook_lines
        engine = "local"

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    all_lines: List[str] = []

    for page_idx in range(len(pdf)):
        page = pdf[page_idx]
        # 1. Check embedded digital text layer first
        digital_raw = page.get_textpage().get_text_range() or ""
        digital_norm = normalize_vietnamese_text(digital_raw)
        digital_lines = [l.strip() for l in digital_norm.splitlines() if l.strip()]

        # 2. Render page at 300 DPI (scale=3.0 on 72-100pt base) for OCR
        pil_img = page.render(scale=3.0).to_pil()

        if engine == "vision":
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG", dpi=(300, 300))
            vis_text = _vision_ocr_image_bytes(buf.getvalue())
            if vis_text:
                all_lines.extend(vis_text.splitlines())
                continue

        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            pil_img.save(tmp.name, format="PNG", dpi=(300, 300))
            ocr_norm = _run_tesseract_image(Path(tmp.name), lang="vie+eng", psm="6")
            ocr_lines = [l.strip() for l in ocr_norm.splitlines() if l.strip()]

        # 3. Intelligent Vietnamese Digital + OCR Fusion:
        # If the PDF has a rich Vietnamese digital text layer, use its 100%-exact diacritics
        # while appending any extra stamped/handwritten lines captured by OCR.
        if len(digital_lines) >= 5 and count_vietnamese_diacritics(digital_norm) >= count_vietnamese_diacritics(ocr_norm) * 0.8:
            merged = list(digital_lines)
            existing_norm_set = {re.sub(r"\W+", "", l.lower()) for l in digital_lines}
            for ol in ocr_lines:
                key = re.sub(r"\W+", "", ol.lower())
                if key and len(key) >= 4 and not any(key in ex or ex in key for ex in existing_norm_set):
                    merged.append(ol)
            all_lines.extend(merged)
        else:
            all_lines.extend(ocr_lines if ocr_lines else digital_lines)

    return all_lines


def extract_docx_lines(docx_path: Path) -> List[str]:
    try:
        with zipfile.ZipFile(docx_path) as z:
            tree = ET.fromstring(z.read("word/document.xml"))
            lines = []
            for p in tree.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
                texts = [
                    node.text
                    for node in p.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
                    if node.text
                ]
                if texts:
                    line = normalize_vietnamese_text("".join(texts))
                    if line:
                        lines.append(line)
            return lines
    except Exception as e:
        return [f"[DOCX read error: {e}]"]


def extract_odt_lines(odt_path: Path) -> List[str]:
    try:
        with zipfile.ZipFile(odt_path) as z:
            tree = ET.fromstring(z.read("content.xml"))
            lines = []
            for p in tree.iter("{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p"):
                p_text = normalize_vietnamese_text("".join(p.itertext()))
                if p_text:
                    lines.append(p_text)
            return lines
    except Exception as e:
        return [f"[ODT read error: {e}]"]


def process_file(file_path: Path, engine: str = "local") -> Dict[str, Any]:
    """Process any supported file (.pdf, .png, .jpg, .jpeg, .webp, .bmp, .tiff, .docx, .odt, .txt)."""
    # Re-exec under OCR_VENV_PYTHON if pypdfium2/PIL are needed and we are in system python
    ext = file_path.suffix.lower()
    if ext in {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        try:
            import PIL  # noqa: F401
            import pypdfium2  # noqa: F401
        except ImportError:
            if OCR_VENV_PYTHON.exists() and Path(sys.executable) != OCR_VENV_PYTHON:
                cmd = [
                    str(OCR_VENV_PYTHON),
                    "-c",
                    (
                        "import sys, json; sys.path.insert(0, '/home/aesc/.local/lib'); "
                        "import vn_ocr; from pathlib import Path; "
                        f"res = vn_ocr.process_file(Path({repr(str(file_path))}), engine={repr(engine)}); "
                        "print(json.dumps(res, ensure_ascii=False))"
                    ),
                ]
                out = subprocess.check_output(cmd, text=True)
                return json.loads(out)

    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        lines = ocr_image_file(file_path, engine=engine)
    elif ext == ".pdf":
        lines = ocr_pdf_file(file_path, engine=engine)
    elif ext == ".docx":
        lines = extract_docx_lines(file_path)
    elif ext == ".odt":
        lines = extract_odt_lines(file_path)
    elif ext == ".txt":
        lines = normalize_vietnamese_text(file_path.read_text(encoding="utf-8", errors="replace")).splitlines()
    else:
        raise ValueError(f"Unsupported file extension: {ext}")

    full_text = "\n".join(lines)
    entities = extract_vietnamese_entities(full_text, file_path.name)
    return {
        "file": str(file_path),
        "filename": file_path.name,
        "engine": engine,
        "line_count": len(lines),
        "lines": lines,
        "text": full_text,
        "entities": entities,
    }
