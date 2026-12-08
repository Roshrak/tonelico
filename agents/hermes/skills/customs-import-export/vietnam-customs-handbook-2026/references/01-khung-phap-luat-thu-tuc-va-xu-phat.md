# Chương 1 – Chương 8: Khung Pháp Luật, Thủ Tục Hải Quan Số, Quy Trình 1966, CV 6330, CV 12466 & Xử Phạt / Hàng Miễn Thuế

## 1. Hệ thống Văn bản & Tổ chức Bộ máy (Ch 1, Ch 2, Ch 6)
- **Luật Hải quan hợp nhất:** Luật 54/2014/QH13 + 6 lần sửa đổi, gần nhất **Luật 90/2025/QH15** (01/7/2025: AEO bán dẫn/công nghệ cao tại Đ.42–43; luật hóa **XNK tại chỗ tại Đ.47a**), **Luật Công nghệ cao 133/2025/QH15** (01/7/2026) và **Luật 11/2026/QH16** (23/8/2026, hiệu lực **01/3/2027**).
- **Điểm mới Luật 11/2026/QH16 (01/3/2027):**
  - Bổ sung **Đ.16a** (TMĐT xuyên biên giới — chủ quản nền tảng TMĐT kể cả nước ngoài phải kết nối dữ liệu), **Đ.16b** (Kiểm định HQ + quyền đánh giá lại), **Đ.17a** (Quản lý tuân thủ — ứng dụng công nghệ số, Big Data, AI).
  - Mở rộng "Người khai hải quan" (K.14 Đ.4): DN bưu chính/CPN, chủ quản nền tảng TMĐT, người làm dịch vụ quá cảnh/trung chuyển.
  - **Bãi bỏ Kho bảo thuế** (Đ.47 — chuyển tiếp 01 năm đến 01/3/2028).
  - **Tăng gấp đôi hạn lưu giữ (Đ.61) & bỏ thủ tục xin gia hạn:** Kho ngoại quan tối đa **24 tháng**; CFS tối đa **180 ngày**; Hàng miễn thuế tối đa **24 tháng**.
  - **KTSTQ (Đ.77, Đ.79):** Thời hiệu **05 năm**; thời hạn tại trụ sở NKHQ tối đa **20 ngày** (gia hạn 1 lần $\le 20$ ngày).
- **NĐ 08/2015/NĐ-CP sửa đổi bởi NĐ 167/2025/NĐ-CP (hiệu lực 15/8/2025):**
  - Bãi bỏ NĐ 59/2018.
  - Bổ sung trị giá HQ: **4 PP hàng XK** (Đ.20 K.1), **6 PP hàng NK** (Đ.20 K.2 — cho phép hoán đổi PP4 khấu trừ & PP5 tính toán).
  - Cửa khẩu XNK tại chỗ (Đ.35), AEO công nghệ cao/bán dẫn (Đ.10–11), Container/bồn quay vòng **24 tháng** (Đ.49), Hàng cung ứng tàu bay/tàu biển (Đ.60a), Hồ sơ PTVT (Đ.64–68).
- **Mô hình 3 cấp (Khoản 68 Đ.1 TT 121/2025 & TT 29/2025):**
  - TCHQ $\rightarrow$ **Cục Hải quan** (Cục trưởng Cục Hải quan);
  - Cục HQ tỉnh/TP $\rightarrow$ **Chi cục Hải quan khu vực** *(từ 01/3/2027 gọi là Hải quan khu vực)*;
  - Chi cục HQ $\rightarrow$ **Hải quan cửa khẩu / ngoài cửa khẩu** (Đội trưởng);
  - Cục KTSTQ $\rightarrow$ **Chi cục KTSTQ**; hậu tố biểu mẫu thuế `.../TXNK` $\rightarrow$ **`.../NVTHQ`**.

