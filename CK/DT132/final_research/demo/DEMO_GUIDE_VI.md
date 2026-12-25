# HƯỚNG DẪN DEMO BẢO VỆ ĐỒ ÁN CUỐI KỲ — DT132 (5–8 PHÚT, OFFLINE 100%)

## 1. Mở VS Code ở đâu & Xem file code nào
- Mở VS Code tại thư mục gốc cuối kỳ: `D:\Mechamhoc\LAB_AT_BMHTTT\CK\DT132`
- Các file cần mở sẵn trong tab:
  1. [score_rank.py](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/scripts/score_rank.py) — Hàm suy giảm mũ `Freshness` (S0) và `Weighted Scoring` (S1–S3).
  2. [m1_m2_models.py](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/scripts/m1_m2_models.py) — Mô hình **M1** (`fit_entropy_weights`, `score_topsis`) và **M2** (`rerank_diversity`).
  3. [run_final_research.py](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/scripts/run_final_research.py) — Pipeline thực nghiệm tổng hợp.
  4. [verify_audit_passive.py](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/scripts/verify_audit_passive.py) — Quy trình xác minh thụ động (không truy cập URL độc hại).

## 2. Cách giải thích Baseline (S0/S1) vs Cải tiến (M1/M2)
- **S0 (Freshness Only):** Chỉ xếp hạng theo độ mới (`2^(-age_days / 7)`). Nhược điểm: đưa cả IOC `offline` hoặc thiếu `tags` lên Top-10.
- **S1 (Weighted Scoring):** Cộng tuyến tính theo trọng số thủ công (`0.50/0.30/0.10/0.10`). Nhược điểm: gán `0.10` cho `provenance_score` dù `provenance_score = 1.0` ở 100% dữ liệu (`std = 0`), và bị `github.com` chiếm 49/100 vị trí Top-100.
- **M1 (Entropy + TOPSIS):** Dùng Shannon Entropy trên tập `dev_split` (50%, `seed=42`) tự động phát hiện `provenance_score` có phương sai 0 (`w = 0.0`) và tính trọng số khách quan (`status=0.459`, `freshness=0.439`, `tags=0.053`, `has_last_online=0.050`), sau đó xếp hạng bằng TOPSIS.
- **M2 (M1 + Diversity Reranking):** Hậu xử lý tất định giới hạn tối đa `max_per_host = 2` trong nhóm ưu tiên để tránh một host độc chiếm Top-K.

## 3. Kịch bản Demo CLI 5–7 phút (PowerShell + Terminal, Không Web)
Mở PowerShell tại `D:\Mechamhoc\LAB_AT_BMHTTT\CK\DT132`:

- **Kiểm tra sẵn sàng trước buổi bảo vệ (41 tests + 26 artifacts):**
  ```powershell
  python -B final_research/demo/demo_check.py
  ```
- **Chạy tự động toàn bộ 6 bước demo bằng một lệnh (~2,5 giây):**
  ```powershell
  python -B final_research/demo/demo_cli.py --auto
  ```
- **Chạy chế độ menu tương tác (khuyến nghị khi trình bày từng bước):**
  ```powershell
  python -B final_research/demo/demo_cli.py
  ```

