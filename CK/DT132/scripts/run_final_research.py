"""
DT132 - Lenh CLI duy nhat chay toan bo thuc nghiem cuoi ky hoan toan offline.

Tai su dung pipeline giua ky (ingest_clean, score_rank, run_experiments) ma KHONG sua du lieu goc.
Trien khai:
- EDA & Data Manifest
- Feature diagnostics & Entropy Weighting (fit tren dev split, co dinh khi eval de tranh leakage)
- Benchmark S0, S1, S2, S3, M1 (Entropy+TOPSIS), M2 (M1+Diversity Reranking)
- 3 phep thu lay mau co kiem soat (seed 42, 102, 202) + Paired Bootstrap 95% CI tren 30 khoi phan tang
- Ablation study (M1) & Sensitivity analysis (half-life 3/7/14 ngay & max_per_host 1/2/3/5)
- Phan tich loi/trade-off & Bang audit phan tang Actionability (defanged, khong gia mao ground truth)
- Bieu do PNG & benchmark_summary.xlsx trong final_research/

Chay:
    python scripts/run_final_research.py
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Dam bao import duoc cac module cung thu muc scripts/
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audit_sample_100 import defang_url
from m1_m2_models import (
    M1_FEATURE_SPECS,
    diagnose_features,
    evaluate_ranking_metrics,
    extract_m1_features,
    fit_entropy_weights,
    rank_m1,
    rerank_diversity,
)
from run_experiments import SCENARIOS, build_controlled_snapshot_samples, rank_dataframe
from score_rank import _save_dataframes_as_xlsx, compute_scores, load_scoring_config


def compute_eda_summary(clean_df: pd.DataFrame, scored_s0: pd.DataFrame, anomalies_df: pd.DataFrame) -> dict:
    """Tinh toan cac thong ke EDA tu du lieu sach thuc te."""
    age = scored_s0["age_days"].astype(float)
    host_counts = clean_df["host_offline"].value_counts()
    total = len(clean_df)

    # Top tags (tach theo dau phay)
    tag_series = clean_df["tags_clean"].astype(str)
    all_tags: dict[str, int] = {}
    for row_tags in tag_series:
        if not row_tags.strip():
            continue
        for t in row_tags.split(","):
            t_clean = t.strip()
            if t_clean:
                all_tags[t_clean] = all_tags.get(t_clean, 0) + 1
    top_tags = sorted(all_tags.items(), key=lambda x: x[1], reverse=True)[:15]

    eda = {
        "total_clean_rows": int(total),
        "age_days_stats": {
            "min": round(float(age.min()), 4),
            "p10": round(float(age.quantile(0.10)), 4),
            "p25": round(float(age.quantile(0.25)), 4),
            "median": round(float(age.median()), 4),
            "mean": round(float(age.mean()), 4),
            "p75": round(float(age.quantile(0.75)), 4),
            "p90": round(float(age.quantile(0.90)), 4),
            "max": round(float(age.max()), 4),
        },
        "status_counts": {str(k): int(v) for k, v in clean_df["url_status_clean"].value_counts().items()},
        "tags_missing_count": int((tag_series.str.strip() == "").sum()),
        "tags_missing_pct": round(float((tag_series.str.strip() == "").mean() * 100.0), 2),
        "last_online_missing_count": int((clean_df["last_online_raw_clean"].astype(str).str.strip() == "").sum()),
        "last_online_missing_pct": round(
            float((clean_df["last_online_raw_clean"].astype(str).str.strip() == "").mean() * 100.0), 2
        ),
        "unique_hosts": int(clean_df["host_offline"].nunique()),
        "top_10_hosts": [
            {"host": str(h), "count": int(c), "pct": round(c * 100.0 / total, 2)}
            for h, c in host_counts.head(10).items()
        ],
        "top_10_hosts_share_pct": round(float(host_counts.head(10).sum() * 100.0 / total), 2),
        "top_15_tags": [{"tag": k, "count": v} for k, v in top_tags],
        "unique_reporters": int(clean_df["reporter_clean"].nunique()),
        "top_5_reporters": [
            {"reporter": str(r), "count": int(c), "pct": round(c * 100.0 / total, 2)}
            for r, c in clean_df["reporter_clean"].value_counts().head(5).items()
        ],
        "threat_distribution": {str(k): int(v) for k, v in clean_df["threat_clean"].value_counts().items()},
        "anomaly_summary": {
            "total_anomaly_rows": int(len(anomalies_df)),
            "reasons": {str(k): int(v) for k, v in anomalies_df["anomaly_reason"].value_counts().items()},
        },
    }
    return eda


def run_single_model_timed(
    df_in: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    model_name: str,
    weights_override: dict[str, float] | None = None,
    m1_weights: dict[str, float] | None = None,
    max_per_host: int = 2,
    baseline_ranked: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Chay 1 mo hinh (S0..S3, M1, M2) va do thoi gian + peak RAM."""
    tracemalloc.start()
    t0 = time.perf_counter()

    if model_name in SCENARIOS:
        w = weights_override or SCENARIOS[model_name]
        cfg = {**base_cfg, "weights": w}
        scored = compute_scores(df_in, snapshot_iso, cfg)
        score_col = "freshness_score" if model_name == "S0_Baseline" else "priority_score"
        ranked = rank_dataframe(scored, score_col=score_col, rank_col="rank")
    elif model_name == "M1_Entropy_TOPSIS":
        assert m1_weights is not None
        scored = compute_scores(df_in, snapshot_iso, base_cfg)
        ranked = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
    elif model_name.startswith("M2_"):
        assert m1_weights is not None
        scored = compute_scores(df_in, snapshot_iso, base_cfg)
        m1_ranked = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
        ranked = rerank_diversity(m1_ranked, max_per_host=max_per_host)
    else:
        tracemalloc.stop()
        raise ValueError(f"Khong ho tro mo hinh: {model_name}")

    elapsed_sec = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    metrics = evaluate_ranking_metrics(
        ranked,
        model_name=model_name,
        baseline_ranked=baseline_ranked,
        ks=(10, 50, 100, 500),
        elapsed_sec=elapsed_sec,
        peak_ram_mb=peak_bytes / (1024 * 1024),
    )
    return ranked, metrics


