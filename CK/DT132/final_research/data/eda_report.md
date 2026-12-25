# DT132 — Báo cáo Khám phá Dữ liệu (EDA Report)

## 1. Tổng quan nguồn dữ liệu
- **Nguồn:** abuse.ch URLhaus Database Dump (CSV)
- **File gốc:** `data/urlhaus_raw.csv` (giữ nguyên read-only)
- **SHA-256:** `30933ca26162a06f40afc66fe51f45a5003b599b01e9d5d5907f198c992c0f7a`
- **Thời điểm snapshot (UTC):** `2026-10-09T17:02:07+00:00`
- **Tổng số dòng thô / sạch:** `72.648` / `72.648` (0 dòng bị loại, 0 trùng ID, 0 trùng exact URL).

## 2. Phân bố tuổi IOC (`age_days` tại thời điểm snapshot)
| Chỉ số | Min | P10 | P25 | Median | Mean | P75 | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `age_days` (ngày) | 0.0000 | 3.3535 | 4.4442 | 38.2923 | 85.9934 | 74.4172 | 109.1205 | 3047.7867 |

- Phân bố lệch phải rất mạnh: 25% IOC mới nhất có tuổi dưới `4.44` ngày, nhưng trung bình lên tới `85.99` ngày do các IOC cũ tồn đọng tới hơn 8 năm (`3047.79` ngày).

## 3. Phân bố trạng thái, tags, host và metadata thiếu
- **Trạng thái (`url_status_clean`):**
  - `offline`: `44.430` (`61.16%`)
  - `online`: `28.218` (`38.84%`)
- **Dữ liệu thiếu (Missing / None):**
  - `tags`: thiếu `6.881` dòng (`9.47%`).
  - `last_online`: thiếu `7.156` dòng (`9.85%`).
  - `id`, `dateadded`, `url`, `url_status`, `threat`, `urlhaus_link`, `reporter`: `0` dòng thiếu.
- **Tập trung Host (`host_offline`):**
  - Tổng số host duy nhất: `18.340`.
  - Top-10 host chiếm **35.33%** toàn bộ `72.648` IOC, dẫn đầu là:
    1. `raw.githubusercontent.com`: `18.262` (`25.14%`)
    2. `github.com`: `2.581` (`3.55%`)
    3. `img1.wsimg.com`: `1.098` (`1.51%`)
    4. `5.182.210.174`: `853` (`1.17%`)
    5. `gitlab.com`: `662` (`0.91%`)
- **Provenance & Threat:**
  - `threat_clean`: 100% (`72.648`) là `malware_download` (phương sai = 0).
  - `reporter_clean`: `259` reporter duy nhất; Top-3 gồm `shmulc` (`15.166`, `20.88%`), `geenensp` (`9.278`, `12.77%`), `adliwahid` (`7.146`, `9.84%`).
  - Vì `reporter`, `urlhaus_link`, `threat` đều có mặt ở 100% dòng, `provenance_score` là **hằng số `1.0`** (`std = 0.0`).

## 4. Bất thường dữ liệu (`results/01_anomaly_cases.csv`)
Tổng cộng `959` dòng được ghi nhận cảnh báo:
- `last_online_after_snapshot`: `950` dòng (do độ trễ đồng bộ khi URLhaus xuất dump).
- `non_http_scheme`: `9` dòng (URL không bắt đầu bằng `http://` hoặc `https://`).

## 5. Biểu đồ EDA
Xem [fig1_eda_age_and_status.png](file:///D:/Mechamhoc/LAB_AT_BMHTTT/GK/DT132/final_research/figures/fig1_eda_age_and_status.png).