| Thời lượng | Bước / Lệnh thao tác | Kết quả cần quan sát trên Terminal | Lời thuyết trình ngắn |
|---|---|---|---|
| 0:00–1:00 | Chọn `1` (Xem dữ liệu) | `72.648` IOC, `18.340` unique hosts, snapshot `2026-10-09 UTC`, thiếu `tags` `9,47%`, `959` anomaly, `raw.githubusercontent.com` chiếm `25,14%`. | "Dữ liệu đầu vào là 72.648 IOC từ URLhaus tại mốc 09/10/2026. Em giữ nguyên URL đầy đủ và gắn cờ 959 ca bất thường thay vì xóa dữ liệu." |
| 1:00–2:15 | Chọn `2` (Chạy mô hình) | Thời gian tính lại ~`0,5–0,9s`; `provenance_score` tự nhận `w = 0,000000`; M1 đạt `Freshness@100 = 0,987073`, M2 đạt `Host@100 = 82`. | "Pipeline chạy lại trực tiếp trên toàn bộ 72.648 IOC trong dưới 1 giây. Entropy tự động loại biến hằng số provenance và không bị rò rỉ dữ liệu eval." |
| 2:15–3:30 | Chọn `3` → nhập `3947060` rồi `github.com` | `#3947060`: `S0=#1 → S1=#1455 → M1=#128 → M2=#54`, Evidence `inconclusive`. Với `github.com`: báo `2.581` IOC cùng host và hiển thị IOC hạng M1 cao nhất. | "Với IOC #3947060 rất mới nhưng thiếu tags, S1 phạt tụt xuống #1455, còn M1 đưa lên #128 và M2 đưa vào Top-100 (#54). Điểm TOPSIS là mức ưu tiên, không phải kết luận độc hại." |
| 3:30–4:45 | Chọn `4` → nhập `Top-K=100`, `Cap=2` | `Unique Host`: `26 → 82` (`+56` host), `Mean Freshness`: `0,987073 → 0,977394`, `Tags Coverage`: `1,00 → 0,59`, `66` IOC đẩy / bổ sung. | "Giới hạn 2 IOC/host giúp đa dạng hạ tầng tăng gấp 3,15 lần ở Top-100, đổi lại Tags Coverage giảm còn 0,59 do kéo 41 IOC mới thiếu tags lên." |
| 4:45–5:45 | Chọn `5` (Bằng chứng & kết quả) | Audit 100 IOC (`92 supported`, `8 inconclusive`, `72.548 NOT_CHECKED`), Benchmark, Ablation, 3 seed (`83–88` host cho M2) và đường dẫn 4 biểu đồ PNG. | "100 IOC được tra cứu thụ động qua VT/ThreatFox cho 92 supported và 8 inconclusive; kết quả này không phải Accuracy hay FPR toàn feed." |
| 5:45–6:30 | Chọn `6` → `both`, `M2`, `100` | Xuất `dt132_M2_top100.csv` và `.json` vào `final_research/demo/cli_output/` (URL đã defang, chống formula injection). | "Kết quả xếp hạng được xuất an toàn vào thư mục demo riêng mà không ghi đè bất kỳ artifact nghiên cứu gốc nào." |

## 4. Kết quả Excel & Biểu đồ PNG cần mở khi trình bày
- **Excel tổng hợp (11 sheets):** [benchmark_summary.xlsx](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/benchmark_summary.xlsx) (mở sheet `Benchmark_S0_M2`, `Entropy_Weights`, `Paired_Bootstrap_CI`, `Age_Buckets`, `Rank_Shift_Cases`).
- **4 Biểu đồ PNG trong `final_research/figures/`:**
  1. [fig1_eda_age_and_status.png](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/figures/fig1_eda_age_and_status.png) — Phân bố tuổi & thiếu hụt metadata trên 72.648 IOC.
  2. [fig2_entropy_weights_and_ablation.png](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/figures/fig2_entropy_weights_and_ablation.png) — Trọng số Entropy tự loại bỏ `provenance` (`w=0`) & Ablation M1.
  3. [fig3_tradeoff_host_vs_freshness.png](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/figures/fig3_tradeoff_host_vs_freshness.png) — Đánh đổi `Unique Host@100` vs `Mean Freshness@100`.
  4. [fig4_sensitivity_halflife_and_stability.png](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/figures/fig4_sensitivity_halflife_and_stability.png) — Độ nhạy half-life (`3/7/14` ngày) & ổn định qua 3 seed (`42, 102, 202`).

## 5. Chỉ số chính cần nhấn mạnh (Số liệu thực đo trên 72.648 IOC)
| Mô hình | Mean Freshness @100 / @500 | Unique Host @100 / @500 | Online Ratio @100 | Tags Cov @100 |
|---|---|---|---|---|
| **S0_Baseline** | 0.9912 / 0.9556 | 37 / 237 | 0.88 | 0.76 |
| **S1_Balanced** | 0.9844 / 0.9049 | 26 / 96 | 1.00 | 1.00 |
| **M1_Entropy_TOPSIS** | **0.9871 / 0.9382** | 26 / **240** | 1.00 | 1.00 |
| **M2_Diversity_Cap2** | 0.9774 / 0.9019 | **82 / 358** | 1.00 | 0.59 |

