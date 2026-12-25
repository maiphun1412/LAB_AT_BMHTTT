# DT132 — Tổng hợp Kết quả Thực nghiệm & Phát hiện Chính (Final Findings)

## 1. Xác minh phần giữa kỳ và phát hiện về đặc trưng
- Đã kiểm tra và tái tạo chính xác số liệu giữa kỳ trên **72.648 IOC** (snapshot `2026-10-09T17:02:07+00:00`, SHA-256 `30933ca26162a06f40afc66fe51f45a5003b599b01e9d5d5907f198c992c0f7a`).
- **Phát hiện quan trọng về `provenance_score`:** Trên toàn bộ 72.648 IOC, `provenance_score` có `min = max = mean = 1.0`, `std = 0.0` (zero variance). Việc S1–S3 gán trọng số thủ công `0.05–0.10` cho `provenance_score` không tạo ra bất kỳ phân biệt thứ hạng nào.
- **Trọng số Entropy (M1) fit trên `dev_split` (36.324 IOC, `seed=42`):**
  - `status_score`: `0.458854`
  - `freshness_score`: `0.438917`
  - `tags_score`: `0.052524`
  - `has_last_online`: `0.049704`
  - `provenance_score`: `0.000000` (tự động loại bỏ đặc trưng hằng số)
  - Kiểm tra trên `eval_split` (36.324 IOC còn lại) cho trọng số gần như trùng khớp (`0.458740 / 0.436104 / 0.054238 / 0.050918 / 0.0`), xác nhận không bị overfit hay leakage.

## 2. Kết quả định lượng S0 / S1 / S2 / S3 / M1 / M2 (N = 72.648 IOC)

| Mô hình | Mean Freshness @10 / @50 / @100 / @500 | Unique Host @10 / @50 / @100 / @500 | Online Ratio @100 | Tags Cov @100 / @500 | Spearman $\rho$ vs S0 | Thời gian (s) | Peak RAM (MB) |
|---|---|---|---:|---|---:|---:|---:|
| **S0_Baseline** | 0.997161 / 0.992922 / 0.991244 / 0.955581 | 10 / 21 / 37 / 237 | 0.88 | 0.76 / 0.570 | 1.000000 | 0.7923 | 48.84 |
| **S1_Balanced** | 0.992639 / 0.991310 / 0.984423 / 0.904886 | 6 / 8 / 26 / 96 | 1.00 | 1.00 / 1.000 | 0.562714 | 0.8548 | 48.83 |
| **S2_FreshnessHeavy** | 0.992639 / 0.991310 / 0.984423 / 0.907156 | 6 / 8 / 26 / 103 | 1.00 | 1.00 / 1.000 | 0.660665 | 0.9132 | 48.97 |
| **S3_MetadataHeavy** | 0.992639 / 0.991310 / 0.984423 / 0.901918 | 6 / 8 / 26 / 91 | 1.00 | 1.00 / 1.000 | 0.435936 | 0.8551 | 48.83 |
| **M1_Entropy_TOPSIS** | 0.992639 / 0.991310 / **0.987073 / 0.938245** | 6 / 8 / 26 / **240** | 1.00 | 1.00 / 0.664 | 0.612972 | 0.8552 | 59.37 |
| **M2_Diversity_Cap2** | 0.991663 / 0.974941 / 0.977394 / 0.901935 | 8 / **38 / 82 / 358** | 1.00 | 0.59 / 0.598 | 0.268063 | 1.1330 | 59.37 |

## 3. Kiểm chứng giả thuyết, Đánh đổi của M2 & Bootstrap theo cụm Host
- **Giả thuyết H1 (M1 vs S1):** **Được hỗ trợ một phần.** M1 tự động loại `provenance_score` (`w=0.0`), đạt `Mean Freshness@100` cao hơn S1 (`0.987073` vs `0.984423`) và thể hiện ưu thế rõ nhất ở **Top-500** (`Unique Host@500 = 240` vs `96`; `Mean Freshness@500 = 0.938245` vs `0.904886`). Tuy nhiên ở Top-100 vẫn trùng S1 `89/100` IOC do `github.com` chiếm `49/100` vị trí.
- **Giả thuyết H2 (M2 vs M1/S1) & Đánh đổi chi tiết (`tables/13_m2_top100_notags_and_dropped_m1.csv`):** **Được hỗ trợ kèm đánh đổi rõ ràng.**
  - M2 (`max_per_host=2`) loại **66 IOC** khỏi Top-100 M1 (`github.com`: 47, `130.12.180.212`: 11, `cdn.discordapp.com`: 4, `gitlab.com`: 3, `raw.githubusercontent.com`: 1; tất cả đều có `tags_cov=1.0`), nâng `Unique Host@100` từ **26 -> 82** (`+215.4%`) và `@500` từ **240 -> 358**.
  - Đổi lại, 66 IOC mới được đẩy vào Top-100 M2 có **41 IOC thiếu tags** (100% `online`, `has_last_online=1.0`, do `adliwahid` báo cáo, tuổi `0.0–0.2708` ngày, `freshness 0.9735–1.0`, thuộc 35 IP/host khác nhau, vốn đứng hạng `#128–#174` trong M1). Do đó `Tags Coverage@100` giảm từ `1.00 -> 0.59` (`mean_tag_count` từ `2.81 -> 1.92`) và `Mean M1 Score@100` giảm từ `0.987844 -> 0.964867`.
