# DT132 — Nghiên cứu Scoring Heuristics cho Threat Feed (URLhaus)

Đây là **nghiên cứu thử nghiệm scoring heuristics** (chưa có nhãn ground-truth độc lập), xử lý **hoàn toàn offline** trên dữ liệu CSV một snapshot duy nhất của URLhaus ngày `2026-10-09 17:02:07 (UTC)`.
Không truy cập URL IOC, không quét mạng, không huấn luyện ML.

## 1. Cấu trúc thư mục
- `data/urlhaus_raw.csv`: Dữ liệu nguồn URLhaus snapshot `2026-10-09` (giữ nguyên read-only).
- `data/urlhaus_clean.csv`: Dữ liệu đã làm sạch read-only, giữ nguyên URL đầy đủ (không gộp URL khác path/port cùng host).
- `config/scoring_config.json`: Cấu hình `half_life = 7.0` ngày và trọng số cấu hình được.
- `scripts/ingest_clean.py`: Kiểm tra schema, thống kê chất lượng, phát hiện bất thường timestamp, lưu `manifest.json` (SHA-256) và làm sạch dữ liệu.
- `scripts/score_rank.py`: Tính `age_days`, `freshness_score` (Baseline S0), phân tích metadata Actionability, tính `priority_score` (S1) và xuất CSV/Excel.
- `scripts/run_experiments.py`: Giữ nguyên `S0–S3` và thực hiện 3 phép thử lấy mẫu có kiểm soát tại cùng `snapshot_utc` (cố định seed `42, 102, 202`), đo rank correlation, Top-K overlap, unique host, Freshness, online ratio, thời gian và peak RAM.
- `scripts/test_dt132.py`: Kiểm thử đơn vị và trường hợp dữ liệu lỗi.
- `results/`: Chứa các artifact cốt lõi (`manifest.json`, `09_run_logs.json`, `01_anomaly_cases.csv`, `10_mau_100_ioc_audit.csv`) và 4 file Excel tổng hợp cho báo cáo (`DT132_ket_qua_tong_hop.xlsx`, `DT132_thuc_nghiem_mo_rong.xlsx`, `DT132_audit_100_ioc.xlsx`, `DT132_huong_dan_xac_minh_20_ioc.xlsx`). Các file CSV trung gian hoặc tái tạo được lưu tại `results/archive/`.

## 2. Liên hệ với khung lý thuyết CTI Sharing (Abraham et al., 2025)
- Tài liệu tham khảo: *Promoting research on cyber threat intelligence sharing in ecosystems* (DOI `10.1093/cybsec/tyaf016`).
- **Phạm vi liên hệ:** Bài báo cung cấp **khung lý thuyết và bối cảnh nghiên cứu về hệ sinh thái chia sẻ CTI** (CTI Sharing ecosystems), nhấn mạnh các vấn đề chất lượng dữ liệu feed, tính minh bạch nguồn gốc và nhu cầu đánh giá có kiểm chứng.
- **Phần tự thiết kế của nhóm (không gán là phương pháp có sẵn trong bài báo):** Toàn bộ pipeline kỹ thuật (`manifest.json` SHA-256, `dedup` giữ nguyên URL đầy đủ, kiểm tra bất thường timestamp) và hệ thống **scoring heuristics** (`Freshness` với `half_life = 7` ngày, `Status`, `Tags`, `Provenance`, cùng các cấu hình `S0–S3`) đều là **thiết kế thực nghiệm riêng của nhóm**, không phải phương pháp hay metric có sẵn trong bài báo Abraham et al. (2025).

## 3. Cài đặt & Chạy thực nghiệm
```bash
pip install -r requirements.txt
# Pipeline giua ky:
python scripts/ingest_clean.py
python scripts/score_rank.py
python scripts/run_experiments.py
python scripts/audit_sample_100.py
python scripts/prepare_manual_audit_20.py
python scripts/test_dt132.py

# Pipeline cuoi ky (M1 Entropy+TOPSIS, M2 Diversity Reranking, EDA, Ablation, Sensitivity, Bootstrap, Figures):
python scripts/run_final_research.py
python scripts/test_final_models.py

# Thu thap snapshot URLhaus online rieng (khi co mang / URLHAUS_AUTH_KEY):
# PowerShell: $env:URLHAUS_AUTH_KEY = "<your_key>"
python scripts/fetch_urlhaus_snapshot.py --mode api --out-dir data/snapshots
python scripts/run_temporal_eval.py

# Xac minh thu dong 100 IOC qua VirusTotal / ThreatFox (chi GET bao cao da co):
# PowerShell: $env:VT_API_KEY = "<your_key>"
python scripts/verify_audit_passive.py
```

