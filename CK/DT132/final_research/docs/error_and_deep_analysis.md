# DT132 — Phân tích Sâu & Phân tích Lỗi (Error & Deep Analysis)

## 1. Phân tích theo nhóm tuổi IOC (`tables/11_age_bucket_analysis.csv`)
| Nhóm tuổi | Số IOC | Tỷ lệ (%) | Online (%) | Thiếu Tags (%) | Thiếu `last_online` (%) | Unique Hosts |
|---|---:|---:|---:|---:|---:|---:|
| `<=1d` | 713 | 0.98% | 52.88% | **52.31%** | **34.22%** | 266 |
| `1-7d` | 19.398 | 26.70% | 80.89% | 3.98% | 1.52% | 1.887 |
| `7-30d` | 12.395 | 17.06% | 5.99% | 17.85% | 9.62% | 5.226 |
| `30-90d` | 29.244 | 40.25% | 1.74% | 10.95% | 18.55% | 10.762 |
| `>90d` | 10.898 | 15.00% | **100.00%** | 2.94% | 0.00% | 1.115 |

**Phát hiện quan trọng:**
- Nhóm rất mới (`<=1d`) có tới **52.31%** thiếu `tags` và **34.22%** thiếu `last_online` do các bot thu thập tự động (như `adliwahid`) đẩy URL lên trước khi kịp gắn nhãn phân tích.
- Nhóm `>90d` có **100.0% `online`** và `0%` thiếu `last_online` — phản ánh cơ chế lưu trữ của URLhaus dump (chỉ giữ lại các URL cũ vẫn còn hoạt động, các URL offline cũ đã bị loại bỏ khỏi dump).

## 2. Giải thích hiện tượng thực nghiệm giữa S1, M1 và M2
1. **Vì sao M1 chỉ cải thiện nhỏ so với S1 ở Top-100 (`89/100` trùng nhau)?**
   - Trong Top-50 của cả S1 và M1, mọi IOC đều đạt bão hòa các đặc trưng metadata (`status=online`, `tags_score=1.0`, `has_last_online=1.0`), nên thứ tự Top-50 chỉ còn phụ thuộc `freshness_score`.
   - Cả S1 và M1 đều bị `github.com` chiếm **49/100** vị trí Top-100.
   - Tuy nhiên, khi mở rộng ra **Top-500**, sự khác biệt bộc lộ rất rõ: **M1** đạt `Unique Host@500 = 240` (vs `96` của S1) và `Mean Freshness@500 = 0.938245` (vs `0.904886` của S1), vì trọng số Entropy cho `tags_score` chỉ là `0.0525` thay vì `0.10` như S1.
2. **Vì sao M2 đạt 82 host/Top-100 nhưng `tags_coverage_top100` giảm xuống `0.59`?**
   - Ở Top-100 của M2 có đúng **41/100** IOC không có `tags` — toàn bộ 41 IOC này đều là URL `online` rất mới (`<= 1 ngày`) do reporter `adliwahid` đóng góp trên các địa chỉ IP riêng lẻ khác nhau (`42.232.238.114`, `42.232.179.113`, v.v.).
   - Khi M2 cắt 47 URL dư của `github.com` và 11 URL dư của `130.12.180.212`, các IOC `online` rất mới của `adliwahid` (vốn đứng hạng 128–170 trong M1) được đẩy lên Top-100. Đây là sự **đánh đổi thực tế** của dữ liệu URLhaus, không phải lỗi thuật toán.

## 3. Các trường hợp đảo thứ hạng tiêu biểu (`tables/12_rank_shift_contradictions.csv`)
- **Trường hợp 1 (`id=3947060`, `hxxp://42[.]232[.]238[.]114:40830/i`):** `age=0.0`, `online`, không tags. Đứng **#1** ở S0, tụt xuống **#1.455** ở S1, phục hồi lên **#128** ở M1 và vào Top-100 (**#54**) ở M2.
- **Trường hợp 2 (`id=3947029`, `hxxps://github[.]com/lanferry/FiveM-Server-Unban/raw/HEAD/Silentum_Spoofer.exe`):** Đứng **#33** ở S0, **#15** ở S1 & M1, nhưng bị M2 đẩy xuống **#29.074** (`overflow`) vì `github.com` đã đủ 2 suất ưu tiên.

## 4. Kiểm chứng tính hợp lệ của Bootstrap CI & Sai lệch tỷ lệ $K/N$ (`14_host_clustered_bootstrap_ci.csv` vs `05_paired_bootstrap_ci.csv`)
- **Vì sao 30 Host-Disjoint Blocks (`14_...`) không suy diễn được cho Full Dataset?**
  - Kích thước 30 khối lệch cực đoan (`1.778–18.398` IOC/khối, `57–850` host/khối): Block 9 chứa `raw.githubusercontent.com` (`18.262` IOC, chỉ `57` host), Block 11 chứa `github.com` (`2.581` IOC, `302` host), trong khi 24 khối còn lại chỉ có `~1.778–2.074` IOC/khối và `155–420` IOC `online`.
  - Top-100 trên khối nhỏ `~1.800` IOC tương đương **Top-5.5%**, không tương đương **Top-0.14%** trên Full Dataset `72.648` IOC. Do cạn IOC `online` trong các khối nhỏ, `M2 - M1` trên 30 khối chỉ tăng `+21.70` host và giảm Freshness `-0.08341` (khác với `+56` host và `-0.009679` trên Full Dataset).
- **Cách sửa hợp lệ:** Dùng **Exact Census** cho `Unique Host@K` trên Full Dataset (`+56` host cho `M2 - M1`), và dùng **Two-sample Bootstrap trên chính Top-100 của Full Dataset** (`05_paired_bootstrap_ci.csv`, `n=100`, `n_boot=1000`) cho `Mean Freshness@100` (`-0.009679`, 95% CI `[-0.012731, -0.006570]`) và `Mean Tag Count@100` (`-0.89`, 95% CI `[-1.30025, -0.48]`). Bảng `14_...` được gắn nhãn `DIAGNOSTIC_ONLY_NOT_FOR_FULL_DATASET_INFERENCE`.
