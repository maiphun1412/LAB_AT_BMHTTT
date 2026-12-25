# KẾ HOẠCH TỔNG THỂ — IOC QUALITY LAB (DT132)

> **Trạng thái:** Tài liệu lập kế hoạch (CHƯA CODE).  
> **Workspace:** `D:\Mechamhoc\LAB_AT_BMHTTT\CK\DT132` (`GK\DT132` giữ nguyên).  
> **Đề tài:** Đánh giá chất lượng Threat Feed theo Freshness và Actionability (Nghiên cứu cá nhân).

---

## 1. Khảo sát hiện trạng (Số liệu & Khả năng tái sử dụng)

### 1.1. Hiện trạng dữ liệu & Kiểm chứng
- **Dữ liệu gốc (`data/urlhaus_raw.csv`) & Dữ liệu sạch (`data/urlhaus_clean.csv`):**
  - Tổng số IOC raw / clean / scoreable: **`72.648` / `72.648` / `72.648`** (`0` dòng bị loại, `0` trùng ID, `0` trùng exact URL).
  - Snapshot: `2026-10-09T17:02:07+00:00`, SHA-256: `30933ca26162a06f40afc66fe51f45a5003b599b01e9d5d5907f198c992c0f7a`.
  - Schema 9 cột: `id, dateadded, url, url_status, last_online, threat, tags, urlhaus_link, reporter`.
  - Số host duy nhất (`host_offline`): **`18.340`** (`raw.githubusercontent.com` chiếm `25.14%`, `github.com` chiếm `3.55%`).
  - Dữ liệu thiếu: `tags` thiếu `6.881` (`9.47%`); `last_online` thiếu `7.156` (`9.85%`); `provenance_score = 1.0` ở `100%` dòng (`std = 0`).
  - Dữ liệu bất thường (`results/01_anomaly_cases.csv`): **`959`** dòng (`950` `last_online_after_snapshot`, `9` `non_http_scheme`).
- **Audit thụ động 100 IOC (`final_research/audit/stratified_audit_100_ioc.csv`):**
  - Đã tra cứu thụ động `100/100` qua `VirusTotal_v3_GET` + `ThreatFox_search_ioc`: **`92` `supported`**, **`8` `inconclusive`** (đều có `1–2` engine VT < ngưỡng `3`, gồm `6` IP `Mozi` ở `Top_M2`), **`0` `contradicted`**.
  - `72.548` IOC còn lại chưa qua xác minh ngoài (`not_checked`).
- **Benchmark & Kiểm thử hiện có:**
  - `S0/S1/S2/S3/M1/M2` đầy đủ trong `final_research/tables/` (`K=10/50/100/500`, 3 seed `42/102/202`, Ablation, Sensitivity, Bootstrap).
  - `28/28` unit/integration tests PASS (`test_dt132.py` 7/7 + `test_final_models.py` 21/21).

### 1.2. Khả năng tái sử dụng source & Hạn chế hiện tại
- **Tái sử dụng trực tiếp:**
  - `scripts/ingest_clean.py`: Chuẩn hóa, parse UTC, kiểm tra schema/anomaly, không gộp Full URL.
  - `scripts/score_rank.py`: `compute_scores` (S0 Freshness + S1 Weighted + đặc trưng đầu vào).
  - `scripts/m1_m2_models.py`: `extract_m1_features`, `fit_entropy_weights`, `score_topsis`, `rank_m1`, `rerank_diversity`.
  - `final_research/demo/demo_app.py`: Đã có khung `ThreadingHTTPServer` 5 tab đọc dữ liệu từ `final_research/`.
- **Hạn chế cần nâng cấp:**
  - `demo_app.py` hiện tại mới dừng ở mức trình chiếu bảng tĩnh rút gọn (chưa tìm kiếm/lọc/phân trang toàn bộ `72.648` IOC, chưa cho phép chọn bất kỳ IOC nào để giải thích phép tính, chưa cho phép thay đổi tham số `Top-K` / `max_per_host` trực tiếp hay import snapshot CSV thử nghiệm).

---

## 2. Thiết kế kỹ thuật & Hiệu năng thực đo

### 2.1. Kiến trúc đề xuất (Nhẹ, Không Framework nặng)
- **Backend:** Python chuẩn `http.server.ThreadingHTTPServer` + JSON REST API nội bộ (`/api/...`) + HTML/JS thuần (Vanilla JS fetch API), tái sử dụng trực tiếp `pandas`, `numpy`, `score_rank.py`, `m1_m2_models.py`, `ingest_clean.py`.
- **Lý do không dùng React/FastAPI/DB:** Giữ zero-dependency mới, 100% offline, chạy bằng 1 lệnh `python -B final_research/demo/demo_app.py`.