## 2. Thủ tục Hải quan, TT 38/2015 & Cải cách TT 121/2025/TT-BTC (Ch 4, Ch 5, Ch 6)
- **Hiệu lực TT 121/2025/TT-BTC:** Ban hành 18/12/2025, hiệu lực **01/02/2026** (69 khoản sửa đổi TT 38/2015 & TT 39/2018).
- **CV 12466/CHQ-GSQL (hướng dẫn triển khai TT 121/2025/TT-BTC):** Chuẩn hóa việc thực thi các điểm mới về định danh **VNeID**, chứng từ điện tử (bỏ phân biệt "bản chính/bản chụp"), trừ lùi giấy phép trên NSW, hủy tờ khai, XNK tại chỗ, DNCX thuê kho ngoài, báo cáo quyết toán, giám sát kho hàng không (Phụ lục III) & cảng biển/ICD. *(Tra `query_hq.py search "12466"` để đọc nguyên văn từng mục 1..16+).*
- **Các mốc thời hạn & chỉ tiêu cốt lõi TT 38 + TT 121/2025:**
  - **Đăng nhập hệ thống (Đ.6 K.5):** Bắt buộc kết nối qua **tài khoản định danh điện tử VNeID**.
  - **Thời hạn nộp tờ khai (Đ.25 Luật HQ / TT 38–121):** Hàng NK: trước ngày hàng đến hoặc trong **30 ngày** kể từ ngày hàng đến cửa khẩu. Hàng XK: sau khi tập kết hàng tại địa điểm đã thông báo và chậm nhất trước **04 giờ** trước khi PTVT xuất cảnh (**02 giờ** đối với hàng chuyển phát nhanh).
  - **Hủy tờ khai (Đ.22):** Quá **15 ngày** kể từ ngày đăng ký không xuất trình/không làm thủ tục thông quan $\rightarrow$ hủy tờ khai (cần quản trị cơ chế tránh hủy tự động với XNK tại chỗ).
  - **Lưu giữ hồ sơ (Đ.3 K.5):** **05 năm** (tiếng Việt hoặc tiếng Anh; ngoài 2 ngôn ngữ này phải dịch tiếng Việt).
  - **Tham vấn trị giá (TT 121):** Tham vấn gián tiếp qua Hệ thống; tham vấn **01 lần sử dụng kết quả nhiều lần trong 06 tháng**; chuyển thông tin cho cơ quan Thuế nếu khai giá cao bất thường.
  - **Đưa hàng về bảo quản:** Cấm đưa hàng về bảo quản trong thời hạn **06 tháng đến 01 năm** nếu vi phạm nghĩa vụ bảo quản/tự ý tiêu thụ trước thông quan.
  - **Báo cáo quyết toán GC/SXXK/DNCX:** 2 phương thức — truyền dữ liệu trực tuyến theo giao dịch từ hệ thống quản trị sản xuất (**Mẫu số 30 Phụ lục II**) HOẶC nộp báo cáo quyết toán năm trong thời hạn **90 ngày** kể từ ngày kết thúc năm tài chính.

## 3. Chuyển phát nhanh (TT 29/2025/TT-BTC — hiệu lực 09/7/2025, Ch 6)
- Sửa đổi TT 191/2015 & TT 56/2019 sau khi **bãi bỏ QĐ 78/2010/QĐ-TTg** (theo QĐ 01/2025/QĐ-TTg: **chấm dứt miễn thuế GTGT hàng NK trị giá thấp qua CPN từ 18/02/2025**, CV `10971/CHQ-NVTHQ`).
- **Tờ khai hàng trị giá thấp (Nhóm 2):**
  - Nhập khẩu trị giá thấp: Mã loại hình **`A45`** (**48 chỉ tiêu**).
  - Xuất khẩu trị giá thấp: Mã loại hình **`B14`** (**34 chỉ tiêu**).
- Hàng Nhóm 1 gửi qua bưu chính chỉ định: Từ **16/11/2026** bắt buộc định danh, xác thực điện tử theo **TT 142/2026/TT-BTC** & QĐ **1813/QĐ-CHQ**.

## 4. Quy trình 1966/QĐ-TCHQ & Giải đáp CV 6330/TCHQ-GSQL (Ch 7, Ch 8)
- **QĐ 1966/QĐ-TCHQ** (10/7/2015, hiệu lực 15/8/2015): 10 quy trình, 02 phụ lục, **5 bước thủ tục XNK** theo 3 luồng:
  - **Luồng 1 (Xanh):** Hệ thống tự động kiểm tra, thông quan/chuyển bước xác nhận thuế & giám sát qua KVGS.
  - **Luồng 2 (Vàng):** Kiểm tra chi tiết hồ sơ trên hệ thống; chuyển luồng nếu nghi vấn.
  - **Luồng 3 (Đỏ):** Kiểm tra chi tiết hồ sơ + kiểm tra thực tế hàng hóa (tỷ lệ/toàn bộ/máy soi/kiểm hóa hộ); ghi kết quả.
- **Soi chiếu trước (Phần I, Đ.1–4 QĐ 1966):** Dùng mẫu **`02/TBSCT/GSQL`** (thông báo soi chiếu) và **`03/KQSCT/GSQL`** (kết quả nghi vấn); **cơ quan hải quan thanh toán chi phí nâng hạ/vận chuyển** đến máy soi.
- **Tờ khai giấy dự phòng sự cố:** Đầu số **`97`** và đầu số **`98`**; chứng từ ghi sổ **`H3`**, mẫu **`C.1-07`**; Tờ khai vận chuyển độc lập **`BOA`/`BIA`**.
- **CV 6330/TCHQ-GSQL** (10/7/2015 — lưu ý bản web đôi khi ghi nhầm 07/10/2015): Giải đáp **58 nhóm vướng mắc** (100+ tình huống). Nguyên tắc quan trọng còn giá trị: đã nộp hồ sơ điện tử thì **không đòi bản giấy** (trừ chứng từ bắt buộc nộp bản chính như C/O giấy/giấy phép chưa NSW); **tuyệt đối không đòi thêm Bảng kê chi tiết (Packing List)** ngoài Đ.16; nhận diện GC/SXXK bằng mã loại hình; thông báo làm ngoài giờ qua `e-Customs` (không qua `VNACCS`).

