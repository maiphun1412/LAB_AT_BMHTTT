# DT132 — Bảng ánh xạ từ cơ sở bài báo đến phương pháp thực nghiệm

## 1. Phân định rõ nguồn gốc khoa học
| Thành phần | Nguồn gốc | Phạm vi & Vai trò trong DT132 |
|---|---|---|
| **Abraham et al. (2025)** — *Promoting research on cyber threat intelligence sharing in ecosystems*, DOI `10.1093/cybsec/tyaf016` | Bài báo gốc (Cơ sở lý thuyết) | Cung cấp bối cảnh lý thuyết về hệ sinh thái chia sẻ CTI, các thách thức về chất lượng dữ liệu threat feed, tính minh bạch nguồn gốc (provenance) và nhu cầu đánh giá có kiểm chứng. **Không cung cấp thuật toán chấm điểm hay xếp hạng IOC.** *(Lưu ý: Trong phiên bản offline hiện tại không truy cập Internet nên chỉ trích dẫn đúng phạm vi đã ghi nhận từ hồ sơ nghiên cứu gốc; chưa đọc toàn văn trực tuyến.)* |
| **Shannon Entropy Weighting & TOPSIS** | Phương pháp MCDM chuẩn mực (Shannon, 1948; Hwang & Yoon, 1981) | Được nhóm **tự đề xuất áp dụng** vào bài toán xếp hạng IOC của DT132 (mô hình **M1**) nhằm thay thế việc gán trọng số thủ công trong **S1–S3**. |
| **Diversity-aware Reranking (M2)** | Đóng góp thiết kế riêng của **DT132** | Thuật toán hậu xử lý tất định (`max_per_host`) do nhóm tự thiết kế nhằm giải quyết hiện tượng một số ít host (như `github.com`) chiếm lĩnh Top-K. |
| **Pipeline Ingest, Cleaning, Freshness & Benchmark** | Đóng góp kỹ thuật riêng của **DT132** | Toàn bộ mã nguồn xử lý CSV URLhaus, kiểm tra SHA-256, phát hiện anomaly timestamp, hàm suy giảm mũ Freshness, bộ thử nghiệm kiểm soát 3 seed, Paired Bootstrap và bảng audit defanged. |
| **URLhaus (abuse.ch)** | Nguồn dữ liệu thực nghiệm | Cung cấp dữ liệu IOC công khai (CSV dump snapshot `2026-10-09T17:02:07+00:00`, 72.648 IOC) kèm điều khoản sử dụng tại `https://urlhaus.abuse.ch/api/`. |

## 2. Bảng ánh xạ chi tiết (Paper-to-Method Mapping)

| Khái niệm / Vấn đề từ bối cảnh CTI (Abraham et al., 2025) | Hiện tượng quan sát trên URLhaus (DT132) | Thiết kế & Kiểm chứng trong DT132 |
|---|---|---|
| **Chất lượng & Độ tươi mới (Timeliness / Freshness)** của CTI feed ảnh hưởng trực tiếp tới khả năng phản ứng | Tuổi IOC trải dài từ `0.0` đến `3047.79` ngày (trung vị `38.29` ngày); `50%` IOC có `freshness_score <= 0.0226` | Baseline **S0** (`2^(-age_days / half_life)`) và phân tích độ nhạy `half_life = 3 / 7 / 14` ngày. |
| **Tính khả thi hành động (Actionability) & Siêu dữ liệu (Metadata)** | `9.47%` thiếu `tags`; `9.85%` thiếu `last_online`; `61.16%` ở trạng thái `offline` tại snapshot | Trích xuất `status_score`, `tags_score`, `has_last_online` và đánh giá qua **S1–S3**, **M1**, cùng Ablation từng đặc trưng. |
| **Tính minh bạch nguồn gốc (Provenance)** | Trong URLhaus dump đơn lẻ, 100% dòng đều có `reporter`, `urlhaus_link`, `threat = malware_download` (`std = 0`) | Chứng minh thực nghiệm: **S1** gán trọng số thủ công `0.10` cho `provenance_score` là dư thừa; **M1 (Entropy)** tự động phát hiện zero-variance và gán `w = 0.0`. |
| **Độ tin cậy & Rủi ro tập trung / thiên lệch dữ liệu** | `raw.githubusercontent.com` (`25.14%`) và `github.com` (`3.55%`) chiếm gần 29% toàn feed, khiến Top-50 của **S1/M1** chỉ có `8` host duy nhất | Đề xuất **M2 (Diversity-aware Reranking)** giới hạn `max_per_host = 2`, nâng Unique Host@50 từ `8` lên `38` và @100 từ `26` lên `82`, đồng thời đo lường rõ mức đánh đổi. |
| **Nhu cầu đánh giá có kiểm chứng (Ground Truth)** | Metadata nội tại của feed không thể tự chứng minh mức độ chính xác ngoài thực tế | Thiết kế mẫu audit phân tầng 100 IOC (`stratified_audit_100_ioc.csv`), tách biệt `supported / contradicted / inconclusive`, giữ `Precision@K = NOT ESTIMABLE` khi chưa tra cứu nguồn độc lập. |
