# DT132 — Công thức Toán học & Phương pháp Thực nghiệm

## 1. Baseline S0 — Freshness Exponential Decay
Với thời điểm tham chiếu cố định là `snapshot_utc` ($T_{\text{snap}}$) và thời điểm thêm IOC (`dateadded_utc`, $T_i$):
$$\text{age\_days}_i = \max\left(0,\ \frac{T_{\text{snap}} - T_i}{86400}\right), \qquad \text{freshness\_score}_i = 2^{-\text{age\_days}_i / h}$$
trong đó $h \in \{3, 7, 14\}$ ngày (mặc định $h = 7.0$ ngày).

## 2. Baseline S1–S3 — Weighted Scoring
$$\text{priority\_score}_i = w_f \cdot \text{freshness}_i + w_s \cdot \text{status}_i + w_t \cdot \text{tags}_i + w_p \cdot \text{provenance}_i$$
- **S1 (Balanced):** $(0.50, 0.30, 0.10, 0.10)$
- **S2 (FreshnessHeavy):** $(0.70, 0.15, 0.10, 0.05)$
- **S3 (MetadataHeavy):** $(0.30, 0.40, 0.20, 0.10)$

## 3. Mô hình M1 — Shannon Entropy Weighting + TOPSIS
### 3.1. Fit trọng số Entropy (chỉ trên `dev_split` 50%, `seed=42`)
Với ma trận đặc trưng $X = [x_{ij}]_{n \times m}$:
1. Chuẩn hóa min-max theo hướng `benefit` hoặc `cost`:
   $$r_{ij} = \frac{x_{ij} - \min_i x_{ij}}{\max_i x_{ij} - \min_i x_{ij}} \quad (\text{benefit}), \qquad r_{ij} = 0 \text{ nếu } \max_i x_{ij} = \min_i x_{ij}.$$
2. Tỷ trọng: $p_{ij} = \frac{r_{ij}}{\sum_{i=1}^n r_{ij}}$.
3. Entropy & Độ phân tán:
   $$e_j = -\frac{1}{\ln n} \sum_{i:\ p_{ij}>0} p_{ij} \ln(p_{ij}), \qquad d_j = 1 - e_j, \qquad w_j = \frac{d_j}{\sum_{k=1}^m d_k}.$$
   Nếu cột $j$ có phương sai bằng 0 (ví dụ `provenance_score = 1.0` ở 100% dòng), $e_j = 1 \Rightarrow d_j = 0 \Rightarrow w_j = 0$.

### 3.2. Chấm điểm TOPSIS (trọng số $w_j$ đã khóa)
1. Chuẩn hóa vector L2: $z_{ij} = \frac{x_{ij}}{\sqrt{\sum_{i=1}^n x_{ij}^2}}$ ($z_{ij}=0$ nếu norm $=0$).
2. Ma trận có trọng số: $v_{ij} = w_j \cdot z_{ij}$.
3. Phương án lý tưởng tốt/xấu: $A_j^+ = \max_i v_{ij}$, $A_j^- = \min_i v_{ij}$ (với tiêu chí `benefit`; đảo ngược cho `cost`).
4. Khoảng cách Euclidean & Closeness Coefficient:
   $$D_i^+ = \sqrt{\sum_{j=1}^m (v_{ij} - A_j^+)^2}, \qquad D_i^- = \sqrt{\sum_{j=1}^m (v_{ij} - A_j^-)^2}, \qquad C_i = \frac{D_i^-}{D_i^+ + D_i^-}$$
   ($C_i = 0$ nếu $D_i^+ + D_i^- = 0$). Tie-breaking theo `m1_score` giảm dần, `freshness_score` giảm dần, `dateadded_utc` giảm dần, `id` tăng dần.

## 4. Mô hình M2 — Diversity-aware Reranking
Duyệt tuần tự danh sách đã xếp hạng theo **M1** với ngưỡng cố định trước `max_per_host = 2`:
- Nếu số IOC đã chọn của `host_offline` nhỏ hơn `max_per_host`: đưa vào nhóm `primary`.
- Ngược lại: đưa vào nhóm `overflow` (giữ nguyên thứ tự tương đối của M1).
- Ghép `primary + overflow` thành thứ hạng **M2** hoàn chỉnh.