### 2.2. Quản lý bộ nhớ, Cô lập Cache & Giới hạn Upload CSV
- **Phép đo hiệu năng thực tế trên máy đích (đã đo trực tiếp trên `urlhaus_clean.csv`):**
  - Đọc CSV (`72.648` dòng): `0.417s` | `compute_scores`: `0.683s` | `rank_m1`: `0.179s` | `rerank_diversity` (`Cap=2`): `0.298s`.
  - **Tổng thời gian nạp + tính toàn bộ bảng xếp hạng:** **`1.577 giây`**, **Peak RAM: `93.73 MB`**.
- **Chiến lược cô lập Cache:**
  - `standard_cache` (**Read-only Immutable**): Nạp 1 lần từ `data/urlhaus_clean.csv` + `results/01_anomaly_cases.csv` + `final_research/audit/stratified_audit_100_ioc.csv`, lưu cố định trong RAM. Không thao tác import/sandbox nào được phép ghi đè hoặc làm biến đổi `standard_cache`.
  - `sandbox_cache`: Giữ tối đa **1 tập import** tại một thời điểm, tự giải phóng khi người dùng quay về snapshot chuẩn.
  - **Không bao giờ đẩy 72.648 dòng sang trình duyệt:** Mọi endpoint (`/api/iocs`, `/api/quality`, `/api/m2`) lọc/tìm kiếm phía server và chỉ trả về JSON phân trang (`page_size = 25/50`, tối đa `100` dòng/request).
- **Giới hạn Upload CSV cứng & Xử lý lỗi:**
  - Dung lượng tối đa: `<= 25 MB` (`MAX_UPLOAD_BYTES = 25 * 1024 * 1024`).
  - Số dòng tối đa: `<= 100.000` dòng (`MAX_IMPORT_ROWS = 100_000`).
  - Độ dài trường tối đa: `<= 4.096` ký tự/ô (`MAX_FIELD_LEN = 4096`).
  - Timeout xử lý parse + chấm điểm: `<= 10 giây`; lỗi định dạng UTF-8, thiếu cột schema bắt buộc, hoặc vượt ngưỡng đều trả HTTP `400/413/422` kèm thông báo JSON rõ ràng, không ảnh hưởng `standard_cache`.
- **Giới hạn mở rộng trung thực:** Kiến trúc in-memory DataFrame này đã kiểm chứng thực tế ở quy mô `72.648` IOC (`1.58s`, `94 MB`); không tự nhận hỗ trợ hàng triệu IOC nếu chưa kiểm thử phân mảnh/SQLite.

### 2.3. Tái lập Snapshot chuẩn & Quy tắc TOPSIS cho Import Sandbox
- **Snapshot chuẩn (`2026-10-09T17:02:07+00:00`):**
  - Bắt buộc tái lập chính xác `age_days` tại `snapshot_utc`, `freshness_score` (`half_life = 7.0`), `priority_score` (S1), `m1_score` (TOPSIS L2 norm + trọng số dev đã khóa), tie-breaking (`m1_score desc, freshness_score desc, dateadded_utc desc, id asc`) và `rank_M2` (`Cap=2`).
  - Mọi chỉ số trên `standard_cache` phải **đối chiếu khớp tuyệt đối** với các artifact đã kiểm chứng (`03_benchmark_s0_to_m2.csv`, `12_rank_shift_contradictions.csv`, `13_m2_top100_notags_and_dropped_m1.csv`).
- **Dữ liệu Import thử nghiệm (Sandbox Session State):**
  - Mặc định áp dụng tham số đã khóa (`scoring_config.json` + trọng số M1 dev) **chỉ khi** schema 9 cột hợp lệ, miền giá trị đặc trưng tương thích (`[0, 1]`), và có mốc `snapshot_utc` (từ header CSV hoặc `max(dateadded_utc)`).
  - Tự động kiểm tra và hiển thị cảnh báo **Domain Shift** nếu `provenance_score` của tập mới có `std > 0`, tỷ lệ `online` hoặc phân bố tuổi lệch đáng kể so với snapshot `2026-10-09`.
  - Hỗ trợ tùy chọn **`Refit Entropy (Sandbox Only)`** (fit trên `50%` ngẫu nhiên của file import) để minh họa trọng số thích ứng dữ liệu mới, gắn badge `SANDBOX_EXPERIMENTAL`, **tuyệt đối không ghi đè** `model_config.json` hay benchmark gốc.

---

## 3. Thiết kế 8 Module Chức năng & Luồng Thao tác