- **Kiểm chứng tính hợp lệ của Bootstrap 95% CI (`05_paired_bootstrap_ci.csv` vs `14_host_clustered_bootstrap_ci.csv`):**
  - **Vì sao không dùng 30-block bootstrap để suy diễn cho Full Dataset?** Trên `14_host_clustered_bootstrap_ci.csv`, 30 khối tách biệt theo host có kích thước lệch mạnh (`1.778–18.398` IOC/khối, `57–850` host/khối; riêng Block 9 chứa `raw.githubusercontent.com` 18.262 IOC nhưng chỉ 57 host; các khối nhỏ chỉ có 155–420 IOC `online`). Khi cắt cùng `K=100` trên khối nhỏ (~2.400 IOC, tức Top-4.1%) thay vì Full Dataset (72.648 IOC, Top-0.14%), M2 bị cạn IOC `online` nhanh hơn nên báo chênh lệch khác hẳn Full Dataset (`+21.70` host vs `+56` trên Full Dataset; Freshness `-0.08341` vs `-0.009679`). Do đó bảng `14_...` chỉ dùng để **chẩn đoán**, không dùng để suy diễn cho Full Dataset.
  - **Phương pháp hợp lệ & giới hạn suy luận trên Full Dataset:** `Unique Host@100` (`+56` host cho `M2 - M1`) là kết quả đo trực tiếp trên toàn bộ 72.648 IOC (**exact census**). Với các chỉ số cấp phần tử trên Top-100 (`05_paired_bootstrap_ci.csv`, Two-sample Bootstrap `n=100`, `n_boot=1000`, `seed=42`):
    - `M1 - S1`: `Mean Freshness@100 = +0.00265` (khoảng biến thiên mô tả `[+0.000506, +0.004939]`); `Mean Tag Count@100 = -0.18` (`[-0.40, +0.06]`).
    - `M2 - M1`: `Mean Freshness@100 = -0.009679` (`[-0.012731, -0.006570]`); `Mean Tag Count@100 = -0.89` (`[-1.30025, -0.48]`).
    - **Giới hạn bắt buộc khi diễn giải:** Hai tập Top-100 có **IOC trùng lặp giữa các phương pháp** (`M1` và `S1` trùng `89/100`; `M1` và `M2` trùng `34/100`) và có **phụ thuộc cụm theo host** (`github.com` chiếm `49/100` ở S1/M1). Do đó, Two-sample Bootstrap này **không phải kiểm định ghép cặp (paired test)** và **không dùng làm bằng chứng suy luận thống kê tổng quát** ngoài snapshot `2026-10-09`; nó chỉ mô tả độ biến thiên nội bộ trên chính Top-100 quan sát được.

## 4. Ablation, Sensitivity & Độ ổn định
- **Ablation M1:** Bỏ `tags_score` (`M1_No_tags_score`) làm hành vi M1 tiệm cận S0 (`Unique Host@100` tăng lên `36`, nhưng `tags_coverage_top100` giảm còn `0.74`). Bỏ `provenance_score` cho kết quả giống hệt `M1_Full` vì trọng số của nó vốn bằng `0.0`. Bỏ `status_score` làm `online_ratio_top100` giảm từ `1.00` xuống `0.95`.
- **Sensitivity Half-life (`3 / 7 / 14` ngày):** Xu hướng nhất quán ở cả 3 mức: khi `half_life` tăng, `mean_freshness_top100` của các mô hình đều tăng; **M2** luôn giữ `Unique Host@100` ở mức cao (`79–82` host) so với `26–31` của M1/S1.
- **Sensitivity `max_per_host` (`1 / 2 / 3 / 5`):** `Cap1` đạt tối đa `100/100` unique host nhưng `tags_coverage_top100` giảm còn `0.50`; `Cap2` cân bằng tốt (`82` unique host, `mean_freshness_top100 = 0.977394`, `tags_cov = 0.59`); `Cap5` giảm diversity còn `68` host.
- **Độ ổn định qua 3 mẫu kiểm soát (seed `42, 102, 202`):** **M2** giữ `Unique Host@100` ổn định ở `83–88` host (vs `38–48` ở S1 và `62–73` ở M1).