## 6. Demo một IOC thực tế đổi thứ hạng (Defanged)
Mở [12_rank_shift_contradictions.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/12_rank_shift_contradictions.csv):
- **IOC `id=3947060`**: `hxxp://42[.]232[.]238[.]114:40830/i` (`age=0.0`, `freshness=1.0`, `online`, không tags, reporter `adliwahid`).
  - **S0:** Hạng `#1` (mới nhất).
  - **S1:** Tụt xuống `#1455` (bị phạt nặng vì thiếu tags).
  - **M1:** Phục hồi lên `#128` (Entropy chỉ gán trọng số `0.0525` cho tags).
  - **M2:** Lên `#54` (vào Top-100 nhờ cắt bớt sự độc chiếm của `github.com`).
- Ngược lại, **IOC `id=3947029`** (`hxxps://github[.]com/lanferry/FiveM-Server-Unban/raw/HEAD/Silentum_Spoofer.exe`) đứng `#15` ở S1/M1 nhưng bị M2 đẩy xuống `#29.074` vì `github.com` đã đủ 2 suất ưu tiên.

## 7. Cách trình bày sự đánh đổi Freshness – Coverage (Kèm kiểm chứng đối chiếu M1/M2)
- Nhấn mạnh: Trên Full Dataset (`72.648` IOC, **exact census**), M2 (`max_per_host=2`) loại **66 IOC** khỏi Top-100 M1 (`github.com`: 47, `130.12.180.212`: 11, `cdn.discordapp.com`: 4, `gitlab.com`: 3, `raw.githubusercontent.com`: 1), giúp tăng `Unique Host@100` từ **26 lên 82** (**`+56` host**, `+215.4%`).
- Đánh đổi trung thực (xem [13_m2_top100_notags_and_dropped_m1.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/13_m2_top100_notags_and_dropped_m1.csv) và [05_paired_bootstrap_ci.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/05_paired_bootstrap_ci.csv)): `Mean Freshness@100` giảm nhẹ `-0.009679` (`0.9871 -> 0.9774`, khoảng biến thiên mô tả trên Top-100: `[-0.012731, -0.006570]`), `Mean Tag Count@100` giảm `-0.89` (`2.81 -> 1.92`, `[-1.30025, -0.48]`, `Tags Coverage@100` `1.00 -> 0.59`) vì **41 IOC** `online` rất mới (`age <= 0.27` ngày, `freshness 0.9735–1.0`, `has_last_online=1.0`) của `adliwahid` trên 35 IP độc lập (không có tags) được đẩy lên Top-100. `Online Ratio@100` và `Last Online Coverage@100` vẫn giữ `1.00`. *(Lưu ý: Không diễn giải Bootstrap Top-100 như kiểm định ghép cặp hay suy luận tổng quát vì 2 tập Top-100 có IOC trùng lặp và phụ thuộc host; cũng không dùng 30-block bootstrap để suy diễn cho Full Dataset do sai lệch tỷ lệ $K/N$.)*

## 8. Cách giải thích Actionability và giới hạn xác minh
- Không dùng `url_status` hay `tags` của URLhaus làm ground truth (tránh circular evaluation).
- Đã hoàn tất tra cứu thụ động **100/100** IOC phân tầng defanged qua `VirusTotal_v3_GET` + `ThreatFox_search_ioc` ([stratified_audit_100_ioc.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/audit/stratified_audit_100_ioc.csv), [audit_summary_by_stratum.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/audit/audit_summary_by_stratum.csv)):
  - Tổng cộng: **`92 supported`**, **`0 contradicted`**, **`8 inconclusive`** (`Top_S0`: 19/20, `Top_S1`: 20/20, `Top_M1`: 20/20, `Top_M2`: 14/20, `Random_Tail`: 19/20).
