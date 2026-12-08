---
name: vietnam-customs-handbook-2026
description: "Use when answering VN customs, aviation, maritime, tax."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [customs, vietnam, aviation, maritime, tax, 2025-2026, hq-handbook]
    related_skills: [vietnam-customs-vnaccs, hs-code-tariff-classification, customs-post-clearance-audit, shipping-bill-of-lading-audit]
---

# Vietnam Customs & Logistics Master Handbook (2025–2027)

Complete authoritative knowledge base covering Vietnam Customs law, aviation customs, maritime customs, express courier, corporate/investment/commercial law, and tax law (2025–2027), grounded in 17 compiled chapters (765-page A4 `hq.pdf`), 75 primary legal/news/EY/Grant Thornton/VASEP documents, `00-SO-TAY-NGHIEP-VU-HAI-QUAN-HANG-KHONG.md`, `CV 12466/CHQ-GSQL`, and `CV 23007/CHQ-GSQL`.

## When to Use
- Any user question about Vietnam Customs procedures, deadlines, penalties, duty-free, valuation, e-customs (`TT 121/2025`), express (`TT 29/2025`), `QĐ 1966`, `CV 6330`, `CV 12466`.
- Aviation customs: `Luật HKDD 130/2025`, aircraft XNC (`NĐ 167`, `NĐ 336`, `TT 127/2026`, `CV 23007`), baggage (`QĐ 3280`, `NĐ 134`), VAT refund (`TT 84/2026`), off-airport cargo terminals (`57a`), API/PNR.
- Maritime customs: `BLHH VBHN 52`, ports/ICDs, `e-Manifest`, `B/L & Sea Waybill`, container 24m (`Đ.49`), ship supply (`Đ.60a`), `VASSCM` (`QĐ 2537`), transshipment (`Đ.44`/`51b`), transit (`Đ.43`/`51a`), ship-to-ship transfer.
- Tax, corporate, investment, commercial law: `Luật DN VBHN 67/2025` & `NĐ 168/2025` (BO), `Luật Đầu tư 143/2025`, `Luật Thương mại VBHN 113/2025`, `Luật QLT 108/2025`, `Luật TNDN 67/2025`, `Luật GTGT 48/2024`, `Luật TTĐB 66/2025`.
- Intake / quotation request checklists for customs procedures and domestic/international freight (`Huaxia Request` 8-point SOP + sign-off rules by `Mai Cong Luat`).

## Knowledge Storage & Fast Retrieval
- **Compiled PDF (765 pages, A4):** `/home/aesc/Documents/Nghiep-vu-Hai-quan/hq.pdf` + `README-MUC-LUC.md` + `00-SO-TAY-NGHIEP-VU-HAI-QUAN-HANG-KHONG.md` + 75 primary source files in `01-Luat`..`08-Luat-Doanh-nghiep-Thuong-mai-Thue`.
- **Permanent Knowledge Vault (protected from `clean-system.py`):** `/home/aesc/.hermes/knowledge/nghiep-vu-hai-quan/`:
  - `00_tong_quan.md` & `chapters/01_...` .. `17_hai_quan_duong_bien.md`
  - `prepared_sources/` (77 cleaned source texts including `cv12466_tt121.txt`)
  - `hq_fts.db` (SQLite FTS5 across 2,231 indexed chunks: `docs_fts` accented + `docs_plain_fts` unaccented Vietnamese).

### Fast Lookup Command
Run via `terminal` whenever verifying exact wording, article numbers, tables, or PDF page citations:
```bash
python3 /home/aesc/.hermes/skills/customs-import-export/vietnam-customs-handbook-2026/scripts/query_hq.py search "<keywords>" --limit 8
python3 /home/aesc/.hermes/skills/customs-import-export/vietnam-customs-handbook-2026/scripts/query_hq.py page <1..765>
python3 /home/aesc/.hermes/skills/customs-import-export/vietnam-customs-handbook-2026/scripts/query_hq.py section "<chapter_substr>" "<heading_or_text>"
```