## 5. Xử phạt VPHC (NĐ 169/2026/NĐ-CP) & Kinh doanh hàng miễn thuế (NĐ 273/2026/NĐ-CP) (Ch 3)
### NĐ 169/2026/NĐ-CP (ban hành 15/5/2026, hiệu lực **01/7/2026**, 4 Chương 40 Điều, thay thế NĐ 128/2020)
- **Xử phạt điện tử:** Lần đầu quy định lập biên bản, giải trình, ban hành QĐ xử phạt hoàn toàn trên môi trường điện tử (**Đ.37**).
- **Công thức tang vật VPHC (K.2, K.3 Đ.3):** Chỉ tính phần chênh lệch, **không bao gồm hàng hóa đã khai đúng quy định**.
- **Các điều khoản trọng điểm:**
  - **Đ.8 (Thời hạn):** Chậm khai/nộp hồ sơ (K.1.a: `500k–1tr`); sửa Manifest/hồ sơ tàu biển sai hạn (K.2.g: `1tr–2tr`).
  - **Đ.9 (Khai sai không thiếu thuế):** Đã **bãi bỏ điểm b khoản 1 Điều 8 NĐ 128/2020** (không phạt lỗi khai sai lượng/tên/mã/xuất xứ hàng chịu thuế nếu **không ảnh hưởng đến số thuế phải nộp**, tuân thủ Chuẩn mực 6.3 Kyoto).
  - **Đ.10 (Khai sai dẫn đến thiếu thuế / tăng tiền thuế được miễn-giảm-hoàn):** Phạt **10%** (nếu người khai tự phát hiện khai bổ sung sau thời hạn luật định nhưng trước khi HQ kiểm tra) hoặc **20%** số tiền thuế khai thiếu/tăng miễn-giảm-hoàn. Hồ sơ từ cơ quan tố tụng chuyển sang: **05 ngày làm việc** để tự nguyện khắc phục nộp đủ thuế.
  - **Đ.11 (XNC mang ngoại tệ, VNĐ, vàng, kim loại quý/đá quý):** Tính tang vật trên **phần vượt hạn mức không phải khai báo** (`>5.000 USD`, `>15tr VNĐ`, `>=300g vàng`):
    * Xuất cảnh bằng hộ chiếu: **1–50 triệu đ** (khung cao nhất từ 100tr trở lên: **30–50 triệu**).
    * Nhập cảnh bằng hộ chiếu: **1–20 triệu đ** (khung cao nhất: **10–20 triệu**).
    * Khai khống (nhiều hơn thực tế, chênh lệch từ 10tr trở lên): **2–25 triệu đ** (tối đa **15–25 triệu**).
    * Giấy thông hành mang ngoại tệ cấm: **5–50 triệu đ**.
  - **Đ.15 (Trốn thuế — 11 hành vi):** Phạt **1 đến 3 lần** số tiền thuế trốn. **K.6 Đ.15** làm rõ "đã được hướng dẫn mã số/thuế suất" phải bằng 1 trong 3 văn bản: VB hướng dẫn của BTC; Thông báo KQ phân tích phân loại / Xác định trước; hoặc QĐ ấn định thuế / QĐ xử phạt trước đó cho chính mặt hàng đó.
  - **Đ.24, Đ.25:** Chế tài DN kho, bãi, cảng (không kết nối VASSCM, tự ý cho hàng ra khỏi KVGS).

### NĐ 273/2026/NĐ-CP (07/7/2026, hiệu lực **21/8/2026**, thay thế NĐ 100/2020)
- Dán tem **`"VIET NAM DUTY NOT PAID"`**; đồng tiền giao dịch; bán trực tiếp & trực tuyến; cung ứng trên tàu bay/kho nội địa/khu cách ly; lập Báo cáo quyết toán năm.
- **Định lượng mua hàng miễn thuế (Đ.6):**
  - Khách **xuất cảnh / quá cảnh / bay quốc tế đi**: mua **không hạn chế** số lượng và trị giá (tự chịu trách nhiệm định mức nước đến).
  - Khách **nhập cảnh / bay quốc tế đến** (trên tàu bay hoặc cửa hàng nhập cảnh): chỉ trong phạm vi định mức Đ.6 NĐ 134/2016 (**1,5L** rượu $\ge 20^\circ$ hoặc **2,0L** rượu $<20^\circ$ hoặc **3,0L** bia/đồ uống có cồn; **200 điếu** thuốc lá / **250g** sợi / **20 điếu** xì gà; vật phẩm khác **$\le 10$ triệu đ**).
  - **Thuyền viên tàu biển quốc tế:** Nhu cầu tại cảng: mỗi lần tàu lưu tại 1 cảng được mua 1 lần theo định mức Đ.6 NĐ 134 (áp dụng quy tắc nguyên chai rượu); phục vụ hành trình ngoài lãnh hải: không hạn chế (niêm phong trong kho tàu đến khi thực xuất).
