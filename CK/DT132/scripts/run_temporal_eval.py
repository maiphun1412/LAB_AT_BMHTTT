"""
DT132 - Danh gia da snapshot theo thoi gian (Temporal Evaluation).
Doc snapshot moi tu data/snapshots/ (CSV dump hoac JSON API URLhaus),
kiem tra chat luong, do overlap voi snapshot cu (2026-10-09) va chay S0, S1, M1, M2
su dung trong so M1 da co dinh tu dev_split (khong fit lai de tranh leakage).

Neu chua co snapshot moi trong data/snapshots/, bao cao NO_NEW_SNAPSHOT va KHONG tao ket qua gia.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from dotenv import load_dotenv

DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ingest_clean import compute_sha256, parse_header_metadata
from m1_m2_models import M1_FEATURE_SPECS, evaluate_ranking_metrics, rank_m1, rerank_diversity
from run_experiments import SCENARIOS, rank_dataframe
from score_rank import compute_scores, load_scoring_config


def _extract_host(raw_url: str) -> str:
    try:
        return (urlsplit(str(raw_url)).hostname or "").lower()
    except Exception:
        return ""


def load_new_snapshot(snapshot_path: Path, meta_path: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """Doc va chuan hoa snapshot moi (.csv hoac .json) thanh schema chuan cua DT132."""
    sha256_hex = compute_sha256(snapshot_path)

    if snapshot_path.suffix.lower() == ".json":
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
        rows = payload.get("urls", []) if isinstance(payload, dict) else []
        raw_df = pd.DataFrame(rows)
        if raw_df.empty:
            raise ValueError(f"Snapshot JSON khong co ban ghi nao: {snapshot_path}")
        # Chuan hoa ten cot tu API (/v1/urls/recent/) sang schema noi bo
        col_map = {
            "date_added": "dateadded",
            "urlhaus_reference": "urlhaus_link",
        }
        raw_df = raw_df.rename(columns=col_map)
        for req in ["id", "dateadded", "url", "url_status", "last_online", "threat", "tags", "urlhaus_link", "reporter"]:
            if req not in raw_df.columns:
                raw_df[req] = ""
        # Chuyen list tags thanh chuoi phan cach dau phay neu la list
        raw_df["tags"] = raw_df["tags"].apply(lambda v: ",".join(v) if isinstance(v, list) else ("" if v is None else str(v)))
        if meta_path and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            snap_iso = meta.get("fetch_timestamp_utc")
        else:
            snap_iso = datetime.now(timezone.utc).isoformat()
    else:
        header_meta = parse_header_metadata(snapshot_path)
        snap_iso = header_meta.get("snapshot_updated_utc_iso")
        if not snap_iso and meta_path and meta_path.exists():
            snap_iso = json.loads(meta_path.read_text(encoding="utf-8")).get("fetch_timestamp_utc")
        if not snap_iso:
            snap_iso = datetime.now(timezone.utc).isoformat()
        # Tim dong header
        skip_rows = 0
        with snapshot_path.open("r", encoding="utf-8", errors="replace") as f:
            for idx, line in enumerate(f):
                if line.strip().startswith("#") and "id,dateadded,url" in line:
                    skip_rows = idx
                    break
        raw_df = pd.read_csv(snapshot_path, skiprows=skip_rows, dtype=str, keep_default_na=False)
        raw_df.columns = [c.lstrip("# ").strip() for c in raw_df.columns]

    raw_count = int(len(raw_df))
    for col in ["id", "dateadded", "url", "url_status", "last_online", "threat", "tags", "urlhaus_link", "reporter"]:
        raw_df[col] = raw_df[col].astype(str).str.strip()

    raw_df["dateadded_utc"] = pd.to_datetime(raw_df["dateadded"], utc=True, errors="coerce")
    raw_df["last_online_raw_clean"] = raw_df["last_online"].replace({"None": "", "none": "", "NULL": "", "null": ""})
    raw_df["last_online_utc"] = pd.to_datetime(raw_df["last_online_raw_clean"], utc=True, errors="coerce")

    valid_mask = (raw_df["url"] != "") & raw_df["dateadded_utc"].notna()
    clean_df = raw_df.loc[valid_mask].copy()
    clean_df["url_status_clean"] = clean_df["url_status"].str.lower().replace({"": "unknown", "none": "unknown"})
    clean_df["threat_clean"] = clean_df["threat"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["tags_clean"] = clean_df["tags"].replace({"None": "", "none": "", "null": ""})
    clean_df["reporter_clean"] = clean_df["reporter"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["host_offline"] = clean_df["url"].apply(_extract_host)

    clean_df = clean_df.sort_values(by=["dateadded_utc", "id"], ascending=[False, False], kind="mergesort")
    dup_url_dropped = int(clean_df.duplicated(subset=["url"], keep="first").sum())
    clean_df = clean_df.drop_duplicates(subset=["url"], keep="first").reset_index(drop=True)

    info = {
        "snapshot_file": str(snapshot_path),
        "sha256": sha256_hex,
        "snapshot_utc": snap_iso,
        "raw_rows": raw_count,
        "clean_rows": int(len(clean_df)),
        "dropped_invalid_rows": int(raw_count - int(valid_mask.sum())),
        "dropped_exact_duplicate_urls": dup_url_dropped,
        "missing_tags_count": int((clean_df["tags_clean"] == "").sum()),
        "missing_last_online_count": int((clean_df["last_online_raw_clean"] == "").sum()),
        "unique_hosts": int(clean_df["host_offline"].nunique()),
    }
    return clean_df, info


def evaluate_new_snapshot(
    new_clean_df: pd.DataFrame,
    new_info: dict,
    old_clean_df: pd.DataFrame,
    base_cfg: dict,
    frozen_m1_weights: dict[str, float],
    max_per_host: int = 2,
) -> tuple[pd.DataFrame, dict]:
    """Danh gia S0, S1, M1 (frozen weights), M2 tren snapshot moi va tinh overlap voi snapshot cu."""
    old_urls = set(old_clean_df["url"].astype(str))
    old_ids = set(old_clean_df["id"].astype(str))
    new_urls = set(new_clean_df["url"].astype(str))
    new_ids = set(new_clean_df["id"].astype(str))

    overlap_urls = len(old_urls.intersection(new_urls))
    overlap_ids = len(old_ids.intersection(new_ids))

    snap_iso = new_info["snapshot_utc"]
    scored = compute_scores(new_clean_df, snap_iso, base_cfg)

    s0_r = rank_dataframe(scored, "freshness_score", "rank")
    s1_r = rank_dataframe(scored, "priority_score", "rank")
    m1_r = rank_m1(scored, weights=frozen_m1_weights, feature_specs=M1_FEATURE_SPECS)
    m2_r = rerank_diversity(m1_r, max_per_host=max_per_host)

    rows = [
        evaluate_ranking_metrics(s0_r, "S0_Baseline", baseline_ranked=None, ks=(10, 50, 100)),
        evaluate_ranking_metrics(s1_r, "S1_Balanced", baseline_ranked=s0_r, ks=(10, 50, 100)),
        evaluate_ranking_metrics(m1_r, "M1_Entropy_TOPSIS_Frozen", baseline_ranked=s0_r, ks=(10, 50, 100)),
        evaluate_ranking_metrics(m2_r, f"M2_Diversity_Cap{max_per_host}", baseline_ranked=s0_r, ks=(10, 50, 100)),
    ]
    comp_df = pd.DataFrame(rows)
    comp_df.insert(0, "snapshot_utc", snap_iso)

    summary = {
        **new_info,
        "overlap_url_count_vs_2026_10_09": overlap_urls,
        "overlap_url_pct_of_new": round(overlap_urls * 100.0 / max(1, len(new_urls)), 2),
        "overlap_id_count_vs_2026_10_09": overlap_ids,
        "freshness_distribution": {
            "min": round(float(scored["freshness_score"].min()), 6),
            "median": round(float(scored["freshness_score"].median()), 6),
            "mean": round(float(scored["freshness_score"].mean()), 6),
            "max": round(float(scored["freshness_score"].max()), 6),
        },
        "leakage_check": "PASS (M1 weights frozen from dev_split of 2026-10-09; not refitted on new snapshot)",
    }
    return comp_df, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 - Danh gia da snapshot theo thoi gian")
    parser.add_argument("--base-dir", default=str(SCRIPTS_DIR.parent), help="Thu muc goc CK/DT132")
    parser.add_argument("--max-per-host", type=int, default=2, help="Nguong host cho M2")
    args = parser.parse_args()

    base_dir = Path(args.base_dir).resolve()
    env_file = base_dir / ".env"
    if env_file.exists():
        load_dotenv(dotenv_path=env_file, override=False)
    snap_dir = base_dir / "data" / "snapshots"
    candidates = sorted(
        list(snap_dir.glob("*.csv")) + list(snap_dir.glob("*.json")) if snap_dir.exists() else []
    )
    # Loai bo file .meta.json
    candidates = [p for p in candidates if not p.name.endswith(".meta.json")]

    if not candidates:
        print(json.dumps({
            "status": "NO_NEW_SNAPSHOT",
            "message": "Chua co snapshot moi trong data/snapshots/. Khong tao ket qua gia.",
            "how_to_fetch": "python scripts/fetch_urlhaus_snapshot.py --mode api --out-dir data/snapshots (yeu cau URLHAUS_AUTH_KEY) hoac --mode csv",
        }, indent=2, ensure_ascii=False))
        return

    latest = candidates[-1]
    meta_candidate = latest.with_suffix(".meta.json")
    new_clean_df, new_info = load_new_snapshot(latest, meta_candidate)

    old_clean_df = pd.read_csv(base_dir / "data" / "urlhaus_clean.csv", dtype=str, keep_default_na=False)
    base_cfg = load_scoring_config(base_dir / "config" / "scoring_config.json")
    cfg_candidates = [
        base_dir / "final_research" / "models" / "model_config.json",
        base_dir / "final_research" / "model_config.json",
    ]
    model_cfg_path = next((p for p in cfg_candidates if p.exists()), cfg_candidates[0])
    model_cfg = json.loads(model_cfg_path.read_text(encoding="utf-8"))
    frozen_weights = model_cfg["m1_entropy_fit_dev"]["weights"]

    comp_df, summary = evaluate_new_snapshot(
        new_clean_df, new_info, old_clean_df, base_cfg, frozen_weights, max_per_host=args.max_per_host
    )

    out_csv = base_dir / "final_research" / "tables" / "10_temporal_snapshot_comparison.csv"
    out_json = base_dir / "final_research" / "temporal_eval_report.json"
    comp_df.to_csv(out_csv, index=False, encoding="utf-8-sig")
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({
        "status": "SUCCESS",
        "temporal_comparison_csv": str(out_csv),
        "temporal_report_json": str(out_json),
        "summary": summary,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