- **Giới hạn & Lưu ý đại diện mẫu:** `Top_S1` và `Top_M1` thực chất đều chỉ có **1 host duy nhất (`github.com`)**, còn `Top_M2` có **14 host**; nếu xét trên **đúng Top-20 thực tế (`rank <= 20`)** thì M2 đạt **`19/20`** (gần bằng M1 `20/20`). Do đó **không kết luận M1 hơn M2 về Actionability**, không coi `malicious >= 3` là ground truth tuyệt đối/Accuracy, và không coi `inconclusive` là `benign`. Bảng tổng hợp đánh đổi: [15_quality_tradeoff_matrix.csv](file:///D:/Mechamhoc/LAB_AT_BMHTTT/CK/DT132/final_research/tables/15_quality_tradeoff_matrix.csv).

## 9. 10 câu hỏi giảng viên có thể hỏi & Trả lời ngắn
1. **Em có dùng thuật toán chấm điểm từ bài báo Abraham (2025) không?**
   -> Không. Abraham (2025) chỉ cung cấp cơ sở lý thuyết CTI sharing & Actionability; S0–S3, M1 (Entropy+TOPSIS) và M2 (Diversity Reranking) là phần đề tài tự triển khai và kiểm chứng.
2. **Tại sao `provenance_score` có trọng số bằng 0 trong M1?**
   -> Vì trên 72.648 IOC của URLhaus, 100% dòng đều có `reporter`, `urlhaus_link` và `threat = malware_download` (`std = 0`). Entropy tự động loại bỏ đặc trưng hằng số này.
3. **Làm sao đảm bảo M1 không bị data leakage khi tính Entropy?**
   -> Trọng số Entropy chỉ được fit trên `dev_split` (50% ngẫu nhiên, `seed=42`) rồi đóng băng trong `model_config.json` trước khi chấm điểm toàn tập và đánh giá.
4. **Tại sao Top-50 của S1 và M1 có nhiều chỉ số giống nhau?**
   -> Vì 50 IOC đầu đều bão hòa ở `online`, `tags=1.0`, `has_last_online=1.0`, nên thứ tự chỉ còn phụ thuộc `freshness_score`. Khác biệt của M1 rõ nhất ở `Top-500` (`Unique Host@500 = 240` vs `96` của S1).
5. **Tại sao M2 làm giảm `Tags Coverage@100` từ 1.00 xuống 0.59?**
   -> Do khi giới hạn `github.com` tối đa 2 IOC, 41 IOC `online` rất mới (`<=1 ngày`) trên IP riêng lẻ do `adliwahid` báo cáo (chưa có tags) được đẩy lên Top-100.
6. **Vì sao đề tài chọn `max_per_host = 2` thay vì `1` hay `5`?**
   -> `max_per_host = 2` được cố định trước theo thiết kế, và bảng Sensitivity (`1/2/3/5`) cho thấy `Cap=2` cân bằng tốt: đạt `82` unique host (so với `68` ở `Cap=5`) mà `tags_coverage` vẫn cao hơn `Cap=1` (`0.59` vs `0.50`).
7. **Tại sao không dùng Machine Learning (như XGBoost/Random Forest)?**
   -> Vì tập dữ liệu chưa có nhãn ground truth độc lập (`Precision/FPR = NOT ESTIMABLE`). Dùng ML không có nhãn thật sẽ rơi vào circular learning (học lại chính rule của URLhaus).
8. **Tại sao nhóm tuổi `>90 ngày` lại có 100% `online`?**
   -> Đây là đặc điểm lưu trữ của URLhaus dump: các URL cũ đã `offline` thường bị dọn/archive khỏi dump, chỉ còn các URL lâu năm vẫn `online`.
9. **Các phép thử `seed 42, 102, 202` có phải temporal validation không?**
   -> Không. Đó là 3 mẫu ngẫu nhiên có kiểm soát tại cùng `snapshot_utc = 2026-10-09`. Để làm temporal validation thật cần thu thập thêm snapshot mới qua `fetch_urlhaus_snapshot.py` và chạy `run_temporal_eval.py`.
10. **Nếu một IOC không tìm thấy trên VirusTotal (404), có thể coi là False Positive không?**
    -> Tuyệt đối không. Không có báo cáo độc lập chỉ được gán `inconclusive`, không bao giờ coi là `benign` hay `false positive`.

## 10. Cam kết an toàn Offline
- Toàn bộ buổi demo chạy **100% offline** từ `CK\DT132`, không cần mạng, không cần API key, mọi URL hiển thị đều đã defang (`hxxp://`, `[.]`), không truy cập IOC độc hại.
