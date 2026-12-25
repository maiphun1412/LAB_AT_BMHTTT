# DT132 — Báo cáo Tái lập (Reproducibility Report)

## 1. Môi trường thực thi đã kiểm chứng
- **Hệ điều hành:** Windows (64-bit)
- **Python:** `3.13.2`
- **Thư viện khóa phiên bản (`requirements.txt`):**
  - `pandas==2.2.3`
  - `openpyxl==3.1.5`
  - `numpy==2.2.2`
  - `scipy==1.17.1`
  - `matplotlib==3.10.1`
- **Seeds cố định:** `42` (dev/eval split, bootstrap, audit sampling), `42, 102, 202` (3 mẫu kiểm soát).

## 2. Lệnh chạy chuẩn
- **Cài đặt phụ thuộc:**
  ```bash
  pip install -r requirements.txt
  ```
- **Chạy toàn bộ pipeline thực nghiệm cuối kỳ (1 lệnh CLI offline):**
  ```bash
  python scripts/run_final_research.py
  ```
- **Chạy kiểm thử tự động (Unit, Integration, Negative tests):**
  ```bash
  python scripts/test_dt132.py
  python scripts/test_final_models.py
  ```
- **Thu thập snapshot URLhaus mới & đánh giá đa snapshot (khi có `URLHAUS_AUTH_KEY`):**
  ```powershell
  $env:URLHAUS_AUTH_KEY = "<your_key>"
  python scripts/fetch_urlhaus_snapshot.py --mode api --out-dir data/snapshots
  python scripts/run_temporal_eval.py
  ```
- **Xác minh thụ động 100 IOC (khi có `VT_API_KEY` hoặc `THREATFOX_AUTH_KEY`):**
  ```powershell
  $env:VT_API_KEY = "<your_key>"
  python scripts/verify_audit_passive.py
  ```

## 3. Kết quả kiểm thử thực tế
- `scripts/test_dt132.py`: **7/7 PASS** (0.112s).
- `scripts/test_final_models.py`: **18/18 PASS** (1.497s) — kiểm tra tính tay TOPSIS, zero variance Entropy, hướng benefit/cost, chia cho 0, tie-breaking, order-independence, M2 deterministic host cap, anti-leakage dev/eval, VT rate limit/404, Excel injection, secret protection, tính tái lập Bootstrap Top-100.
- `scripts/run_final_research.py`: **EXIT 0 (SUCCESS)** (~25s) trên 72.648 IOC.
- `final_research/demo/demo_check.py`: Kiểm tra toàn diện 24 artifact, 5 thư viện và **25/25 tests PASS** trước buổi bảo vệ.

## 4. Giới hạn & Phần bị chặn (Blockers)
1. **Chưa thu thập snapshot đa thời điểm (`BLOCKED`):** URLhaus CSV Export v2 trả về `HTTP 401 Invalid auth token` (API v1 trả `403`, CSV dump cũ trả `410`) nên chưa thu thập được snapshot mới; chưa có *temporal validation* đa snapshot thật.
2. **Giới hạn xác minh Actionability (100/100 đã tra cứu thụ động):** Đã hoàn tất tra cứu 100/100 IOC qua VirusTotal v3 GET + ThreatFox `search_ioc` (`92 supported`, `0 contradicted`, `8 inconclusive`), nhưng đây mới là bằng chứng thụ động (không thay thế sandbox động/telemetry SOC để kết luận FPR = 0%).
3. **Giới hạn suy luận thống kê trên snapshot đơn:** Two-sample Bootstrap trên Top-100 (`05_paired_bootstrap_ci.csv`) có IOC trùng lặp giữa các phương pháp và phụ thuộc cụm theo host, nên chỉ mang tính mô tả trên snapshot `2026-10-09`, không phải kiểm định ghép cặp hay suy luận tổng quát.
4. **Chưa đọc toàn văn Abraham et al. (2025) & EVACTI (2025) trực tuyến:** Chỉ sử dụng phạm vi đã xác nhận trong môi trường offline.
