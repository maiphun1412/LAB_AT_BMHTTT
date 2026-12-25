"""
DT132 - Mo hinh cai tien M1 (Entropy Weighting + TOPSIS) va M2 (M1 + Diversity-aware Reranking).

Nguyen tac khoa hoc:
- Chi su dung cac dac trung hop le tu feed (freshness, status, tags, metadata completeness, provenance).
- KHONG su dung nhan xac minh doc lap lam feature.
- Fit trong so Entropy tren tap development (dev_df) va co dinh khi danh gia de tranh leakage.
- Xu ly dung huong benefit/cost, zero variance, missing values, ties va loi so hoc.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd

# Dinh nghia dac trung va huong toi uu (benefit = cang lon cang tot, cost = cang nho cang tot)
M1_FEATURE_SPECS: dict[str, str] = {
    "freshness_score": "benefit",
    "status_score": "benefit",
    "tags_score": "benefit",
    "has_last_online": "benefit",
    "provenance_score": "benefit",
}


def extract_m1_features(scored_df: pd.DataFrame) -> pd.DataFrame:
    """
    Trich xuat cac dac trung hop le cho M1 tu DataFrame da qua compute_scores.
    Giu nguyen index cua scored_df.
    """
    feat = pd.DataFrame(index=scored_df.index)
    feat["freshness_score"] = pd.to_numeric(scored_df["freshness_score"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    feat["status_score"] = pd.to_numeric(scored_df["status_score"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    feat["tags_score"] = pd.to_numeric(scored_df["tags_score"], errors="coerce").fillna(0.0).clip(0.0, 1.0)

    if "last_online_raw_clean" in scored_df.columns:
        has_lo = scored_df["last_online_raw_clean"].astype(str).str.strip() != ""
    elif "last_online_utc" in scored_df.columns:
        has_lo = scored_df["last_online_utc"].astype(str).str.strip().replace({"NaT": "", "None": ""}) != ""
    else:
        has_lo = pd.Series(False, index=scored_df.index)
    feat["has_last_online"] = has_lo.astype(float)

    feat["provenance_score"] = pd.to_numeric(scored_df["provenance_score"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    return feat


def diagnose_features(feature_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Kiem tra missingness, phuong sai, dac trung gan nhu hang va tuong quan giua cac feature.
    """
    diag_rows = []
    for col in feature_df.columns:
        s = pd.to_numeric(feature_df[col], errors="coerce")
        std_val = float(s.std(ddof=0)) if len(s) > 0 else 0.0
        diag_rows.append({
            "feature": col,
            "count": int(len(s)),
            "missing_count": int(s.isna().sum()),
            "mean": round(float(s.mean()), 6) if len(s) else 0.0,
            "std": round(std_val, 6),
            "min": round(float(s.min()), 6) if len(s) else 0.0,
            "max": round(float(s.max()), 6) if len(s) else 0.0,
            "nunique": int(s.nunique(dropna=True)),
            "is_near_constant": bool(std_val < 1e-12),
        })
    diag_df = pd.DataFrame(diag_rows)
    corr_df = feature_df.corr(method="spearman").round(6).fillna(0.0)
    return diag_df, corr_df


