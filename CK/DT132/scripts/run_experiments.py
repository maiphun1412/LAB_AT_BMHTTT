"""
DT132 - Thuc nghiem mo rong (scoring heuristics, chua co ground truth):
- Giu nguyen S0 (Baseline) va S1 (0.50/0.30/0.10/0.10), S2 (0.70/0.15/0.10/0.05), S3 (0.30/0.40/0.20/0.10).
- Thay the T1-T3 cutoff qua khu (co nguy co temporal leakage tren snapshot don) bang
  3 phep thu lay mau co kiem soat tai cung snapshot_utc (co dinh seed = 42, 102, 202).
- Do rank correlation, Top-K overlap, unique host, Freshness, online ratio, thoi gian & peak RAM.
KHONG sua file goc, KHONG truy cap URL IOC, KHONG ghi DB.
"""

from __future__ import annotations

import json
import random
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from score_rank import _save_dataframes_as_xlsx, compute_scores, load_scoring_config

SCENARIOS = {
    "S0_Baseline": {"freshness": 1.0, "status": 0.0, "tags": 0.0, "provenance": 0.0},
    "S1_Balanced": {"freshness": 0.50, "status": 0.30, "tags": 0.10, "provenance": 0.10},
    "S2_FreshnessHeavy": {"freshness": 0.70, "status": 0.15, "tags": 0.10, "provenance": 0.05},
    "S3_MetadataHeavy": {"freshness": 0.30, "status": 0.40, "tags": 0.20, "provenance": 0.10},
}