## 5. Trạng thái kiểm chứng Actionability (Ground Truth — 100/100 IOC)
- Đã hoàn tất tra cứu thụ động **100/100** IOC trong mẫu phân tầng qua `VirusTotal_v3_GET` + `ThreatFox_search_ioc` ([stratified_audit_100_ioc.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/audit/stratified_audit_100_ioc.csv), bảng tổng hợp theo tầng tại [audit_summary_by_stratum.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/audit/audit_summary_by_stratum.csv)):
  - `Top_S0` (20 IOC): `19 supported` (`95.0%`), `1 inconclusive` (`5.0%`), `0 contradicted` — nhưng chỉ **7/20** có ngữ cảnh `tags` (mức hữu ích phòng thủ cao), **12/20** thiếu `tags` (hữu ích trung bình).
  - `Top_S1` (20 IOC): `20 supported` (`100.0%`), `0 inconclusive`, `0 contradicted` — **20/20** có `tags`.
  - `Top_M1` (20 IOC): `20 supported` (`100.0%`), `0 inconclusive`, `0 contradicted` — **20/20** có `tags`.
  - `Top_M2` (20 IOC bổ sung từ Top-60 M2): `14 supported` (`70.0%`), `6 inconclusive` (`30.0%`), `0 contradicted` — cả 6 trường hợp `inconclusive` đều là IP botnet IoT `Mozi` cổng động có `1–2` engine VT gắn cờ (`malicious < 3`, `harmless = 56–57`).
  - `Random_Tail_Seed42` (20 IOC ngẫu nhiên ngoài Top-100): `19 supported` (`95.0%`), `1 inconclusive` (`5.0%`), `0 contradicted`.
- **Tổng hợp & Giới hạn diễn giải ([ground_truth_status.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/audit/ground_truth_status.csv) & [15_quality_tradeoff_matrix.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/15_quality_tradeoff_matrix.csv)):**
  - Tổng cộng: **`92` `supported` (`92.0%`)**, **`0` `contradicted` (`0.0%`)**, **`8` `inconclusive` (`8.0%`)**.
  - **Kiểm tra tính đại diện & phụ thuộc cụm host của 5 nhóm mẫu:** Do quy tắc lấy mẫu tuần tự không trùng lặp (`S0 -> S1 -> M1 -> M2`), `Top_S1` (hạng `7..26`) và `Top_M1` (hạng `27..46`) đều chỉ rơi vào **duy nhất `1` host (`github.com`)**; trong khi `Top_M2` (hạng `8..27` của M2) trải trên **`14` host**, và 6 ca `inconclusive` nằm trên **4 IP botnet IoT `Mozi`** (`115.51.129.41` x2, `218.16.164.2` x2, `42.57.180.68`, `219.154.155.199`). Nếu đối chiếu trên **đúng Top-20 thực tế (`rank <= 20`)** của từng phương pháp: `S0 = 19/20`, `S1 = 20/20`, `M1 = 20/20`, `M2 = 19/20` (`95%`). Vì vậy, **không được kết luận M1 hơn M2 về Actionability** từ độ lệch `20/20` vs `14/20` ở tầng bổ sung `Top_M2`.
  - **Không coi `malicious >= 3` trên VirusTotal là ground truth tuyệt đối hay Accuracy**, và **không tuyên bố False Positive Rate = 0% cho toàn feed**, vì còn `8%` ở trạng thái `inconclusive` và chưa có kiểm chứng sandbox động hay telemetry SOC/SIEM.
  - **Vai trò phương pháp:** **M1 (`Entropy + TOPSIS`)** là phương pháp đề xuất chính (khách quan, loại bỏ `provenance` hằng số, vượt S1 ở Freshness@100 và Unique Host@500); **M2 (`Diversity Cap=2`)** là biến thể mở rộng phục vụ kịch bản cần đa dạng hạ tầng, chấp nhận đánh đổi giảm `Tags Coverage@100` (`1.00 -> 0.59`).