1. **Snapshot Selector / Safe Import:** Chọn snapshot chuẩn (`2026-10-09`, `72.648` IOC) hoặc import CSV URLhaus thử nghiệm (`<= 25 MB`, validate schema trước khi nạp).
2. **Data Explorer (`/api/iocs`):** Tìm kiếm theo `id`, `url_defanged`, `host_offline`, `tags`, `reporter`; lọc theo `status`, `has_tags`, `age_bucket`, `anomaly_flag`; phân trang server-side trên toàn bộ `72.648` IOC. Mọi URL hiển thị đều **defanged** (`hxxp://`, `[.]`).
3. **Data Quality Inspector (`/api/quality`):** Thống kê missingness, duplicate, `959` dòng bất thường (`last_online_after_snapshot`, `non_http_scheme`), cho phép lọc xem từng dòng lỗi kèm giải thích nguyên nhân cụ thể.
4. **IOC Analyzer (`/api/ioc/<id>`):** Chọn **bất kỳ IOC nào** trong `72.648` IOC $\rightarrow$ hiển thị raw metadata (defanged) $\rightarrow$ phép tính thật từng bước: `age_days`, `freshness = 2^(-age_days/7)`, 5 đặc trưng, tích có trọng số S1 vs vector chuẩn hóa L2 $z_{ij}$, khoảng cách $D_i^+, D_i^-$ và $C_i = D_i^-/(D_i^++D_i^-)$ của M1 TOPSIS $\rightarrow$ điểm, thứ hạng `S0`, `S1`, `M1`, `M2` và lý do đổi hạng.
5. **M2 Diversity Playground (`/api/m2`):** Thay đổi `Top-K` (`10, 20, 50, 100, 500`) và `max_per_host` (`1..10`) $\rightarrow$ tính lại trong `~0.3s` $\rightarrow$ hiển thị danh sách **Giữ nguyên**, **Được đẩy lên (Added)** và **Bị đẩy xuống overflow (Dropped)** cùng mức thay đổi `Unique Host@K`, `Mean Freshness@K`, `Tags Coverage@K`.
6. **Evidence Viewer (`/api/evidence`):** Kết hợp `stratified_audit_100_ioc.csv` vào chế độ xem IOC: chỉ `100` IOC có bằng chứng kiểm chứng (`92 supported`, `8 inconclusive`), toàn bộ `72.548` IOC còn lại mang nhãn **`NOT_CHECKED`**; không tự gán verdict hay nhầm scoring với malicious classification.
7. **Compare & Safe Export (`/api/export`):** So sánh song song `S0/S1/M1/M2` ở `Top-K`, xuất CSV/JSON (đã defang URL và **chống Excel formula injection**).
8. **Research Dashboard:** Giữ và hiển thị đầy đủ Benchmark (`K=10..500`), Độ ổn định 3 seed (`42, 102, 202`), Ablation, Sensitivity, Runtime/RAM, kết quả `28/28` tests và các giới hạn khoa học.

---

## 4. An toàn, Bảo mật & Liêm chính Khoa học

- **An toàn IOC & Mạng:** 100% offline; không mở/kết nối URL IOC, không tải malware, không gọi API VT/ThreatFox/URLhaus khi đang demo, không tạo rule firewall. Mọi URL xuất ra UI/CSV đều qua `defang_url()`.
- **Bảo mật ứng dụng cục bộ:**
  - Chỉ bind `127.0.0.1` (localhost).
  - Chống **XSS**: escape toàn bộ chuỗi dữ liệu URLhaus (`html.escape` / `textContent` trong JS).
  - Chống **CSV/Excel Formula Injection**: tái sử dụng `_sanitize_excel_value` (chèn `'` trước `=`, `+`, `-`, `@`).
  - Chống **Path Traversal**: chỉ đọc file từ whitelist thư mục trong `CK\DT132` (`Path.resolve()` + kiểm tra `is_relative_to`).
  - Chống **Upload quá lớn & Lộ Secret**: giới hạn body import `<= 25 MB`, chỉ chấp nhận `.csv` UTF-8 có schema hợp lệ; tuyệt đối không đọc/hiển thị `.env` hay API Key.
- **Liêm chính khoa học:** Ghi chú rõ trên giao diện: `Freshness/Tags/Online` là proxy nội tại; `audit 100 IOC` không đại diện xác suất cho toàn feed; kết quả full snapshot không phải held-out test; `FPR` toàn feed là `NOT ESTIMABLE`.

---

## 5. Kế hoạch Triển khai theo Giai đoạn (Ưu tiên Demo trước, Nghiên cứu sau)