## 17-Chapter Master Index (`hq.pdf` p.1–765)
| Phần / Chương | File chương (`chapters/`) | Trang PDF | Nội dung trọng tâm |
|---|---|---|---|
| **Mở đầu** | `00_tong_quan.md` | p.8–13 | Tổ chức bộ máy 3 cấp, ma trận 17 chương, trục văn bản 2025–2027 |
| **Ch 1** | `01_luat_hai_quan.md` | p.14–34 | Luật HQ 54/2014 hợp nhất đến Luật 90/2025, 133/2025 & 11/2026 (01/3/2027) |
| **Ch 2** | `02_nghi_dinh_thu_tuc.md` | p.35–73 | NĐ 08/2015 sửa đổi bởi NĐ 167/2025 (15/8/2025): AEO, trị giá, XNK tại chỗ, Đ.49, Đ.60a, Đ.64–68 |
| **Ch 3** | `03_xu_phat_va_mien_thue.md` | p.74–123 | NĐ 169/2026 (VPHC từ 01/7/2026) & NĐ 273/2026 (Hàng miễn thuế từ 21/8/2026) |
| **Ch 4** | `04_thong_tu_38_phan_1.md` | p.124–158 | TT 38/2015 (Điều 1–70): tự khai tự tính, hồ sơ, khai báo, thông quan, KTCN |
| **Ch 5** | `05_thong_tu_38_phan_2.md` | p.159–192 | TT 38/2015 (Điều 71–hết): GC/SXXK/DNCX, kho ngoại quan/CFS, thuế, KTSTQ |
| **Ch 6** | `06_thong_tu_121_va_29_cpn.md` | p.193–226 | TT 121/2025 (01/02/2026, 69 khoản) & TT 29/2025 CPN (A45 48 chỉ tiêu / B14 34 chỉ tiêu) |
| **Ch 7** | `07_quy_trinh_1966.md` | p.227–273 | QĐ 1966/QĐ-TCHQ: 5 bước XNK, Luồng 1/2/3, soi chiếu trước, mẫu dấu, tờ khai giấy 97/98 |
| **Ch 8** | `08_giai_dap_cv6330.md` | p.274–323 | CV 6330/TCHQ-GSQL (58 nhóm vướng mắc TT 38 + liên hệ cập nhật đến TT 121) |
| **Ch 9** | `09_luat_hang_khong_2025.md` | p.324–349 | Luật HKDDVN 130/2025/QH15 (01/7/2026) vs VBHN 102/2025 |
| **Ch 10** | `10_hang_khong_noi_chung.md` | p.350–425 | HQ Hàng không: Tàu bay XNC, Kho kéo dài 57a, Hành lý QĐ 3280, VAT TT 84/2026, Đ.53, Định mức |
| **Ch 11** | `11_thue_xnk_vasep_ey.md` | p.426–461 | Thuế XNK/TTĐB 66/2025/BVMT/GTGT 48/2024, 12 mốc 2025–2026, VASEP & EY |
| **Ch 12** | `12_chuyen_de_va_du_thao.md` | p.462–491 | Trị giá 4/6 PP, TT 86/2026, TMĐT Đ.16a, Hậu kiểm QĐ 2123, Tạp chí HQ & Dự thảo |
| **Ch 13** | `13_luat_doanh_nghiep.md` | p.492–525 | Luật DN VBHN 67/2025 (Luật 76/2025): BO, kê khai khống, hệ số nợ $\le 5$, 8 điểm mới |
| **Ch 14** | `14_dang_ky_dn_nd168.md` | p.526–550 | NĐ 168/2025 ĐKDN: BO $\ge 25\%$, thông báo 10 ngày, Hộ KD, miễn giấy tờ khi có số ĐDCN |
| **Ch 15** | `15_luat_dau_tu_va_thuong_mai.md` | p.551–596 | Luật Đầu tư 143/2025 (11 cấm, 198 có ĐK, 20 nhóm) & Luật TM VBHN 113/2025 |
| **Ch 16** | `16_luat_quan_ly_thue_va_tndn.md` | p.597–634 | Luật QLT 108/2025, TNDN 67/2025 (20%/17%/15%), GTGT NĐ 181, GPLĐ NĐ 128/2025 |
| **Ch 17** | `17_hai_quan_duong_bien.md` | p.635–765 | BLHH VBHN 52, e-Manifest, B/L, Cont 24m Đ.49, VASSCM QĐ 2537, Trung chuyển/Quá cảnh/Sang mạn |

## Core Quick-Reference References
Load the relevant supporting reference file via `skill_view(name='vietnam-customs-handbook-2026', file_path=...)` when answering detailed domain questions:
- `references/01-khung-phap-luat-thu-tuc-va-xu-phat.md` — Chapters 1–8 + `CV 12466/CHQ-GSQL`
- `references/02-hang-khong-thue-xnk-chuyen-de.md` — Chapters 9–12 + `00-SO-TAY-NGHIEP-VU-HAI-QUAN-HANG-KHONG.md`
- `references/03-doanh-nghiep-dau-tu-thuong-mai-thue.md` — Chapters 13–16
- `references/04-hai-quan-duong-bien.md` — Chapter 17 + `CV 23007/CHQ-GSQL`
- `references/05-quy-trinh-huaxia-request-intake.md` — Quy trình gửi yêu cầu thủ tục HQ & báo giá nhóm Zalo `Huaxia Request` (8 mục bắt buộc + nguyên tắc báo giá/trách nhiệm của `Mai Cong Luat`)

## Answer Discipline (Verification Rules)
1. **Cite exact legal basis:** Name the Law/Decree/Circular/Decision, Article/Clause/Point, and effective date (`01/7/2025`, `15/8/2025`, `01/02/2026`, `01/7/2026`, `21/8/2026`, `15/10/2026`, `01/3/2027`).
2. **Distinguish 3-tier Customs names (post-TT 121/2025 vs Luật 11/2026):**
   - TCHQ $\rightarrow$ **Cục Hải quan**; Cục HQ tỉnh/TP $\rightarrow$ **Chi cục Hải quan khu vực** *(Luật 11/2026: **Hải quan khu vực**)*; Chi cục HQ cửa khẩu $\rightarrow$ **Hải quan cửa khẩu / Đội HQ cửa khẩu**.
   - Tax form suffix `.../TXNK` $\rightarrow$ **`.../NVTHQ`**.
3. **Never hallucinate figures:** If a user asks about a specific sub-clause, run `query_hq.py` first to verify exact text before answering.