def full_top100_bootstrap_ci(
    ranked_map: dict[str, pd.DataFrame],
    k: int = 100,
    n_boot: int = 1000,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Two-sample Bootstrap 95% CI tren chinh tap Top-K cua Full Dataset (N=72,648)
    cho cac chi so cap phan tu (freshness_score, tag_count).
    Khong dung cho Unique Host@K vi Unique Host la thong ke cap danh sach (exact census).
    """
    rng = np.random.default_rng(seed)
    m2_key = next(name for name in ranked_map if name.startswith("M2_"))
    pairs = [
        ("M1_Entropy_TOPSIS", "S0_Baseline"),
        ("M1_Entropy_TOPSIS", "S1_Balanced"),
        (m2_key, "S0_Baseline"),
        (m2_key, "S1_Balanced"),
        (m2_key, "M1_Entropy_TOPSIS"),
    ]
    rows: list[dict] = []
    for mod_a, mod_b in pairs:
        da = ranked_map[mod_a].head(k)
        db = ranked_map[mod_b].head(k)
        for col, label in [("freshness_score", f"mean_freshness_top{k}"), ("tag_count", f"mean_tag_count_top{k}")]:
            va = da[col].astype(float).to_numpy()
            vb = db[col].astype(float).to_numpy()
            obs = float(va.mean() - vb.mean())
            boots = np.empty(n_boot, dtype=np.float64)
            for i in range(n_boot):
                ia = rng.integers(0, len(va), size=len(va))
                ib = rng.integers(0, len(vb), size=len(vb))
                boots[i] = va[ia].mean() - vb[ib].mean()
            ci_low = float(np.percentile(boots, 2.5))
            ci_high = float(np.percentile(boots, 97.5))
            rows.append({
                "comparison": f"{mod_a} - {mod_b}",
                "metric": label,
                "sampling_unit": f"top{k}_iocs_full_dataset",
                "n_items": int(k),
                "n_boot": int(n_boot),
                "obs_diff": round(obs, 6),
                "ci_95_low": round(ci_low, 6),
                "ci_95_high": round(ci_high, 6),
                "excludes_zero": bool((ci_low > 0 and ci_high > 0) or (ci_low < 0 and ci_high < 0)),
                "note": "Bootstrap tren phan bo Top-K cua Full Dataset; co phu thuoc host trong Top-K.",
            })
    return pd.DataFrame(rows)


def host_clustered_bootstrap_blocks(
    clean_df: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    m1_weights: dict[str, float],
    max_per_host: int = 2,
    n_blocks: int = 30,
    n_boot: int = 1000,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Phan chia theo cum host (khong chong cheo host giua cac khoi) bang greedy balanced assignment
    sau khi xao tron danh sach host (co dinh seed), nham kiem chung anh huong phu thuoc cum host
    len Paired Bootstrap 95% CI.
    """
    rng = np.random.default_rng(seed)
    host_groups = list(clean_df.groupby("host_offline", sort=True).indices.items())
    # Xao tron thu tu host (chi giu tinh xac dinh theo seed) roi gan vao khoi co it IOC nhat
    order = rng.permutation(len(host_groups))
    block_indices: list[list[int]] = [[] for _ in range(n_blocks)]
    block_sizes = [0] * n_blocks
    for idx_pos in order:
        _, row_idxs = host_groups[idx_pos]
        target_b = int(np.argmin(block_sizes))
        block_indices[target_b].extend(row_idxs.tolist())
        block_sizes[target_b] += len(row_idxs)

    block_records: list[dict] = []
    for b in range(n_blocks):
        sub_df = clean_df.iloc[block_indices[b]].copy()
        scored = compute_scores(sub_df, snapshot_iso, base_cfg)
        s0_r = rank_dataframe(scored, "freshness_score", "rank")
        s1_r = rank_dataframe(scored, "priority_score", "rank")
        m1_r = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
        m2_r = rerank_diversity(m1_r, max_per_host=max_per_host)
        for name, rdf in [("S0", s0_r), ("S1", s1_r), ("M1", m1_r), ("M2", m2_r)]:
            top100 = rdf.head(100)
            block_records.append({
                "block": b,
                "model": name,
                "block_ioc_count": int(len(sub_df)),
                "mean_freshness_top100": float(top100["freshness_score"].mean()),
                "unique_host_top100": int(top100["host_offline"].nunique()),
                "online_ratio_top100": float((top100["url_status_clean"] == "online").mean()),
                "tags_cov_top100": float((top100["tag_count"].astype(int) > 0).mean()),
            })

    bdf = pd.DataFrame(block_records)
    pairs = [("M1", "S0"), ("M1", "S1"), ("M2", "S0"), ("M2", "S1"), ("M2", "M1")]
    metrics_cols = ["mean_freshness_top100", "unique_host_top100", "online_ratio_top100", "tags_cov_top100"]
    ci_rows = []
    for mod_a, mod_b in pairs:
        da = bdf[bdf["model"] == mod_a].sort_values("block").reset_index(drop=True)
        db = bdf[bdf["model"] == mod_b].sort_values("block").reset_index(drop=True)
        for col in metrics_cols:
            diff = da[col].to_numpy() - db[col].to_numpy()
            obs_mean = float(np.mean(diff))
            boot_means = np.empty(n_boot, dtype=np.float64)
            for i in range(n_boot):
                idx = rng.integers(0, n_blocks, size=n_blocks)
                boot_means[i] = np.mean(diff[idx])
            ci_low = float(np.percentile(boot_means, 2.5))
            ci_high = float(np.percentile(boot_means, 97.5))
            ci_rows.append({
                "comparison": f"{mod_a} - {mod_b}",
                "metric": col,
                "sampling_unit": "host_disjoint_block",
                "n_blocks": n_blocks,
                "n_boot": n_boot,
                "mean_diff": round(obs_mean, 6),
                "ci_95_low": round(ci_low, 6),
                "ci_95_high": round(ci_high, 6),
                "excludes_zero": bool((ci_low > 0 and ci_high > 0) or (ci_low < 0 and ci_high < 0)),
                "diagnostic_status": "DIAGNOSTIC_ONLY_NOT_FOR_FULL_DATASET_INFERENCE (K/N scale mismatch & host-size skew)",
            })
    return pd.DataFrame(ci_rows)


def run_ablation_m1(
    clean_df: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    dev_scored: pd.DataFrame,
    s0_ranked: pd.DataFrame,
) -> pd.DataFrame:
    """Ablation study: bo tung dac trung khoi M1 (fit lai Entropy tren dev set de cong bang)."""
    all_feats = list(M1_FEATURE_SPECS.keys())
    variants = [("M1_Full", all_feats)] + [
        (f"M1_No_{f}", [c for c in all_feats if c != f]) for f in all_feats
    ]

    dev_feat_full = extract_m1_features(dev_scored)
    full_scored = compute_scores(clean_df, snapshot_iso, base_cfg)

    rows = []
    for v_name, cols in variants:
        specs_sub = {c: M1_FEATURE_SPECS[c] for c in cols}
        fit_res = fit_entropy_weights(dev_feat_full[cols], feature_specs=specs_sub)
        ranked = rank_m1(full_scored, weights=fit_res["weights"], feature_specs=specs_sub)
        m = evaluate_ranking_metrics(ranked, model_name=v_name, baseline_ranked=s0_ranked, ks=(10, 50, 100, 500))
        m["weights_json"] = json.dumps(fit_res["weights"])
        rows.append(m)
    return pd.DataFrame(rows)


def run_sensitivity_suite(
    clean_df: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    m1_weights: dict[str, float],
    dev_indices: pd.Index,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    1. Sensitivity theo half-life = 3.0, 7.0, 14.0 ngay (S0, S1, M1, M2).
    2. Sensitivity theo max_per_host = 1, 2, 3, 5 cho M2.
    """
    hl_rows = []
    for hl in (3.0, 7.0, 14.0):
        cfg_hl = {**base_cfg, "freshness_half_life_days": hl}
        scored_hl = compute_scores(clean_df, snapshot_iso, cfg_hl)
        # Fit lai M1 weights tren dev split tuong ung voi half-life moi
        dev_feat_hl = extract_m1_features(scored_hl.loc[dev_indices])
        w_hl = fit_entropy_weights(dev_feat_hl, M1_FEATURE_SPECS)["weights"]

        s0_r = rank_dataframe(scored_hl, "freshness_score", "rank")
        s1_r = rank_dataframe(scored_hl, "priority_score", "rank")
        m1_r = rank_m1(scored_hl, weights=w_hl, feature_specs=M1_FEATURE_SPECS)
        m2_r = rerank_diversity(m1_r, max_per_host=2)

        for name, rdf in [("S0_Baseline", s0_r), ("S1_Balanced", s1_r), ("M1_Entropy_TOPSIS", m1_r), ("M2_Diversity_Cap2", m2_r)]:
            m = evaluate_ranking_metrics(rdf, model_name=name, baseline_ranked=s0_r, ks=(10, 50, 100, 500))
            m["half_life_days"] = hl
            hl_rows.append(m)

    # Sensitivity theo max_per_host (tai half_life = 7.0)
    scored_base = compute_scores(clean_df, snapshot_iso, base_cfg)
    s0_base = rank_dataframe(scored_base, "freshness_score", "rank")
    m1_base = rank_m1(scored_base, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)

    cap_rows = []
    m1_m = evaluate_ranking_metrics(m1_base, model_name="M1_NoCap", baseline_ranked=s0_base, ks=(10, 50, 100, 500))
    m1_m["max_per_host"] = "unlimited"
    cap_rows.append(m1_m)

    for cap in (1, 2, 3, 5):
        m2_r = rerank_diversity(m1_base, max_per_host=cap)
        m2_m = evaluate_ranking_metrics(m2_r, model_name=f"M2_Cap{cap}", baseline_ranked=s0_base, ks=(10, 50, 100, 500))
        m2_m["max_per_host"] = cap
        cap_rows.append(m2_m)

    return pd.DataFrame(hl_rows), pd.DataFrame(cap_rows)


def build_stratified_audit_sample(
    ranked_map: dict[str, pd.DataFrame],
    seed: int = 42,
) -> pd.DataFrame:
    """
    Tao mau 100 IOC phan tang tu S0, S1, M1, M2 de phuc vu kiem chung thu dong Actionability.
    Tuyet doi defang URL, KHONG tu gan nhan ground truth.
    """
    selected: dict[str, dict] = {}

    def _add(df_src: pd.DataFrame, group_name: str, limit: int) -> None:
        added = 0
        for _, row in df_src.iterrows():
            ioc_id = str(row["id"])
            if ioc_id in selected:
                continue
            selected[ioc_id] = {
                "id": ioc_id,
                "stratum_source": group_name,
                "url_defanged": defang_url(str(row["url"])),
                "host_offline": str(row["host_offline"]),
                "dateadded_utc": str(row["dateadded_utc"]),
                "status_snapshot": str(row["url_status_clean"]),
                "tags_snapshot": str(row["tags_clean"]),
                "reporter_snapshot": str(row["reporter_clean"]),
                "has_last_online": int(float(row.get("has_last_online", 1 if str(row.get("last_online_raw_clean", "")).strip() else 0))),
            }
            added += 1
            if added >= limit:
                break

    m2_key = [k for k in ranked_map if k.startswith("M2_")][0]
    _add(ranked_map["S0_Baseline"].head(40), "Top_S0", 20)
    _add(ranked_map["S1_Balanced"].head(60), "Top_S1", 20)
    _add(ranked_map["M1_Entropy_TOPSIS"].head(60), "Top_M1", 20)
    _add(ranked_map[m2_key].head(60), "Top_M2", 20)

    # 20 IOC ngau nhien phan bo ngoai Top de giam thien lech chon mau
    rem_pool = ranked_map["S0_Baseline"].iloc[100:].sample(frac=1.0, random_state=seed)
    _add(rem_pool, "Random_Tail_Seed42", 20)

    audit_df = pd.DataFrame(list(selected.values()))

    # Bo sung hang cua tung mo hinh
    for col_tag, model_key in [
        ("rank_S0", "S0_Baseline"),
        ("rank_S1", "S1_Balanced"),
        ("rank_M1", "M1_Entropy_TOPSIS"),
        ("rank_M2", m2_key),
    ]:
        rmap = dict(zip(ranked_map[model_key]["id"].astype(str), ranked_map[model_key]["rank"].astype(int)))
        audit_df[col_tag] = audit_df["id"].map(rmap)

    audit_df["verification_source"] = "PENDING (VirusTotal / ThreatFox passive lookup)"
    audit_df["verification_date_utc"] = ""
    audit_df["verdict"] = "inconclusive"
    audit_df["evidence_reason"] = "Offline run only; no external API lookup executed."
    return audit_df


def generate_figures(
    scored_s0: pd.DataFrame,
    entropy_fit: dict,
    benchmark_df: pd.DataFrame,
    ablation_df: pd.DataFrame,
    hl_df: pd.DataFrame,
    cap_df: pd.DataFrame,
    stability_df: pd.DataFrame,
    fig_dir: Path,
) -> list[str]:
    """Ve 4 bieu do khoa hoc ro rang (co don vi, nhan truc, legend)."""
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    # Fig 1: EDA Age distribution & Status/Metadata completeness
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    ages = scored_s0["age_days"].astype(float).clip(lower=1e-3)
    axes[0].hist(np.log10(ages), bins=40, color="#2b6cb0", edgecolor="white", alpha=0.85)
    axes[0].set_title("Phan bo tuoi IOC (log10 ngay) tai snapshot 2026-10-09")
    axes[0].set_xlabel("log10(age_days)  [0 = 1 ngay, 1 = 10 ngay, 2 = 100 ngay]")
    axes[0].set_ylabel("So luong IOC")
    axes[0].grid(axis="y", alpha=0.3)

    status_counts = scored_s0["url_status_clean"].value_counts()
    missing_counts = {
        "online": int(status_counts.get("online", 0)),
        "offline": int(status_counts.get("offline", 0)),
        "thieu_tags": int((scored_s0["tags_clean"].astype(str).str.strip() == "").sum()),
        "thieu_last_online": int((scored_s0["last_online_raw_clean"].astype(str).str.strip() == "").sum()),
    }
    axes[1].bar(list(missing_counts.keys()), list(missing_counts.values()), color=["#2f855a", "#718096", "#dd6b20", "#c53030"])
    axes[1].set_title("Trang thai & Thieu hut Metadata (N = 72,648)")
    axes[1].set_ylabel("So luong IOC")
    axes[1].tick_params(axis="x", rotation=15)
    axes[1].grid(axis="y", alpha=0.3)
    plt.tight_layout()
    p1 = fig_dir / "fig1_eda_age_and_status.png"
    fig.savefig(p1, dpi=160)
    plt.close(fig)
    saved.append(str(p1))

    # Fig 2: Entropy Weights vs S1 Manual Weights & M1 Ablation
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    feats = ["freshness_score", "status_score", "tags_score", "has_last_online", "provenance_score"]
    ent_w = [entropy_fit["weights"].get(f, 0.0) for f in feats]
    s1_w = [0.50, 0.30, 0.10, 0.00, 0.10]
    x = np.arange(len(feats))
    width = 0.36
    axes[0].bar(x - width / 2, s1_w, width, label="S1 Thu cong", color="#718096")
    axes[0].bar(x + width / 2, ent_w, width, label="M1 Entropy (Dev fit)", color="#2b6cb0")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(["Freshness", "Status", "Tags", "LastOnline", "Provenance"], rotation=15)
    axes[0].set_ylabel("Trong so (tong = 1.0)")
    axes[0].set_title("So sanh trong so thu cong S1 vs Entropy M1")
    axes[0].legend()
    axes[0].grid(axis="y", alpha=0.3)

    axes[1].barh(ablation_df["mo_hinh"], ablation_df["unique_host_top100"], color="#319795", alpha=0.85)
    axes[1].set_xlabel("Unique Host Coverage @ 100 (so host duy nhat)")
    axes[1].set_title("Ablation M1: Anh huong den Unique Host @ 100")
    axes[1].grid(axis="x", alpha=0.3)
    plt.tight_layout()
    p2 = fig_dir / "fig2_entropy_weights_and_ablation.png"
    fig.savefig(p2, dpi=160)
    plt.close(fig)
    saved.append(str(p2))

    # Fig 3: Trade-off Unique Host@100 vs Mean Freshness@100
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for _, r in benchmark_df.iterrows():
        axes[0].scatter(r["unique_host_top100"], r["mean_freshness_top100"], s=90)
        axes[0].annotate(r["mo_hinh"], (r["unique_host_top100"], r["mean_freshness_top100"]), xytext=(4, 4), textcoords="offset points", fontsize=8)
    axes[0].set_xlabel("Unique Host Coverage @ 100 (so host)")
    axes[0].set_ylabel("Mean Freshness @ 100")
    axes[0].set_title("Danh doi Freshness vs Da dang Host (Top-100)")
    axes[0].grid(True, alpha=0.3)

    cap_labels = [str(c) for c in cap_df["max_per_host"]]
    axes[1].plot(cap_labels, cap_df["unique_host_top100"], marker="o", label="Unique Host @ 100", color="#2b6cb0")
    ax2 = axes[1].twinx()
    ax2.plot(cap_labels, cap_df["mean_freshness_top100"], marker="s", linestyle="--", label="Mean Freshness @ 100", color="#c53030")
    axes[1].set_xlabel("Gioi han IOC/host trong M2 (max_per_host)")
    axes[1].set_ylabel("Unique Host @ 100", color="#2b6cb0")
    ax2.set_ylabel("Mean Freshness @ 100", color="#c53030")
    axes[1].set_title("Do nhay nguong Diversity Reranking (M2)")
    axes[1].grid(True, alpha=0.3)
    plt.tight_layout()
    p3 = fig_dir / "fig3_tradeoff_host_vs_freshness.png"
    fig.savefig(p3, dpi=160)
    plt.close(fig)
    saved.append(str(p3))

    # Fig 4: Half-life sensitivity & Stability across 3 seeds
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for m_name in ["S0_Baseline", "S1_Balanced", "M1_Entropy_TOPSIS", "M2_Diversity_Cap2"]:
        sub = hl_df[hl_df["mo_hinh"] == m_name].sort_values("half_life_days")
        axes[0].plot(sub["half_life_days"], sub["mean_freshness_top100"], marker="o", label=m_name)
    axes[0].set_xlabel("Half-life (ngay)")
    axes[0].set_ylabel("Mean Freshness @ 100")
    axes[0].set_title("Do nhay Half-life (3 / 7 / 14 ngay)")
    axes[0].legend(fontsize=8)
    axes[0].grid(True, alpha=0.3)

    stab_summary = stability_df.groupby("mo_hinh")["unique_host_top100"].agg(["mean", "std"]).reset_index()
    axes[1].bar(stab_summary["mo_hinh"], stab_summary["mean"], yerr=stab_summary["std"].fillna(0.0), capsize=4, color="#4c51bf", alpha=0.85)
    axes[1].set_ylabel("Unique Host @ 100 (Mean ± SD qua 3 seed)")
    axes[1].set_title("Do on dinh qua 3 mau kiem soat (seed 42, 102, 202)")
    axes[1].tick_params(axis="x", rotation=20)
    axes[1].grid(axis="y", alpha=0.3)
    plt.tight_layout()
    p4 = fig_dir / "fig4_sensitivity_halflife_and_stability.png"
    fig.savefig(p4, dpi=160)
    plt.close(fig)
    saved.append(str(p4))

    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 - Chay toan bo thuc nghiem cuoi ky offline")
    parser.add_argument("--base-dir", default=str(SCRIPTS_DIR.parent), help="Thu muc goc DT132")
    parser.add_argument("--max-per-host", type=int, default=2, help="Nguong toi da IOC cung host cho M2")
    args = parser.parse_args()

    base_dir = Path(args.base_dir).resolve()
    clean_csv = base_dir / "data" / "urlhaus_clean.csv"
    anomalies_csv = base_dir / "results" / "01_anomaly_cases.csv"
    manifest_path = base_dir / "results" / "manifest.json"
    config_path = base_dir / "config" / "scoring_config.json"

    out_dir = base_dir / "final_research"
    docs_dir = out_dir / "docs"
    data_out_dir = out_dir / "data"
    models_dir = out_dir / "models"
    tables_dir = out_dir / "tables"
    figures_dir = out_dir / "figures"
    audit_dir = out_dir / "audit"
    demo_dir = out_dir / "demo"
    for d in (out_dir, docs_dir, data_out_dir, models_dir, tables_dir, figures_dir, audit_dir, demo_dir):
        d.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_cfg = load_scoring_config(config_path)
    clean_df = pd.read_csv(clean_csv, dtype=str, keep_default_na=False)
    anomalies_df = pd.read_csv(anomalies_csv, dtype=str, keep_default_na=False)
    snapshot_iso = manifest["snapshot_utc"]

    # 1. Dev/Eval split co dinh seed=42 de fit Entropy weights (tranh leakage)
    dev_df = clean_df.sample(frac=0.5, random_state=42)
    eval_df = clean_df.drop(dev_df.index)

    dev_scored = compute_scores(dev_df, snapshot_iso, base_cfg)
    eval_scored = compute_scores(eval_df, snapshot_iso, base_cfg)

    dev_feat = extract_m1_features(dev_scored)
    eval_feat = extract_m1_features(eval_scored)

    entropy_dev = fit_entropy_weights(dev_feat, M1_FEATURE_SPECS)
    entropy_eval_check = fit_entropy_weights(eval_feat, M1_FEATURE_SPECS)
    m1_weights = entropy_dev["weights"]

    full_scored = compute_scores(clean_df, snapshot_iso, base_cfg)
    full_feat = extract_m1_features(full_scored)
    diag_df, corr_df = diagnose_features(full_feat)
    diag_df.to_csv(tables_dir / "01_feature_diagnostics.csv", index=False, encoding="utf-8-sig")
    corr_df.to_csv(tables_dir / "02_feature_spearman_corr.csv", encoding="utf-8-sig")

    # 2. EDA summary
    eda_summary = compute_eda_summary(clean_df, full_scored, anomalies_df)
    (data_out_dir / "data_manifest.json").write_text(
        json.dumps(
            {
                "snapshot_manifest": manifest,
                "eda_summary": eda_summary,
                "environment": {
                    "python_version": sys.version.split()[0],
                    "platform": platform.platform(),
                    "pandas": pd.__version__,
                    "numpy": np.__version__,
                },
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 3. Luu cau hinh mo hinh & trong so Entropy thuc te
    model_cfg = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_utc": snapshot_iso,
        "split_strategy": "50/50 random split (seed=42); Entropy weights fitted ONLY on dev_split and frozen for evaluation",
        "m1_feature_specs": M1_FEATURE_SPECS,
        "m1_entropy_fit_dev": entropy_dev,
        "m1_entropy_fit_eval_check": entropy_eval_check,
        "m2_reranking": {
            "rule": "Deterministic greedy capped reranking on M1 order",
            "max_per_host": args.max_per_host,
        },
        "baseline_scenarios": SCENARIOS,
        "freshness_half_life_days": base_cfg["freshness_half_life_days"],
    }
    (models_dir / "model_config.json").write_text(json.dumps(model_cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    # 4. Benchmark 6 mo hinh tren toan bo 72,648 IOC
    ranked_map: dict[str, pd.DataFrame] = {}
    bench_rows: list[dict] = []

    s0_r, s0_m = run_single_model_timed(clean_df, snapshot_iso, base_cfg, "S0_Baseline", baseline_ranked=None)
    ranked_map["S0_Baseline"] = s0_r
    bench_rows.append(s0_m)

    for sc in ["S1_Balanced", "S2_FreshnessHeavy", "S3_MetadataHeavy"]:
        r_df, m = run_single_model_timed(clean_df, snapshot_iso, base_cfg, sc, baseline_ranked=s0_r)
        ranked_map[sc] = r_df
        bench_rows.append(m)

    m1_r, m1_m = run_single_model_timed(
        clean_df, snapshot_iso, base_cfg, "M1_Entropy_TOPSIS", m1_weights=m1_weights, baseline_ranked=s0_r
    )
    ranked_map["M1_Entropy_TOPSIS"] = m1_r
    bench_rows.append(m1_m)

    m2_name = f"M2_Diversity_Cap{args.max_per_host}"
    m2_r, m2_m = run_single_model_timed(
        clean_df, snapshot_iso, base_cfg, m2_name, m1_weights=m1_weights, max_per_host=args.max_per_host, baseline_ranked=s0_r
    )
    ranked_map[m2_name] = m2_r
    bench_rows.append(m2_m)

    benchmark_df = pd.DataFrame(bench_rows)
    benchmark_df.to_csv(tables_dir / "03_benchmark_s0_to_m2.csv", index=False, encoding="utf-8-sig")

    # 5. 3 phep thu lay mau co kiem soat (seed 42, 102, 202)
    samples = build_controlled_snapshot_samples(clean_df, snapshot_iso, seeds=(42, 102, 202), sample_fraction=1 / 3)
    stab_rows: list[dict] = []
    for s_info in samples:
        s_df = s_info["df"]
        s_s0, s_s0_m = run_single_model_timed(s_df, snapshot_iso, base_cfg, "S0_Baseline", baseline_ranked=None)
        stab_rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **s_s0_m})
        for sc in ["S1_Balanced", "S2_FreshnessHeavy", "S3_MetadataHeavy"]:
            _, sm = run_single_model_timed(s_df, snapshot_iso, base_cfg, sc, baseline_ranked=s_s0)
            stab_rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **sm})
        _, m1_sm = run_single_model_timed(s_df, snapshot_iso, base_cfg, "M1_Entropy_TOPSIS", m1_weights=m1_weights, baseline_ranked=s_s0)
        stab_rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **m1_sm})
        _, m2_sm = run_single_model_timed(
            s_df, snapshot_iso, base_cfg, m2_name, m1_weights=m1_weights, max_per_host=args.max_per_host, baseline_ranked=s_s0
        )
        stab_rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **m2_sm})

    stability_df = pd.DataFrame(stab_rows)
    stability_df.to_csv(tables_dir / "04_stability_3_seeds.csv", index=False, encoding="utf-8-sig")

    # 6. Bootstrap 95% CI hop le tren chinh Top-100 Full Dataset + bang chan doan 30 khoi cum host
    bootstrap_df = full_top100_bootstrap_ci(ranked_map, k=100, n_boot=1000, seed=42)
    bootstrap_df.to_csv(tables_dir / "05_paired_bootstrap_ci.csv", index=False, encoding="utf-8-sig")

    host_boot_df = host_clustered_bootstrap_blocks(
        clean_df, snapshot_iso, base_cfg, m1_weights=m1_weights, max_per_host=args.max_per_host, n_blocks=30, n_boot=1000, seed=42
    )
    host_boot_df.to_csv(tables_dir / "14_host_clustered_bootstrap_ci.csv", index=False, encoding="utf-8-sig")

    # 7. Ablation & Sensitivity
    ablation_df = run_ablation_m1(clean_df, snapshot_iso, base_cfg, dev_scored, s0_r)
    ablation_df.to_csv(tables_dir / "06_ablation_m1.csv", index=False, encoding="utf-8-sig")

    hl_df, cap_df = run_sensitivity_suite(clean_df, snapshot_iso, base_cfg, m1_weights, dev_df.index)
    hl_df.to_csv(tables_dir / "07_sensitivity_halflife.csv", index=False, encoding="utf-8-sig")
    cap_df.to_csv(tables_dir / "08_sensitivity_max_per_host.csv", index=False, encoding="utf-8-sig")

    # 8. Bang Top 20 so sanh & Audit phan tang 100 IOC
    top20_frames = []
    for m_key, rdf in ranked_map.items():
        sub = rdf.head(20)[["rank", "id", "host_offline", "age_days", "freshness_score", "url_status_clean", "tags_clean"]].copy()
        sub.insert(0, "mo_hinh", m_key)
        top20_frames.append(sub)
    top20_df = pd.concat(top20_frames, ignore_index=True)
    top20_df.to_csv(tables_dir / "09_top20_comparison.csv", index=False, encoding="utf-8-sig")

    audit_df = build_stratified_audit_sample(ranked_map, seed=42)
    audit_df.to_csv(audit_dir / "stratified_audit_100_ioc.csv", index=False, encoding="utf-8-sig")

    audit_summary_df = pd.DataFrame([
        {"metric": "total_audit_sample", "value": int(len(audit_df)), "note": "20 Top_S0 + 20 Top_S1 + 20 Top_M1 + 20 Top_M2 + 20 Random_Tail"},
        {"metric": "verified_supported", "value": 0, "note": "Offline run only"},
        {"metric": "verified_contradicted", "value": 0, "note": "Offline run only"},
        {"metric": "inconclusive_pending", "value": int((audit_df["verdict"] == "inconclusive").sum()), "note": "Pending passive VirusTotal/ThreatFox lookup"},
        {"metric": "precision_at_k", "value": "NOT ESTIMABLE", "note": "Chua du nhan doc lap"},
        {"metric": "false_positive_rate", "value": "NOT ESTIMABLE", "note": "Khong coi offline la false positive"},
    ])
    audit_summary_df.to_csv(audit_dir / "ground_truth_status.csv", index=False, encoding="utf-8-sig")

    # 8b. Phan tich nhom tuoi IOC & cac truong hop doi hang manh (Error/Contradiction Analysis)
    bins = [-0.001, 1, 7, 30, 90, 10000]
    labels = ["<=1d", "1-7d", "7-30d", "30-90d", ">90d"]
    full_scored["age_bucket"] = pd.cut(full_scored["age_days"].astype(float), bins=bins, labels=labels)
    age_rows = []
    for lbl in labels:
        sub = full_scored[full_scored["age_bucket"] == lbl]
        age_rows.append({
            "age_bucket": lbl,
            "count": int(len(sub)),
            "pct_of_total": round(len(sub) * 100.0 / len(full_scored), 2),
            "online_pct": round(float((sub["url_status_clean"] == "online").mean() * 100.0), 2),
            "no_tags_pct": round(float((sub["tag_count"].astype(int) == 0).mean() * 100.0), 2),
            "missing_last_online_pct": round(float((sub["last_online_raw_clean"].astype(str).str.strip() == "").mean() * 100.0), 2),
            "unique_hosts": int(sub["host_offline"].nunique()),
        })
    age_bucket_df = pd.DataFrame(age_rows)
    age_bucket_df.to_csv(tables_dir / "11_age_bucket_analysis.csv", index=False, encoding="utf-8-sig")

    # Doi chieu rank S0, S1, M1, M2 cho Top 100 hop nhat de phan tich truong hop mau thuan
    r_s0 = s0_r.set_index("id")["rank"].astype(int)
    r_s1 = ranked_map["S1_Balanced"].set_index("id")["rank"].astype(int)
    r_m1 = m1_r.set_index("id")["rank"].astype(int)
    r_m2 = m2_r.set_index("id")["rank"].astype(int)
    cand_ids = list(dict.fromkeys(
        list(s0_r.head(15)["id"]) + list(m1_r.head(15)["id"]) + list(m2_r.head(15)["id"])
    ))
    shift_rows = []
    full_idx = full_scored.set_index("id")
    for cid in cand_ids:
        row = full_idx.loc[cid]
        rs0, rs1, rm1, rm2 = int(r_s0.loc[cid]), int(r_s1.loc[cid]), int(r_m1.loc[cid]), int(r_m2.loc[cid])
        shift_rows.append({
            "id": cid,
            "url_defanged": defang_url(str(row["url"])),
            "host_offline": str(row["host_offline"]),
            "age_days": float(row["age_days"]),
            "freshness_score": float(row["freshness_score"]),
            "status": str(row["url_status_clean"]),
            "tags_clean": str(row["tags_clean"]),
            "reporter": str(row["reporter_clean"]),
            "rank_S0": rs0,
            "rank_S1": rs1,
            "rank_M1": rm1,
            "rank_M2": rm2,
            "shift_S0_to_M1": rs0 - rm1,
            "shift_M1_to_M2": rm1 - rm2,
        })
    shift_df = pd.DataFrame(shift_rows).sort_values(by="shift_S0_to_M1", key=lambda s: s.abs(), ascending=False)
    shift_df.to_csv(tables_dir / "12_rank_shift_contradictions.csv", index=False, encoding="utf-8-sig")

    # 8c. Doi chieu chi tiet 41 IOC thieu tags trong Top-100 M2 vs 66 IOC bi loai khoi Top-100 M1
    m1_top100 = m1_r.head(100)
    m2_top100 = m2_r.head(100)
    m2_top100_ids = set(m2_top100["id"])
    dropped_m1 = m1_top100[~m1_top100["id"].isin(m2_top100_ids)]
    notags_m2 = m2_top100[m2_top100["tag_count"].astype(int) == 0]

    comp_m1_m2_rows = []
    for _, row in notags_m2.iterrows():
        cid = str(row["id"])
        comp_m1_m2_rows.append({
            "nhom": "M2_Top100_NoTags",
            "id": cid,
            "url_defanged": defang_url(str(row["url"])),
            "host_offline": str(row["host_offline"]),
            "age_days": float(row["age_days"]),
            "freshness_score": float(row["freshness_score"]),
            "status": str(row["url_status_clean"]),
            "tags_clean": str(row["tags_clean"]),
            "has_last_online": int(float(row["has_last_online"])),
            "reporter": str(row["reporter_clean"]),
            "rank_M1": int(r_m1.loc[cid]),
            "rank_M2": int(r_m2.loc[cid]),
            "ly_do": "IOC online rat moi khong co tags duoc day len Top-100 M2 sau khi cap host lon",
        })
    for _, row in dropped_m1.iterrows():
        cid = str(row["id"])
        comp_m1_m2_rows.append({
            "nhom": "Dropped_From_M1_Top100",
            "id": cid,
            "url_defanged": defang_url(str(row["url"])),
            "host_offline": str(row["host_offline"]),
            "age_days": float(row["age_days"]),
            "freshness_score": float(row["freshness_score"]),
            "status": str(row["url_status_clean"]),
            "tags_clean": str(row["tags_clean"]),
            "has_last_online": int(float(row["has_last_online"])),
            "reporter": str(row["reporter_clean"]),
            "rank_M1": int(r_m1.loc[cid]),
            "rank_M2": int(r_m2.loc[cid]),
            "ly_do": f"Vuot nguong max_per_host={args.max_per_host} nen bi day xuong overflow",
        })
    m2_notags_dropped_df = pd.DataFrame(comp_m1_m2_rows)
    m2_notags_dropped_df.to_csv(tables_dir / "13_m2_top100_notags_and_dropped_m1.csv", index=False, encoding="utf-8-sig")

    # 9. Xuat Excel tong hop
    entropy_table_df = pd.DataFrame(entropy_dev["details"])
    _save_dataframes_as_xlsx(
        tables_dir / "benchmark_summary.xlsx",
        [
            ("Benchmark_S0_M2", benchmark_df),
            ("Entropy_Weights", entropy_table_df),
            ("Feature_Diagnostics", diag_df),
            ("Stability_3_Seeds", stability_df),
            ("Paired_Bootstrap_CI", bootstrap_df),
            ("HostCluster_Bootstrap_CI", host_boot_df),
            ("Ablation_M1", ablation_df),
            ("Sensitivity_HalfLife", hl_df),
            ("Sensitivity_HostCap", cap_df),
            ("Age_Buckets", age_bucket_df),
            ("Rank_Shift_Cases", shift_df),
            ("M2_NoTags_vs_Dropped", m2_notags_dropped_df),
            ("Audit_Status", audit_summary_df),
        ],
    )

    # 10. Ve bieu do
    fig_paths = generate_figures(
        full_scored, entropy_dev, benchmark_df, ablation_df, hl_df, cap_df, stability_df, figures_dir
    )

    print(json.dumps({
        "status": "SUCCESS",
        "snapshot_utc": snapshot_iso,
        "clean_rows": int(len(clean_df)),
        "m1_weights_dev": m1_weights,
        "benchmark_xlsx": str(tables_dir / "benchmark_summary.xlsx"),
        "figures": fig_paths,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