def rank_dataframe(scored_df: pd.DataFrame, score_col: str, rank_col: str) -> pd.DataFrame:
    ranked = scored_df.sort_values(
        by=[score_col, "freshness_score", "dateadded_utc", "id"],
        ascending=[False, False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    ranked[rank_col] = ranked.index + 1
    return ranked


def evaluate_scenario(
    clean_df: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    scenario_name: str,
    weights: dict[str, float],
    baseline_ranked: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Chay cham diem cho 1 cau hinh va do chi phi thoi gian/RAM."""
    cfg = {**base_cfg, "weights": weights}
    tracemalloc.start()
    t0 = time.perf_counter()

    scored = compute_scores(clean_df, snapshot_iso, cfg)
    score_col = "freshness_score" if scenario_name == "S0_Baseline" else "priority_score"
    ranked = rank_dataframe(scored, score_col=score_col, rank_col="rank")

    elapsed_sec = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    ref_df = ranked if baseline_ranked is None else baseline_ranked
    top10_ref = set(ref_df.head(10)["id"])
    top100_ref = set(ref_df.head(100)["id"])

    top10 = ranked.head(10)
    top100 = ranked.head(100)

    # Spearman rank correlation vs S0 Baseline
    if baseline_ranked is None:
        spearman_vs_s0 = 1.0
    else:
        merged = ranked[["id", "rank"]].merge(
            ref_df[["id", "rank"]], on="id", suffixes=("_cur", "_s0")
        )
        spearman_vs_s0 = float(merged["rank_cur"].corr(merged["rank_s0"], method="spearman"))

    metrics = {
        "cau_hinh": scenario_name,
        "w_freshness": weights["freshness"],
        "w_status": weights["status"],
        "w_tags": weights["tags"],
        "w_provenance": weights["provenance"],
        "so_dong": int(len(ranked)),
        "top10_overlap_vs_s0": int(len(set(top10["id"]).intersection(top10_ref))),
        "top100_overlap_vs_s0": int(len(set(top100["id"]).intersection(top100_ref))),
        "spearman_rho_vs_s0": round(spearman_vs_s0, 6),
        "median_freshness_all": round(float(ranked["freshness_score"].median()), 6),
        "median_freshness_top10": round(float(top10["freshness_score"].median()), 6),
        "median_freshness_top100": round(float(top100["freshness_score"].median()), 6),
        "unique_url_top10": int(top10["url"].nunique()),
        "unique_host_top10": int(top10["host_offline"].nunique()),
        "unique_url_top100": int(top100["url"].nunique()),
        "unique_host_top100": int(top100["host_offline"].nunique()),
        "online_in_top10": int((top10["url_status_clean"] == "online").sum()),
        "online_ratio_top10": round(float((top10["url_status_clean"] == "online").mean()), 4),
        "online_in_top100": int((top100["url_status_clean"] == "online").sum()),
        "online_ratio_top100": round(float((top100["url_status_clean"] == "online").mean()), 4),
        "elapsed_sec": round(elapsed_sec, 4),
        "peak_ram_mb": round(peak_bytes / (1024 * 1024), 2),
    }
    return ranked, metrics


def build_controlled_snapshot_samples(
    clean_df: pd.DataFrame,
    snapshot_iso: str,
    seeds: tuple[int, ...] = (42, 102, 202),
    sample_fraction: float = 1 / 3,
) -> list[dict]:
    """
    Tao 3 phep thu lay mau ngau nhien co kiem soat tai CUNG snapshot_utc (2026-10-09),
    co dinh seed de tranh temporal leakage do gia lap cutoff qua khu tren snapshot don.
    """
    sample_n = max(1, int(len(clean_df) * sample_fraction))
    samples = []
    for idx, seed in enumerate(seeds, start=1):
        sub_df = clean_df.sample(n=sample_n, replace=False, random_state=seed).reset_index(drop=True)
        samples.append({
            "sample_id": f"R{idx}_SnapshotSample_Seed{seed}",
            "df": sub_df,
            "cutoff_utc": snapshot_iso,
            "seed": seed,
            "sample_n": int(len(sub_df)),
        })
    return samples


def run_all_experiments(base_dir: Path) -> dict:
    clean_csv = base_dir / "data" / "urlhaus_clean.csv"
    manifest_path = base_dir / "results" / "manifest.json"
    config_path = base_dir / "config" / "scoring_config.json"
    results_dir = base_dir / "results"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_cfg = load_scoring_config(config_path)
    clean_df = pd.read_csv(clean_csv, dtype=str, keep_default_na=False)
    snapshot_iso = manifest["snapshot_utc"]

    run_logs = {
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_utc": snapshot_iso,
        "dataset_rows": int(len(clean_df)),
        "study_scope_note": (
            "Nghien cuu scoring heuristics tren 1 snapshot tinh (chua co ground truth). "
            "Khong dung cutoff qua khu vi url_status_clean, last_online_utc va metadata phan anh snapshot 2026-10-09."
        ),
        "full_dataset_runs": [],
        "controlled_snapshot_runs": [],
    }

    # 1. Chay S0, S1, S2, S3 tren toan bo tap du lieu sach
    ranked_map: dict[str, pd.DataFrame] = {}
    metrics_list: list[dict] = []

    s0_ranked, s0_metrics = evaluate_scenario(
        clean_df, snapshot_iso, base_cfg, "S0_Baseline", SCENARIOS["S0_Baseline"], baseline_ranked=None
    )
    ranked_map["S0_Baseline"] = s0_ranked
    metrics_list.append(s0_metrics)
    run_logs["full_dataset_runs"].append(s0_metrics)

    for sc_name in ["S1_Balanced", "S2_FreshnessHeavy", "S3_MetadataHeavy"]:
        r_df, m = evaluate_scenario(
            clean_df, snapshot_iso, base_cfg, sc_name, SCENARIOS[sc_name], baseline_ranked=s0_ranked
        )
        ranked_map[sc_name] = r_df
        metrics_list.append(m)
        run_logs["full_dataset_runs"].append(m)

    compare_df = pd.DataFrame(metrics_list)
    compare_csv = results_dir / "06_so_sanh_S0_S1_S2_S3.csv"
    compare_df.to_csv(compare_csv, index=False, encoding="utf-8-sig")

    # Bang Top 10 song song cua S0..S3
    top10_frames = []
    for sc_name, r_df in ranked_map.items():
        sub = r_df.head(10)[["rank", "id", "url", "age_days", "freshness_score", "priority_score", "url_status_clean", "tags_clean"]].copy()
        sub.insert(0, "cau_hinh", sc_name)
        top10_frames.append(sub)
    top10_all_df = pd.concat(top10_frames, ignore_index=True)

    # 2. Chay 3 phep thu lay mau co kiem soat tai cung snapshot_utc + co dinh seed (42, 102, 202)
    samples = build_controlled_snapshot_samples(clean_df, snapshot_iso)
    stability_rows = []
    for s_info in samples:
        random.seed(s_info["seed"])
        s_df = s_info["df"]
        s_cutoff = s_info["cutoff_utc"]

        s_s0, s_s0_m = evaluate_scenario(
            s_df, s_cutoff, base_cfg, "S0_Baseline", SCENARIOS["S0_Baseline"], baseline_ranked=None
        )
        s0_entry = {
            "phep_thu": s_info["sample_id"],
            "snapshot_utc": s_cutoff,
            "seed": s_info["seed"],
            "ghi_chu_gioi_han": "Scoring heuristics tren cung snapshot 2026-10-09; chua co ground truth",
            **s_s0_m,
        }
        stability_rows.append(s0_entry)
        run_logs["controlled_snapshot_runs"].append(s0_entry)

        for sc_name in ["S1_Balanced", "S2_FreshnessHeavy", "S3_MetadataHeavy"]:
            _, s_m = evaluate_scenario(
                s_df, s_cutoff, base_cfg, sc_name, SCENARIOS[sc_name], baseline_ranked=s_s0
            )
            row_entry = {
                "phep_thu": s_info["sample_id"],
                "snapshot_utc": s_cutoff,
                "seed": s_info["seed"],
                "ghi_chu_gioi_han": "Scoring heuristics tren cung snapshot 2026-10-09; chua co ground truth",
                **s_m,
            }
            stability_rows.append(row_entry)
            run_logs["controlled_snapshot_runs"].append(row_entry)

    stability_df = pd.DataFrame(stability_rows)
    stability_csv = results_dir / "07_phan_tich_do_on_dinh_3_tap.csv"
    stability_df.to_csv(stability_csv, index=False, encoding="utf-8-sig")

    # 3. Chon 6 IOC that tieu bieu giai thich su thay doi thu hang qua S0 -> S1 -> S2 -> S3
    s0_idx = s0_ranked.set_index("id")
    s1_idx = ranked_map["S1_Balanced"].set_index("id")
    s2_idx = ranked_map["S2_FreshnessHeavy"].set_index("id")
    s3_idx = ranked_map["S3_MetadataHeavy"].set_index("id")

    # Chon: Top 1 S0 (thieu tag), Top 1 S1, Top 1 S3, 1 IOC online khong tag giua bang, 1 IOC offline co tag, 1 IOC cu
    candidate_ids: list[str] = []
    candidate_ids.append(str(s0_ranked.iloc[0]["id"]))
    candidate_ids.append(str(ranked_map["S1_Balanced"].iloc[0]["id"]))
    candidate_ids.append(str(ranked_map["S2_FreshnessHeavy"].iloc[0]["id"]))
    candidate_ids.append(str(ranked_map["S3_MetadataHeavy"].iloc[0]["id"]))

    offline_with_tags = s0_ranked[(s0_ranked["url_status_clean"] == "offline") & (s0_ranked["tags_clean"] != "")].head(1)
    if not offline_with_tags.empty:
        candidate_ids.append(str(offline_with_tags.iloc[0]["id"]))

    online_no_tags_old = s0_ranked[(s0_ranked["url_status_clean"] == "online") & (s0_ranked["tags_clean"] == "") & (s0_ranked["age_days"] > 1.0)].head(1)
    if not online_no_tags_old.empty:
        candidate_ids.append(str(online_no_tags_old.iloc[0]["id"]))

    # Dam bao duy nhat va it nhat 5 IOC
    seen_ids = []
    for cid in candidate_ids:
        if cid not in seen_ids:
            seen_ids.append(cid)
    if len(seen_ids) < 6:
        for extra_id in s0_ranked["id"].head(20):
            sid = str(extra_id)
            if sid not in seen_ids:
                seen_ids.append(sid)
            if len(seen_ids) >= 6:
                break

    explain_rows = []
    for cid in seen_ids:
        r0 = s0_idx.loc[cid]
        r1 = s1_idx.loc[cid]
        r2 = s2_idx.loc[cid]
        r3 = s3_idx.loc[cid]
        reason_parts = []
        if r1["tags_score"] == 0:
            reason_parts.append("Khong co tags (mat diem tags)")
        else:
            reason_parts.append(f"Co tags ({r1['tags_clean']})")
        if r1["url_status_clean"] == "online":
            reason_parts.append("online (+diem status)")
        else:
            reason_parts.append("offline (giam manh o S1/S3)")
        explain_rows.append({
            "id": cid,
            "url": r0["url"],
            "age_days": r0["age_days"],
            "url_status": r0["url_status_clean"],
            "tags": r0["tags_clean"],
            "reporter": r0["reporter_clean"],
            "freshness_score": r0["freshness_score"],
            "status_score": r1["status_score"],
            "tags_score": r1["tags_score"],
            "provenance_score": r1["provenance_score"],
            "rank_S0": int(r0["rank"]),
            "rank_S1": int(r1["rank"]),
            "score_S1": r1["priority_score"],
            "rank_S2": int(r2["rank"]),
            "score_S2": r2["priority_score"],
            "rank_S3": int(r3["rank"]),
            "score_S3": r3["priority_score"],
            "giai_thich_thay_doi": "; ".join(reason_parts),
        })

    explain_df = pd.DataFrame(explain_rows)
    explain_csv = results_dir / "08_giai_thich_5_ioc_thay_doi_hang.csv"
    explain_df.to_csv(explain_csv, index=False, encoding="utf-8-sig")

    logs_json = results_dir / "09_run_logs.json"
    logs_json.write_text(json.dumps(run_logs, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4. Xuat Excel tong hop moi (giu nguyen file Excel cu)
    excel_ext = results_dir / "DT132_thuc_nghiem_mo_rong.xlsx"
    logs_flat_df = pd.DataFrame(run_logs["full_dataset_runs"] + run_logs["controlled_snapshot_runs"])
    _save_dataframes_as_xlsx(
        excel_ext,
        [
            ("SoSanh_S0_S1_S2_S3", compare_df),
            ("OnDinh_3PhepThu_Snapshot", stability_df),
            ("Top10_S0_S1_S2_S3", top10_all_df),
            ("GiaiThich_IOC", explain_df),
            ("CauHinh_RunLog", logs_flat_df),
        ],
    )

    return {
        "compare_summary": metrics_list,
        "stability_rows_count": len(stability_rows),
        "explained_iocs_count": len(explain_rows),
        "outputs": [
            str(compare_csv),
            str(stability_csv),
            str(explain_csv),
            str(logs_json),
            str(excel_ext),
        ],
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    out = run_all_experiments(base_dir)
    print(json.dumps(out, ensure_ascii=False, indent=2))
