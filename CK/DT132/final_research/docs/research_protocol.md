# DT132 — Giao thức nghiên cứu thực nghiệm (Research Protocol)

## 1. Thông tin chung
- **Đề tài:** Đánh giá chất lượng Threat Feed theo Freshness và Actionability (Nghiên cứu trường hợp URLhaus).
- **Dữ liệu chuẩn:** `data/urlhaus_raw.csv` (72.648 IOC, snapshot `2026-10-09T17:02:07+00:00`, SHA-256: `30933ca26162a06f40afc66fe51f45a5003b599b01e9d5d5907f198c992c0f7a`).
- **Đơn vị phân tích:** Full URL (không gộp các URL khác path/port chỉ vì cùng host).

## 2. Câu hỏi nghiên cứu (Research Questions)
- **RQ1:** Khi kết hợp các đặc trưng *Freshness* và *Actionability metadata* (`url_status`, `tags`, `last_online` completeness, `provenance`) bằng phương pháp trọng số khách quan dựa trên dữ liệu (*Shannon Entropy + TOPSIS*, **M1**), thứ hạng Top-K có khắc phục được tình trạng trọng số thủ công gán cho đặc trưng không có độ phân biệt và cải thiện tính nhất quán so với **S0 (Freshness Only)** và **S1 (Weighted Scoring)** hay không?
- **RQ2:** Việc bổ sung cơ chế tái xếp hạng đa dạng host (*Diversity-aware Reranking*, **M2**) có làm tăng đáng kể *Unique Host Coverage@K* so với **S1** và **M1** hay không, và mức đánh đổi đối với *Freshness@K* và *Tags Coverage@K* là bao nhiêu?

## 3. Giả thuyết nghiên cứu (Hypotheses)
- **H1:** Trên dữ liệu URLhaus, *Entropy Weighting* (**M1**) sẽ tự động loại bỏ các đặc trưng có phương sai bằng 0 (trọng số = 0) và cho *Mean Freshness@100* cùng độ tương đồng thứ hạng với **S0** cao hơn **S1** trong khi vẫn duy trì tỷ lệ `online` và độ phủ metadata ở mức tương đương.
- **H2:** *Diversity-aware Reranking* (**M2**, `max_per_host = 2`) sẽ làm tăng đáng kể *Unique Host Coverage@50/100* (kiểm chứng bằng Paired Bootstrap 95% CI không chứa 0) so với **M1** và **S1**, với mức đánh đổi giảm nhẹ *Mean Freshness@100* (< 0.05).

## 4. Tiêu chí thành công (Success Criteria)
1. **Khách quan & chống leakage:** Trọng số Entropy được fit trên tập `dev_split` (50%, `seed=42`) và cố định trước khi đánh giá; độ lệch trọng số giữa `dev_split` và `eval_split` < 0.01.
2. **Cải thiện đa dạng host có ý nghĩa thống kê:** Khoảng tin cậy 95% Paired Bootstrap (30 khối độc lập, 1.000 lần lặp) cho chênh lệch `Unique Host@100` giữa **M2** và **M1/S1** nằm hoàn toàn phía trên 0.
3. **Tái lập & kiểm thử:** Toàn bộ pipeline offline chạy bằng 1 lệnh CLI duy nhất; toàn bộ unit/integration/negative tests đạt PASS.
4. **Trung thực ground truth:** Không sử dụng `url_status` nội tại của feed làm ground truth; các chỉ số cần nhãn ngoài (`Precision@K`, `False Positive Rate`) chỉ tính khi có xác minh độc lập đủ mạnh, nếu chưa đủ phải ghi rõ `NOT ESTIMABLE`.

## 5. Thiết kế đánh giá (Evaluation Design)
- **Mô hình đối chiếu trên cùng dữ liệu & điều kiện:**
  - `S0_Baseline`: Freshness Only (`half_life = 7.0` ngày).
  - `S1_Balanced`: Weighted Scoring (`0.50 / 0.30 / 0.10 / 0.10`).
  - `S2_FreshnessHeavy`: (`0.70 / 0.15 / 0.10 / 0.05`).
  - `S3_MetadataHeavy`: (`0.30 / 0.40 / 0.20 / 0.10`).
  - `M1_Entropy_TOPSIS`: Shannon Entropy Weighting (fit trên dev) + TOPSIS.
  - `M2_Diversity_Cap2`: M1 + Greedy Capped Reranking (`max_per_host = 2`).
- **Phép thử có kiểm soát:** 3 mẫu ngẫu nhiên kích thước 1/3 tập dữ liệu (`24.216` IOC/mẫu) tại cùng `snapshot_utc` với seed cố định `42, 102, 202` (không gọi là temporal validation).
- **Chỉ số đo lường:** `Freshness@10/50/100` (mean, median), `Unique Host Coverage@10/50/100`, `Top-K overlap`, `Spearman rho`, `Kendall tau`, `online_ratio`, `tags_coverage`, `last_online_coverage`, `elapsed_sec`, `peak_ram_mb`, Paired Bootstrap 95% CI, Ablation (M1), Sensitivity (`half_life` 3/7/14 ngày và `max_per_host` 1/2/3/5).

## 6. Giới hạn nghiên cứu (Limitations — tối thiểu 5 điểm)
1. **Dữ liệu đơn snapshot (Single Static Snapshot):** Hiện chỉ có 1 snapshot (`2026-10-09 UTC`), chưa có chuỗi snapshot đa thời điểm để thực hiện *temporal validation* thực sự.
2. **Thiếu nhãn xác minh độc lập (Ground Truth Gap):** Chưa thực hiện tra cứu thụ động qua VirusTotal/ThreatFox (0/100 IOC đã xác minh), nên `Precision@K` và `False Positive Rate` ở trạng thái `NOT ESTIMABLE`.
3. **Thiên lệch tuần hoàn (Circular Evaluation Bias):** Việc dùng `url_status_clean = online` và `tags` vừa làm feature đầu vào cho `S1–S3/M1` vừa làm chỉ số quan sát ở Top-K chỉ phản ánh hành vi của công thức xếp hạng, không thay thế được xác minh độc lập.
4. **Độ nhạy với đặc trưng hằng số:** Trên snapshot này, `provenance_score` bằng `1.0` ở 100% bản ghi; điều này khiến Entropy tự động loại bỏ `provenance_score`, nhưng nếu nguồn dữ liệu mở rộng sang nhiều feed khác nhau thì phân bố provenance sẽ thay đổi.
5. **Đánh đổi của Diversity Reranking (M2):** Giới hạn `max_per_host` giúp giảm độc chiếm của các kho lưu trữ lớn (như `github.com`, `raw.githubusercontent.com`), nhưng có thể đẩy các IOC ít tag hoặc cũ hơn từ các host nhỏ lẻ lên Top-100.
6. **Bất thường đồng bộ timestamp:** Có `950` bản ghi có `last_online > snapshot_utc` do độ trễ đồng bộ dump của URLhaus; pipeline giữ nguyên dữ liệu gốc và chỉ dùng cờ `has_last_online` nhị phân để tránh nhiễu số học.