def fit_entropy_weights(
    feature_df: pd.DataFrame,
    feature_specs: dict[str, str] | None = None,
) -> dict:
    """
    Tinh trong so Shannon Entropy tren tap du lieu huan luyen/development.
    Xu ly:
    - Dac trung hang so (max == min hoac sum == 0) -> e_j = 1.0, d_j = 0.0, w_j = 0.0.
    - p_ij = 0 -> 0 * ln(0) = 0.
    """
    specs = feature_specs or M1_FEATURE_SPECS
    cols = [c for c in specs.keys() if c in feature_df.columns]
    if not cols:
        raise ValueError("Khong co dac trung hop le nao de fit trong so Entropy.")

    n = len(feature_df)
    if n < 2:
        raise ValueError("Can it nhat 2 quan sat de tinh Shannon Entropy.")

    inv_ln_n = 1.0 / math.log(n)
    entropies: dict[str, float] = {}
    divergences: dict[str, float] = {}
    feature_diagnostics: list[dict] = []

    for col in cols:
        direction = specs[col]
        vals = pd.to_numeric(feature_df[col], errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
        vmin = float(np.min(vals))
        vmax = float(np.max(vals))
        span = vmax - vmin

        if span <= 1e-15:
            e_j = 1.0
            d_j = 0.0
            status = "zero_variance"
        else:
            if direction == "benefit":
                norm = (vals - vmin) / span
            elif direction == "cost":
                norm = (vmax - vals) / span
            else:
                raise ValueError(f"Huong dac trung khong hop le '{direction}' cho '{col}'")

            col_sum = float(np.sum(norm))
            if col_sum <= 1e-15:
                e_j = 1.0
                d_j = 0.0
                status = "zero_sum"
            else:
                p = norm / col_sum
                pos = p > 0.0
                e_j = float(-inv_ln_n * np.sum(p[pos] * np.log(p[pos])))
                e_j = max(0.0, min(1.0, e_j))
                d_j = max(0.0, 1.0 - e_j)
                status = "active"

        entropies[col] = e_j
        divergences[col] = d_j
        feature_diagnostics.append({
            "feature": col,
            "direction": direction,
            "min": round(vmin, 6),
            "max": round(vmax, 6),
            "entropy_e_j": round(e_j, 6),
            "divergence_d_j": round(d_j, 6),
            "status": status,
        })

    total_d = sum(divergences.values())
    if total_d <= 1e-15:
        # Fallback an toan neu moi dac trung deu hang so
        active_cols = [d["feature"] for d in feature_diagnostics if d["status"] == "active"]
        target_cols = active_cols if active_cols else cols
        w_val = 1.0 / len(target_cols)
        weights = {c: (w_val if c in target_cols else 0.0) for c in cols}
    else:
        weights = {c: divergences[c] / total_d for c in cols}

    for item in feature_diagnostics:
        item["weight_w_j"] = round(weights[item["feature"]], 6)

    return {
        "n_samples_fit": int(n),
        "weights": {c: round(weights[c], 8) for c in cols},
        "entropies": {c: round(entropies[c], 8) for c in cols},
        "divergences": {c: round(divergences[c], 8) for c in cols},
        "details": feature_diagnostics,
    }


def score_topsis(
    feature_df: pd.DataFrame,
    weights: dict[str, float],
    feature_specs: dict[str, str] | None = None,
) -> pd.Series:
    """
    Cham diem TOPSIS (Technique for Order of Preference by Similarity to Ideal Solution).
    Xu ly:
    - Chuan hoa vector L2 (neu norm == 0 -> cot chuan hoa = 0).
    - Nhan trong so da co dinh.
    - Xac dinh A+ (ideal best) va A- (ideal worst) dung huong benefit/cost.
    - Xu ly truong hop D+ + D- == 0 -> C_i = 0.0.
    """
    specs = feature_specs or M1_FEATURE_SPECS
    cols = [c for c in weights.keys() if c in feature_df.columns and float(weights[c]) > 0.0]
    if not cols:
        return pd.Series(0.0, index=feature_df.index, dtype=float)

    mat = feature_df[cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
    norms = np.sqrt(np.sum(mat ** 2, axis=0))

    z = np.zeros_like(mat, dtype=np.float64)
    nonzero_cols = norms > 1e-15
    z[:, nonzero_cols] = mat[:, nonzero_cols] / norms[nonzero_cols]

    w_vec = np.array([float(weights[c]) for c in cols], dtype=np.float64)
    w_sum = float(np.sum(w_vec))
    if w_sum > 0:
        w_vec = w_vec / w_sum

    v = z * w_vec

    ideal_best = np.zeros(len(cols), dtype=np.float64)
    ideal_worst = np.zeros(len(cols), dtype=np.float64)
    for j, col in enumerate(cols):
        direction = specs.get(col, "benefit")
        if direction == "benefit":
            ideal_best[j] = np.max(v[:, j])
            ideal_worst[j] = np.min(v[:, j])
        elif direction == "cost":
            ideal_best[j] = np.min(v[:, j])
            ideal_worst[j] = np.max(v[:, j])
        else:
            raise ValueError(f"Huong dac trung khong hop le '{direction}'")

    d_plus = np.sqrt(np.sum((v - ideal_best) ** 2, axis=1))
    d_minus = np.sqrt(np.sum((v - ideal_worst) ** 2, axis=1))
    denom = d_plus + d_minus

    closeness = np.zeros(len(feature_df), dtype=np.float64)
    valid = denom > 1e-15
    closeness[valid] = d_minus[valid] / denom[valid]

    return pd.Series(np.round(closeness, 6), index=feature_df.index, dtype=float)


def rank_m1(
    scored_df: pd.DataFrame,
    weights: dict[str, float],
    feature_specs: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Tinh diem M1 (TOPSIS) va xep hang xac dinh (co tie-breaking)."""
    df = scored_df.copy()
    feat_df = extract_m1_features(df)
    df["has_last_online"] = feat_df["has_last_online"]
    df["m1_score"] = score_topsis(feat_df, weights=weights, feature_specs=feature_specs)

    ranked = df.sort_values(
        by=["m1_score", "freshness_score", "dateadded_utc", "id"],
        ascending=[False, False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    ranked["rank"] = ranked.index + 1
    return ranked


def rerank_diversity(
    ranked_m1_df: pd.DataFrame,
    max_per_host: int = 2,
) -> pd.DataFrame:
    """
    M2: Diversity-aware Reranking dua tren thu tu M1.
    Quy tac minh bach va xac dinh truoc:
    - Duyet tuan tu theo thu tu M1 da xep hang.
    - Moi host_offline (neu rong thi coi la duy nhat theo id) chi duoc lay toi da `max_per_host` IOC
      vao nhom uu tien (`primary`); cac IOC vuot nguong duoc dua vao nhom cho (`overflow`)
      nhung van giu nguyen thu tu M1 tuong doi.
    - Ghep `primary + overflow` de tao thu tu xep hang M2 hoan chinh.
    """
    if max_per_host < 1:
        raise ValueError("max_per_host phai >= 1")

    host_counts: dict[str, int] = {}
    primary_indices: list[int] = []
    overflow_indices: list[int] = []
    within_host_ranks: list[int] = [0] * len(ranked_m1_df)
    tiers: list[str] = [""] * len(ranked_m1_df)

    hosts = ranked_m1_df["host_offline"].astype(str).tolist()
    ids = ranked_m1_df["id"].astype(str).tolist()

    for idx, (host_raw, ioc_id) in enumerate(zip(hosts, ids)):
        host_key = host_raw.strip().lower()
        if not host_key:
            host_key = f"__nohost_{ioc_id}"
        cnt = host_counts.get(host_key, 0) + 1
        host_counts[host_key] = cnt
        within_host_ranks[idx] = cnt
        if cnt <= max_per_host:
            primary_indices.append(idx)
            tiers[idx] = "primary"
        else:
            overflow_indices.append(idx)
            tiers[idx] = "overflow"

    out = ranked_m1_df.iloc[primary_indices + overflow_indices].copy().reset_index(drop=True)
    reordered_tiers = [tiers[i] for i in (primary_indices + overflow_indices)]
    reordered_host_ranks = [within_host_ranks[i] for i in (primary_indices + overflow_indices)]
    out["m2_tier"] = reordered_tiers
    out["host_rank_within_host"] = reordered_host_ranks
    out["rank_m1_before_rerank"] = out["rank"]
    out["rank"] = out.index + 1
    return out


def compute_rank_correlations(
    ranked_a: pd.DataFrame,
    ranked_b: pd.DataFrame,
) -> dict[str, float]:
    """Tinh Spearman rho va Kendall tau giua 2 bang xep hang theo id."""
    merged = ranked_a[["id", "rank"]].merge(ranked_b[["id", "rank"]], on="id", suffixes=("_a", "_b"))
    spearman = float(merged["rank_a"].corr(merged["rank_b"], method="spearman"))
    kendall = float(merged["rank_a"].corr(merged["rank_b"], method="kendall"))
    return {
        "spearman_rho": round(spearman, 6),
        "kendall_tau": round(kendall, 6),
    }


def evaluate_ranking_metrics(
    ranked_df: pd.DataFrame,
    model_name: str,
    baseline_ranked: pd.DataFrame | None = None,
    ks: Iterable[int] = (10, 50, 100),
    elapsed_sec: float = 0.0,
    peak_ram_mb: float = 0.0,
) -> dict:
    """Tinh day du cac chi so bat buoc tai K=10/50/100 cho mot mo hinh xep hang."""
    metrics: dict = {
        "mo_hinh": model_name,
        "so_dong": int(len(ranked_df)),
        "median_freshness_all": round(float(ranked_df["freshness_score"].median()), 6),
        "mean_freshness_all": round(float(ranked_df["freshness_score"].mean()), 6),
    }

    if baseline_ranked is None:
        metrics["spearman_rho_vs_s0"] = 1.0
        metrics["kendall_tau_vs_s0"] = 1.0
    else:
        corrs = compute_rank_correlations(ranked_df, baseline_ranked)
        metrics["spearman_rho_vs_s0"] = corrs["spearman_rho"]
        metrics["kendall_tau_vs_s0"] = corrs["kendall_tau"]

    for k in ks:
        sub = ranked_df.head(k)
        metrics[f"mean_freshness_top{k}"] = round(float(sub["freshness_score"].mean()), 6)
        metrics[f"median_freshness_top{k}"] = round(float(sub["freshness_score"].median()), 6)
        metrics[f"unique_host_top{k}"] = int(sub["host_offline"].nunique())
        metrics[f"unique_host_ratio_top{k}"] = round(float(sub["host_offline"].nunique() / max(1, len(sub))), 4)
        metrics[f"online_ratio_top{k}"] = round(float((sub["url_status_clean"] == "online").mean()), 4)
        metrics[f"tags_coverage_top{k}"] = round(float((sub["tag_count"].astype(int) > 0).mean()), 4)
        if "has_last_online" in sub.columns:
            metrics[f"last_online_cov_top{k}"] = round(float(sub["has_last_online"].astype(float).mean()), 4)
        else:
            cov = (sub["last_online_raw_clean"].astype(str).str.strip() != "").mean()
            metrics[f"last_online_cov_top{k}"] = round(float(cov), 4)

        if baseline_ranked is None:
            metrics[f"overlap_vs_s0_top{k}"] = int(min(k, len(sub)))
        else:
            ref_ids = set(baseline_ranked.head(k)["id"])
            metrics[f"overlap_vs_s0_top{k}"] = int(len(set(sub["id"]).intersection(ref_ids)))

    metrics["elapsed_sec"] = round(float(elapsed_sec), 4)
    metrics["peak_ram_mb"] = round(float(peak_ram_mb), 2)
    return metrics