## 4. Giới hạn thực nghiệm & Lưu ý chống thiên lệch
- **Rủi ro temporal leakage trên snapshot đơn:** Tập dữ liệu chỉ có một snapshot `2026-10-09 UTC`. Nếu giả lập cutoff quá khứ (`T1/T2`), các trường `url_status_clean`, `last_online_utc` (nhiều bản ghi lớn hơn cutoff quá khứ), `tags_clean`, `threat_clean`, `reporter_clean` vẫn mang thông tin tương lai tại thời điểm `2026-10-09`. Do đó, thực nghiệm đánh giá độ nhạy bằng **3 phép thử lấy mẫu có kiểm soát tại cùng một `snapshot_utc`**.
- **Chưa có ground truth:** Không có tập nhãn xác minh độc lập (từ SOC/SIEM/sandbox hoặc theo dõi dọc nhiều snapshot), nên **không tính false-positive rate** và không kết luận cấu hình nào tốt hơn tuyệt đối về hiệu quả tác chiến.
- **Thiên lệch đánh giá tuần hoàn (circular metric):** Việc dùng `url_status_clean` (`online`) vừa làm tiêu chí cộng điểm trong `S1–S3` vừa làm chỉ số đánh giá (`online_in_top100` / `online_ratio_top100`) tất yếu kéo tỷ lệ `online` ở `S1–S3` lên `100%` so với `S0`, chỉ phản ánh hành vi của công thức chấm điểm chứ không thay thế được ground truth.

## 5. Hướng dẫn xác minh thủ công an toàn cho mẫu 100 IOC Audit
- File đầu ra: `results/DT132_audit_100_ioc.xlsx` (3 sheet: `TomTat_XacMinh`, `Bang_Audit_100_IOC`, `PhanTich_Loi_Metadata_Host`).
- **Quy tắc an toàn bắt buộc:**
  1. **Tuyệt đối không mở trực tiếp URL IOC** trên trình duyệt thật hoặc máy trạm không cô lập; chỉ sử dụng cột `url_defanged` (`hxxp://`, `[.]`) khi đối chiếu.
  2. **Phân biệt metadata URLhaus với nguồn độc lập:** `status_urlhaus_snapshot` (`online`/`offline`) và `tags_urlhaus` chỉ là metadata nội tại của feed tại snapshot `2026-10-09`, **không được dùng làm ground truth**.
  3. **Xác minh thụ động qua nguồn độc lập:** Khi có quyền truy cập môi trường phân tích an toàn, tra cứu hash/URL/domain thụ động qua ít nhất 1–2 nguồn độc lập (như VirusTotal, URLScan, hồ sơ phân tích sandbox cô lập, log SOC/SIEM nội bộ).
  4. **Cập nhật nhãn trung thực:** Chỉ điền `nguon_xac_minh_doc_lap`, `thoi_diem_xac_minh`, `ket_luan` (`True Positive` / `False Positive` / `Inconclusive`) và `muc_do_tin_cay` khi có bằng chứng độc lập; **chỉ ước lượng false-positive sample rate sau khi đã xác minh đủ mạnh** (hiện tại tỷ lệ chưa xác minh là `100/100`).

## 6. Bảng hướng dẫn xác minh thủ công 20 IOC đại diện
- File đầu ra gọn: `results/DT132_huong_dan_xac_minh_20_ioc.xlsx` (2 sheet: `HuongDan_20_IOC`, `QuyTac_GioiHan`; bản CSV lưu tại `results/archive/13_mau_20_ioc_huong_dan_xac_minh.csv` khi dọn gọn).
- **Quy tắc chọn:** Lấy có chủ đích 20 IOC không trùng lặp từ `results/10_mau_100_ioc_audit.csv` gồm 5 nhóm (4 IOC/nhóm): `Top_S0`, `Top_S1`, `ThayDoiHangManh`, `Thieu_Tags`, `Offline`.
- **Giới hạn mẫu:** Đây là mẫu có chủ đích (purposive sample) phục vụ đánh giá thủ công có trọng tâm, **không** đại diện xác suất cho toàn bộ 72.648 IOC.
- **Hướng dẫn điền bằng chứng:**
  - Giữ nguyên cột `thoi_diem_xac_minh`, `ket_qua_xac_minh`, `phan_loai_du_kien` trống cho đến khi chuyên viên tra cứu thụ động xong trên các nguồn độc lập (`VirusTotal`, `URLScan.io`, `MalwareBazaar`, `Hybrid Analysis / Any.Run`, `Passive DNS / WHOIS`, `SOC/SIEM Telemetry`).
  - Chỉ gán `phan_loai_du_kien` thành `supported`, `contradicted`, hoặc `inconclusive` khi có bằng chứng thật đi kèm.