| Giai đoạn | Mục tiêu & Phạm vi | File tận dụng / tạo mới | Test Cases & Kiểm tra | Tiêu chí Nghiệm thu (PASS/FAIL) | Rủi ro & Giảm thiểu |
|---|---|---|---|---|---|
| **GĐ 1: Core Data Cache & API Backend** | Nạp `72.648` IOC vào `standard_cache`, API `/api/iocs`, `/api/quality`, `/api/ioc/<id>` | Tận dụng `score_rank.py`, `m1_m2_models.py`, `audit_sample_100.py`; tạo `final_research/demo/lab_backend.py` | Test đối chiếu toàn tập `72.648` IOC khớp `0` sai lệch với `03_benchmark_s0_to_m2.csv`, `01_anomaly_cases.csv` (`959` dòng); test phép tính thật `IOC Analyzer`, phân trang, path traversal | **PASS:** Load+score `< 3s`, API query `< 300ms`, RAM `< 150 MB`, khớp 100% điểm/rank S0/S1/M1 với artifact gốc, 0 raw URL chưa defang | Rủi ro chậm khi search: dùng vectorized `str.contains(..., na=False)` trên cột đã lowercase |
| **GĐ 2: M2 Interactive, Evidence & Safe Import** | API `/api/m2` (`Top-K`, `cap`), `/api/evidence` (`supported/inconclusive/NOT_CHECKED`), `/api/export`, import CSV sandbox (`Refit Entropy` tùy chọn) | Tận dụng `rerank_diversity`, `_sanitize_excel_value`; mở rộng `lab_backend.py` | Test `cap=2, K=100` khớp `13_m2_top100_notags_and_dropped_m1.csv` (`66` dropped, `41` no-tags, `82` hosts); test `NOT_CHECKED` cho `72.548` IOC; test upload `>25MB`/`>100k` dòng/`>4096` ký tự; test formula injection | **PASS:** `M2` recompute `< 1s`, khớp 100% artifact gốc; lỗi upload không ảnh hưởng `standard_cache` | Rủi ro người dùng tưởng import đè benchmark: hiển thị badge `SANDBOX_EXPERIMENTAL` tách biệt |
| **GĐ 3: Giao diện Demo 5 Bước Chính + Research Dashboard** | Giao diện HTML/JS ưu tiên **5 bước bảo vệ chính** (thao tác trực tiếp trước: Explorer/Quality, Analyzer, M2, Evidence, Compare/Export) và tab Research Dashboard sau | Cập nhật `final_research/demo/demo_app.py` | Kiểm tra trực quan bằng trình duyệt mọi tab, lọc phân trang, bấm M2 recompute, xem phép tính IOC bất kỳ, export CSV | **PASS:** Phản hồi `< 1s`, không lỗi JS console, hiển thị đúng dữ liệu thật trên `1280x800` | Rủi ro UI phức tạp: đặt 5 bước bảo vệ lên đầu thanh điều hướng, Research Dashboard ở tab cuối |
| **GĐ 4: Kiểm thử toàn tập & Tái lập** | Chạy toàn bộ test cũ + test mới cho Lab (không đặt PASS chỉ dựa vào UI render) | Cập nhật `scripts/test_final_models.py` (hoặc `test_demo_lab.py`), `demo_check.py` | Chạy `test_dt132.py`, `test_final_models.py`, `demo_check.py` kèm test đối chiếu artifact & đo latency/RAM | **PASS:** 100% tests PASS, kết quả benchmark gốc không đổi, latency/RAM đạt ngưỡng | Rủi ro đẻ `__pycache__`: chạy `python -B` và dọn cache sau test |

---

## 6. Danh sách Cleanup Đề xuất (Chỉ thực hiện SAU KHI triển khai & nghiệm thu xong)

- **File có thể dọn sau khi triển khai thành công:**
  - Thư mục `__pycache__/` và file `*.pyc` phát sinh trong quá trình chạy thử.
  - Mọi script/log kiểm thử tạm dùng một lần (nếu có tạo trong lúc phát triển GĐ 1–4).
- **File BẮT BUỘC GIỮ:**
  - `data/urlhaus_raw.csv`, `data/urlhaus_clean.csv`, `config/scoring_config.json`, `results/manifest.json`, `results/01_anomaly_cases.csv`.
  - Toàn bộ `scripts/*.py` (bao gồm `test_dt132.py`, `test_final_models.py`).
  - Toàn bộ `final_research/` (`tables/`, `figures/`, `audit/`, `data/`, `models/`, `docs/`, `demo/`, `reproducibility_report.md`).
  - `presentation/DT132_BaoVe_CuoiKy.pptx`, `README.md`, `requirements.txt`, `.env.example`, `.gitignore`, `.env`.
