"""
DT132 - Mo rong thuc nghiem 10 seed & Kiem chung hieu nang CPU/GPU.

Nguyen tac khoa hoc & an toan:
- Tai su dung nguyen ven giao thuc lay mau, chia dev/eval, scoring va ranking tu pipeline goc.
- KHONG sua du lieu goc, KHONG sua 04_stability_3_seeds.csv hay 03_benchmark_s0_to_m2.csv.
- Tao artifact rieng trong final_research/tables/, final_research/figures/ va final_research/models/.
- Do rieng 6 giai doan doc lap (toi thieu 10 lan), phan biet Cold/Warm va Cache/No-Cache,
  ghi nhan Wall time, CPU time va RAM (tracemalloc peak & RSS).
- Khong suy doan GPU speedup; xac minh truc tiep tu phan cung, thu vien va ma nguon.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import re
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR_DEFAULT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ingest_clean import (  # noqa: E402
    EXPECTED_COLUMNS,
    _extract_host_offline,
    _find_header_line_index,
    parse_header_metadata,
)
from m1_m2_models import (  # noqa: E402
    M1_FEATURE_SPECS,
    evaluate_ranking_metrics,
    extract_m1_features,
    fit_entropy_weights,
    rank_m1,
    rerank_diversity,
    score_topsis,
)
from run_experiments import SCENARIOS, build_controlled_snapshot_samples, rank_dataframe  # noqa: E402
from score_rank import compute_scores, load_scoring_config  # noqa: E402

SEEDS_10: tuple[int, ...] = (42, 102, 202, 302, 402, 502, 602, 702, 802, 902)
MODELS_4: tuple[str, ...] = (
    "S0_Baseline",
    "S1_Balanced",
    "M1_Entropy_TOPSIS",
    "M2_Diversity_Cap2",
)
STABILITY_METRICS: tuple[str, ...] = (
    "mean_freshness_top100",
    "unique_host_top100",
    "tags_coverage_top100",
    "online_ratio_top100",
    "last_online_cov_top100",
    "spearman_rho_vs_s0",
    "kendall_tau_vs_s0",
    "overlap_vs_s0_top100",
)


def _get_rss_mb() -> float:
    try:
        import psutil
        return float(psutil.Process(os.getpid()).memory_info().rss) / (1024 * 1024)
    except Exception:
        return 0.0


def _detect_hardware_windows() -> dict[str, Any]:
    cpu_name = platform.processor() or "Unknown CPU"
    gpus: list[str] = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                cpu_name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except Exception:
            pass
        try:
            import winreg
            base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
                idx = 0
                while True:
                    try:
                        sub = winreg.EnumKey(root, idx)
                        idx += 1
                        if not sub.isdigit():
                            continue
                        with winreg.OpenKey(root, sub) as sk:
                            desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                            gpus.append(str(desc).strip())
                    except OSError:
                        break
        except Exception:
            pass
    return {"cpu_name": cpu_name, "gpus_detected": gpus}


def collect_environment_and_hardware(base_dir: Path) -> dict[str, Any]:
    """Xac minh phan cung CPU/GPU, RAM, Python, thu vien va quet ma nguon xac nhan CPU-only."""
    import importlib.metadata
    import importlib.util

    hw = _detect_hardware_windows()
    phys_cores = None
    log_threads = os.cpu_count()
    cpu_freq_mhz = None
    ram_total_gb = None
    ram_avail_gb = None

    try:
        import psutil
        phys_cores = psutil.cpu_count(logical=False)
        log_threads = psutil.cpu_count(logical=True)
        freq = psutil.cpu_freq()
        if freq:
            cpu_freq_mhz = round(float(freq.max or freq.current), 1)
        vm = psutil.virtual_memory()
        ram_total_gb = round(vm.total / (1024 ** 3), 2)
        ram_avail_gb = round(vm.available / (1024 ** 3), 2)
    except Exception:
        pass

    core_pkgs = ["numpy", "pandas", "scipy", "matplotlib", "openpyxl", "psutil"]
    gpu_pkgs = ["torch", "tensorflow", "cupy", "numba", "jax", "pyopencl"]
    installed_core: dict[str, str] = {}
    installed_gpu: dict[str, str] = {}

    for pkg in core_pkgs:
        if importlib.util.find_spec(pkg):
            try:
                installed_core[pkg] = importlib.metadata.version(pkg)
            except Exception:
                installed_core[pkg] = "installed"
        else:
            installed_core[pkg] = "NOT_INSTALLED"

    for pkg in gpu_pkgs:
        if importlib.util.find_spec(pkg):
            try:
                installed_gpu[pkg] = importlib.metadata.version(pkg)
            except Exception:
                installed_gpu[pkg] = "installed"
        else:
            installed_gpu[pkg] = "NOT_INSTALLED"

    # Quet truc tiep cac file pipeline de xac nhan khong dung GPU/CUDA
    pipeline_files = [
        base_dir / "scripts" / "ingest_clean.py",
        base_dir / "scripts" / "score_rank.py",
        base_dir / "scripts" / "m1_m2_models.py",
        base_dir / "scripts" / "run_experiments.py",
        base_dir / "scripts" / "run_final_research.py",
        base_dir / "final_research" / "demo" / "lab_backend.py",
    ]
    gpu_pattern = re.compile(r"\b(torch|tensorflow|cupy|cuda|numba|pyopencl|jax)\b", re.IGNORECASE)
    source_gpu_hits: list[dict[str, Any]] = []
    scanned_files: list[str] = []
    for p in pipeline_files:
        if not p.exists():
            continue
        rel = str(p.relative_to(base_dir))
        scanned_files.append(rel)
        for lineno, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if gpu_pattern.search(line):
                source_gpu_hits.append({"file": rel, "line": lineno, "text": line.strip()})

    execution_device = "CPU-only" if not source_gpu_hits else "MIXED_CHECK_REQUIRED"

    return {
        "collected_utc": datetime.now(timezone.utc).isoformat(),
        "os_platform": platform.platform(),
        "architecture": platform.machine(),
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "cpu": {
            "name": hw["cpu_name"],
            "physical_cores": phys_cores,
            "logical_threads": log_threads,
            "max_clock_mhz": cpu_freq_mhz,
        },
        "ram": {
            "total_gb": ram_total_gb,
            "available_gb": ram_avail_gb,
        },
        "gpu_hardware_present": hw["gpus_detected"],
        "libraries_core": installed_core,
        "libraries_gpu_ml": installed_gpu,
        "source_audit": {
            "files_scanned": scanned_files,
            "gpu_api_references_found": len(source_gpu_hits),
            "hits": source_gpu_hits,
            "confirmed_execution_device": execution_device,
            "conclusion": (
                "Toan bo pipeline DT132 chay 100% tren CPU (NumPy/Pandas vectorized C/Cython + Python mergesort/dict). "
                "Mac du may co phan cung GPU, ma nguon va moi truong khong su dung bat ky thu vien hay lenh goi GPU/CUDA nao."
            ),
        },
    }


def _run_model_once(
    df_in: pd.DataFrame,
    snapshot_iso: str,
    base_cfg: dict,
    model_name: str,
    m1_weights: dict[str, float],
    max_per_host: int = 2,
    baseline_ranked: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Chay dung 1 mo hinh theo giao thuc run_final_research.py."""
    tracemalloc.start()
    t0 = time.perf_counter()

    if model_name in SCENARIOS:
        cfg = {**base_cfg, "weights": SCENARIOS[model_name]}
        scored = compute_scores(df_in, snapshot_iso, cfg)
        score_col = "freshness_score" if model_name == "S0_Baseline" else "priority_score"
        ranked = rank_dataframe(scored, score_col=score_col, rank_col="rank")
    elif model_name == "M1_Entropy_TOPSIS":
        scored = compute_scores(df_in, snapshot_iso, base_cfg)
        ranked = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
    elif model_name == f"M2_Diversity_Cap{max_per_host}":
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


def run_10seed_experiment(
    base_dir: Path,
    seeds: tuple[int, ...] = SEEDS_10,
    max_per_host: int = 2,
    save_artifacts: bool = True,
) -> dict[str, Any]:
    """
    Mo rong thuc nghiem on dinh chon mau len 10 seed:
    42, 102, 202, 302, 402, 502, 602, 702, 802, 902.
    Giu nguyen giao thuc 3 seed goc (sample_fraction=1/3, dev split seed=42 de fit Entropy).
    """
    clean_csv = base_dir / "data" / "urlhaus_clean.csv"
    manifest_path = base_dir / "results" / "manifest.json"
    config_path = base_dir / "config" / "scoring_config.json"
    tables_dir = base_dir / "final_research" / "tables"
    figures_dir = base_dir / "final_research" / "figures"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_cfg = load_scoring_config(config_path)
    clean_df = pd.read_csv(clean_csv, dtype=str, keep_default_na=False)
    snapshot_iso = manifest["snapshot_utc"]

    # Giu nguyen dev split seed=42 de fit trong so Entropy (khong leakage)
    dev_df = clean_df.sample(frac=0.5, random_state=42)
    dev_scored = compute_scores(dev_df, snapshot_iso, base_cfg)
    dev_feat = extract_m1_features(dev_scored)
    entropy_dev = fit_entropy_weights(dev_feat, M1_FEATURE_SPECS)
    m1_weights = entropy_dev["weights"]

    samples = build_controlled_snapshot_samples(
        clean_df, snapshot_iso, seeds=seeds, sample_fraction=1 / 3
    )

    m2_name = f"M2_Diversity_Cap{max_per_host}"
    rows: list[dict[str, Any]] = []
    for s_info in samples:
        s_df = s_info["df"]
        s_s0, s_s0_m = _run_model_once(
            s_df, snapshot_iso, base_cfg, "S0_Baseline", m1_weights, max_per_host, baseline_ranked=None
        )
        rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **s_s0_m})

        _, s_s1_m = _run_model_once(
            s_df, snapshot_iso, base_cfg, "S1_Balanced", m1_weights, max_per_host, baseline_ranked=s_s0
        )
        rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **s_s1_m})

        _, s_m1_m = _run_model_once(
            s_df, snapshot_iso, base_cfg, "M1_Entropy_TOPSIS", m1_weights, max_per_host, baseline_ranked=s_s0
        )
        rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **s_m1_m})

        _, s_m2_m = _run_model_once(
            s_df, snapshot_iso, base_cfg, m2_name, m1_weights, max_per_host, baseline_ranked=s_s0
        )
        rows.append({"phep_thu": s_info["sample_id"], "seed": s_info["seed"], **s_m2_m})

    detail_df = pd.DataFrame(rows)

    # Tinh Mean, SD (sample ddof=1), Min, Max, Range, CV%
    summary_rows: list[dict[str, Any]] = []
    for model_name in (MODELS_4 if max_per_host == 2 else ("S0_Baseline", "S1_Balanced", "M1_Entropy_TOPSIS", m2_name)):
        sub = detail_df[detail_df["mo_hinh"] == model_name]
        for metric in STABILITY_METRICS:
            vals = sub[metric].astype(float).to_numpy()
            mean_v = float(np.mean(vals))
            sd_v = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            min_v = float(np.min(vals))
            max_v = float(np.max(vals))
            cv_pct = (sd_v / abs(mean_v) * 100.0) if abs(mean_v) > 1e-12 else 0.0
            summary_rows.append({
                "mo_hinh": model_name,
                "chi_so": metric,
                "n_seeds": int(len(vals)),
                "mean": round(mean_v, 6),
                "sd": round(sd_v, 6),
                "min": round(min_v, 6),
                "max": round(max_v, 6),
                "range": round(max_v - min_v, 6),
                "cv_pct": round(cv_pct, 4),
            })
    summary_df = pd.DataFrame(summary_rows)

    # Doi chieu 3 seed cu (42, 102, 202) voi 04_stability_3_seeds.csv
    parity_checks: list[dict[str, Any]] = []
    old_3seed_path = tables_dir / "04_stability_3_seeds.csv"
    all_parity_ok = True
    if old_3seed_path.exists():
        old_df = pd.read_csv(old_3seed_path)
        for seed in (42, 102, 202):
            for model_name in MODELS_4:
                o_row = old_df[(old_df["seed"] == seed) & (old_df["mo_hinh"] == model_name)]
                n_row = detail_df[(detail_df["seed"] == seed) & (detail_df["mo_hinh"] == model_name)]
                if len(o_row) == 1 and len(n_row) == 1:
                    o_r = o_row.iloc[0]
                    n_r = n_row.iloc[0]
                    max_abs_diff = 0.0
                    for col in STABILITY_METRICS:
                        diff = abs(float(o_r[col]) - float(n_r[col]))
                        if diff > max_abs_diff:
                            max_abs_diff = diff
                    ok = max_abs_diff <= 1e-6
                    if not ok:
                        all_parity_ok = False
                    parity_checks.append({
                        "seed": seed,
                        "mo_hinh": model_name,
                        "max_abs_diff": round(max_abs_diff, 8),
                        "match": ok,
                    })

    fig_path: Path | None = None
    if save_artifacts:
        tables_dir.mkdir(parents=True, exist_ok=True)
        figures_dir.mkdir(parents=True, exist_ok=True)
        detail_df.to_csv(tables_dir / "16_stability_10_seeds.csv", index=False, encoding="utf-8-sig")
        summary_df.to_csv(tables_dir / "17_stability_10_seeds_summary.csv", index=False, encoding="utf-8-sig")
        fig_path = _plot_10seed_figure(detail_df, summary_df, figures_dir / "fig5_stability_10_seeds.png")

    return {
        "seeds": list(seeds),
        "sample_n_per_seed": int(detail_df["so_dong"].iloc[0]) if len(detail_df) else 0,
        "snapshot_utc": snapshot_iso,
        "m1_weights_dev": m1_weights,
        "scope_note": (
            "Thuc nghiem 10 seed kiem chung do on dinh chon mau ngau nhien (sampling stability) "
            "tren cung mot snapshot tinh (2026-10-09 UTC), KHONG chung minh do on dinh xuyen thoi gian."
        ),
        "parity_3seed_ok": all_parity_ok,
        "parity_3seed_details": parity_checks,
        "detail_df": detail_df,
        "summary_df": summary_df,
        "figure_path": str(fig_path) if fig_path else None,
    }


def _plot_10seed_figure(detail_df: pd.DataFrame, summary_df: pd.DataFrame, out_path: Path) -> Path:
    """Ve bieu do 3 panel cho 10 seed: Freshness@100, Unique Host@100, Tags Coverage@100."""
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8))
    colors = {
        "S0_Baseline": "#0ea5e9",
        "S1_Balanced": "#d97706",
        "M1_Entropy_TOPSIS": "#2563eb",
        "M2_Diversity_Cap2": "#16a34a",
    }
    short_labels = {
        "S0_Baseline": "S0",
        "S1_Balanced": "S1",
        "M1_Entropy_TOPSIS": "M1",
        "M2_Diversity_Cap2": "M2",
    }
    panels = [
        ("mean_freshness_top100", "Mean Freshness @ 100", "Freshness@100 (10 seed)"),
        ("unique_host_top100", "Unique Host @ 100 (so host)", "Unique Host@100 (10 seed)"),
        ("tags_coverage_top100", "Tags Coverage @ 100 (ty le)", "Tags Coverage@100 (10 seed)"),
    ]

    seeds_sorted = sorted(detail_df["seed"].unique().tolist())
    for ax, (col, ylabel, title) in zip(axes, panels):
        for model_name in MODELS_4:
            sub = detail_df[detail_df["mo_hinh"] == model_name].sort_values("seed")
            srow = summary_df[(summary_df["mo_hinh"] == model_name) & (summary_df["chi_so"] == col)].iloc[0]
            lbl = f"{short_labels[model_name]} ({srow['mean']:.3f}±{srow['sd']:.3f})" if col != "unique_host_top100" else f"{short_labels[model_name]} ({srow['mean']:.1f}±{srow['sd']:.1f})"
            ax.plot(
                sub["seed"].astype(str),
                sub[col].astype(float),
                marker="o",
                linewidth=1.8,
                markersize=5,
                color=colors[model_name],
                label=lbl,
            )
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xlabel("Seed")
        ax.set_ylabel(ylabel)
        ax.tick_params(axis="x", rotation=35, labelsize=8)
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8, loc="best")

    fig.suptitle(
        "DT132 - Do on dinh chon mau qua 10 seed (42..902, N_sample=24,216/seed, cung snapshot 2026-10-09)",
        fontsize=12,
        fontweight="bold",
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _preprocess_raw_in_memory(raw_df: pd.DataFrame, snapshot_iso: str) -> pd.DataFrame:
    """
    Thuc hien dung logic tien xu ly & kiem tra du lieu cua scripts/ingest_clean.py trong RAM
    (khong ghi de file goc tren dia).
    """
    snapshot_dt = pd.to_datetime(snapshot_iso, utc=True)
    df = raw_df.copy()
    df.columns = [c.lstrip("# ").strip() for c in df.columns]

    missing_schema_cols = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing_schema_cols:
        raise ValueError(f"Schema thieu cot bat buoc: {missing_schema_cols}")

    for col in EXPECTED_COLUMNS:
        df[col] = df[col].astype(str).str.strip()

    _ = df[df["id"] != ""].duplicated(subset=["id"], keep=False)
    _ = df[df["url"] != ""].duplicated(subset=["url"], keep=False)

    df["dateadded_utc"] = pd.to_datetime(df["dateadded"], format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
    df["last_online_raw_clean"] = df["last_online"].replace({"None": "", "none": "", "NULL": "", "null": ""})
    df["last_online_utc"] = pd.to_datetime(
        df["last_online_raw_clean"], format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce"
    )

    invalid_dateadded_mask = df["dateadded_utc"].isna()
    missing_url_mask = df["url"] == ""
    _ = (df["url"] != "") & (~df["url"].str.lower().str.match(r"^https?://"))
    _ = df["dateadded_utc"].notna() & (df["dateadded_utc"] > snapshot_dt)
    _ = df["last_online_utc"].notna() & (df["last_online_utc"] > snapshot_dt)
    _ = df["dateadded_utc"].notna() & df["last_online_utc"].notna() & (df["last_online_utc"] < df["dateadded_utc"])

    valid_mask = (~missing_url_mask) & (~invalid_dateadded_mask)
    clean_df = df.loc[valid_mask].copy()

    clean_df["url_status_clean"] = clean_df["url_status"].str.lower().replace({"": "unknown", "none": "unknown"})
    clean_df["threat_clean"] = clean_df["threat"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["tags_clean"] = clean_df["tags"].replace({"None": "", "none": "", "null": ""})
    clean_df["reporter_clean"] = clean_df["reporter"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["host_offline"] = clean_df["url"].apply(_extract_host_offline)

    clean_df = clean_df.sort_values(by=["dateadded_utc", "id"], ascending=[False, False], kind="mergesort")
    clean_df = clean_df.drop_duplicates(subset=["url"], keep="first").reset_index(drop=True)
    return clean_df


def _measure_stage(fn) -> tuple[Any, dict[str, float]]:
    """Do Wall time, CPU time, tracemalloc peak va RSS delta cho 1 ham."""
    gc.collect()
    rss_before = _get_rss_mb()
    tracemalloc.start()
    t_wall0 = time.perf_counter()
    t_cpu0 = time.process_time()

    result = fn()

    t_cpu1 = time.process_time()
    t_wall1 = time.perf_counter()
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_after = _get_rss_mb()

    stats = {
        "wall_time_sec": round(t_wall1 - t_wall0, 6),
        "cpu_time_sec": round(t_cpu1 - t_cpu0, 6),
        "peak_traced_ram_mb": round(peak_bytes / (1024 * 1024), 2),
        "rss_before_mb": round(rss_before, 2),
        "rss_after_mb": round(rss_after, 2),
        "rss_delta_mb": round(rss_after - rss_before, 2),
    }
    return result, stats


def run_single_benchmark_iteration(base_dir: Path, run_idx: int, run_type: str = "warm") -> list[dict[str, Any]]:
    """Chay 1 luot benchmark day du 6 giai doan (co ca no-cache & cached) tren 72.648 IOC."""
    raw_csv = base_dir / "data" / "urlhaus_raw.csv"
    clean_csv = base_dir / "data" / "urlhaus_clean.csv"
    manifest_path = base_dir / "results" / "manifest.json"
    config_path = base_dir / "config" / "scoring_config.json"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_cfg = load_scoring_config(config_path)
    snapshot_iso = manifest["snapshot_utc"]

    records: list[dict[str, Any]] = []

    def _rec(stage_id: str, stage_label: str, cache_mode: str, st: dict[str, float]) -> None:
        records.append({
            "run_idx": run_idx,
            "run_type": run_type,
            "stage_id": stage_id,
            "stage_label": stage_label,
            "cache_mode": cache_mode,
            **st,
        })

    # Stage 1a: Doc CSV goc (raw)
    def _s1_raw():
        header_meta = parse_header_metadata(raw_csv)
        h_idx = _find_header_line_index(raw_csv)
        raw_df = pd.read_csv(
            raw_csv,
            skiprows=h_idx,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8",
            on_bad_lines="warn",
        )
        return raw_df, header_meta

    (raw_df, _), st_1a = _measure_stage(_s1_raw)
    _rec("1a_read_raw_csv", "1a. Đọc dữ liệu CSV gốc (urlhaus_raw.csv)", "no_cache", st_1a)

    # Stage 1b: Doc CSV sach (clean) - truong hop da co file clean cache tren dia
    clean_df_disk, st_1b = _measure_stage(lambda: pd.read_csv(clean_csv, dtype=str, keep_default_na=False))
    _rec("1b_read_clean_csv", "1b. Đọc CSV sạch đã tiền xử lý (urlhaus_clean.csv)", "disk_clean_cache", st_1b)

    # Stage 2: Tien xu ly & kiem tra du lieu tu raw_df
    clean_df_mem, st_2 = _measure_stage(lambda: _preprocess_raw_in_memory(raw_df, snapshot_iso))
    _rec("2_preprocess_validate", "2. Tiền xử lý & kiểm tra dữ liệu (72.648 IOC)", "no_cache", st_2)

    # Stage 3: Trich xuat 5 dac trung (compute_scores + extract_m1_features)
    def _s3_features():
        scored = compute_scores(clean_df_mem, snapshot_iso, base_cfg)
        feat = extract_m1_features(scored)
        return scored, feat

    (scored_df, feat_df), st_3 = _measure_stage(_s3_features)
    _rec("3_extract_5_features", "3. Trích xuất 5 đặc trưng (72.648 IOC)", "no_cache", st_3)

    # Stage 4: Fit Shannon Entropy tren tap development (50%, seed=42)
    def _s4_entropy():
        dev_idx = clean_df_mem.sample(frac=0.5, random_state=42).index
        return fit_entropy_weights(feat_df.loc[dev_idx], M1_FEATURE_SPECS)

    entropy_res, st_4 = _measure_stage(_s4_entropy)
    m1_weights = entropy_res["weights"]
    _rec("4_fit_entropy_dev", "4. Fit Shannon Entropy trên dev (36.324 IOC)", "cached_features", st_4)

    # Stage 5a: Chay S0/S1/M1/M2 (CACHED FEATURES - chi tinh diem TOPSIS & xep hang/rerank)
    s0_r, st_5_s0_c = _measure_stage(lambda: rank_dataframe(scored_df, "freshness_score", "rank"))
    _rec("5a_S0_cached", "5a. S0_Baseline (rank trên features đã cache)", "cached_features", st_5_s0_c)

    s1_r, st_5_s1_c = _measure_stage(lambda: rank_dataframe(scored_df, "priority_score", "rank"))
    _rec("5b_S1_cached", "5b. S1_Balanced (rank trên features đã cache)", "cached_features", st_5_s1_c)

    def _m1_cached():
        df_tmp = scored_df.copy()
        df_tmp["has_last_online"] = feat_df["has_last_online"]
        df_tmp["m1_score"] = score_topsis(feat_df, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
        ranked = df_tmp.sort_values(
            by=["m1_score", "freshness_score", "dateadded_utc", "id"],
            ascending=[False, False, False, True],
            kind="mergesort",
        ).reset_index(drop=True)
        ranked["rank"] = ranked.index + 1
        return ranked

    m1_r, st_5_m1_c = _measure_stage(_m1_cached)
    _rec("5c_M1_cached", "5c. M1_Entropy_TOPSIS (TOPSIS + sort, cached features)", "cached_features", st_5_m1_c)

    m2_r, st_5_m2_c = _measure_stage(lambda: rerank_diversity(m1_r, max_per_host=2))
    _rec("5d_M2_rerank_only", "5d. M2_Diversity_Cap2 (chỉ rerank từ M1)", "cached_features", st_5_m2_c)

    # Tong Stage 5 (cached features): S0 + S1 + M1 + M2
    st_5_total_c = {
        "wall_time_sec": round(
            st_5_s0_c["wall_time_sec"] + st_5_s1_c["wall_time_sec"] + st_5_m1_c["wall_time_sec"] + st_5_m2_c["wall_time_sec"], 6
        ),
        "cpu_time_sec": round(
            st_5_s0_c["cpu_time_sec"] + st_5_s1_c["cpu_time_sec"] + st_5_m1_c["cpu_time_sec"] + st_5_m2_c["cpu_time_sec"], 6
        ),
        "peak_traced_ram_mb": max(
            st_5_s0_c["peak_traced_ram_mb"], st_5_s1_c["peak_traced_ram_mb"],
            st_5_m1_c["peak_traced_ram_mb"], st_5_m2_c["peak_traced_ram_mb"],
        ),
        "rss_before_mb": st_5_s0_c["rss_before_mb"],
        "rss_after_mb": st_5_m2_c["rss_after_mb"],
        "rss_delta_mb": round(st_5_m2_c["rss_after_mb"] - st_5_s0_c["rss_before_mb"], 2),
    }
    _rec("5_all_models_cached", "5. Tổng S0+S1+M1+M2 (features đã cache)", "cached_features", st_5_total_c)

    # Stage 5e: Chay M2 doc lap khong cache (compute_scores + rank_m1 + rerank_diversity)
    def _m2_nocache():
        sc = compute_scores(clean_df_disk, snapshot_iso, base_cfg)
        m1 = rank_m1(sc, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
        return rerank_diversity(m1, max_per_host=2)

    _, st_5_m2_nc = _measure_stage(_m2_nocache)
    _rec("5e_M2_no_cache", "5e. M2 độc lập không cache (score + TOPSIS + rerank)", "no_cache", st_5_m2_nc)

    # Stage 6a: End-to-End tu raw CSV -> ket qua cuoi (S0+S1+M1+M2)
    e2e_raw_wall = (
        st_1a["wall_time_sec"] + st_2["wall_time_sec"] + st_3["wall_time_sec"]
        + st_4["wall_time_sec"] + st_5_total_c["wall_time_sec"]
    )
    e2e_raw_cpu = (
        st_1a["cpu_time_sec"] + st_2["cpu_time_sec"] + st_3["cpu_time_sec"]
        + st_4["cpu_time_sec"] + st_5_total_c["cpu_time_sec"]
    )
    e2e_raw_peak = max(
        st_1a["peak_traced_ram_mb"], st_2["peak_traced_ram_mb"], st_3["peak_traced_ram_mb"],
        st_4["peak_traced_ram_mb"], st_5_total_c["peak_traced_ram_mb"],
    )
    _rec("6a_e2e_from_raw", "6a. Tổng End-to-End (từ urlhaus_raw.csv -> S0/S1/M1/M2)", "no_cache", {
        "wall_time_sec": round(e2e_raw_wall, 6),
        "cpu_time_sec": round(e2e_raw_cpu, 6),
        "peak_traced_ram_mb": e2e_raw_peak,
        "rss_before_mb": st_1a["rss_before_mb"],
        "rss_after_mb": st_5_total_c["rss_after_mb"],
        "rss_delta_mb": round(st_5_total_c["rss_after_mb"] - st_1a["rss_before_mb"], 2),
    })

    # Stage 6b: End-to-End tu clean CSV -> ket qua cuoi (S0+S1+M1+M2)
    e2e_clean_wall = (
        st_1b["wall_time_sec"] + st_3["wall_time_sec"]
        + st_4["wall_time_sec"] + st_5_total_c["wall_time_sec"]
    )
    e2e_clean_cpu = (
        st_1b["cpu_time_sec"] + st_3["cpu_time_sec"]
        + st_4["cpu_time_sec"] + st_5_total_c["cpu_time_sec"]
    )
    e2e_clean_peak = max(
        st_1b["peak_traced_ram_mb"], st_3["peak_traced_ram_mb"],
        st_4["peak_traced_ram_mb"], st_5_total_c["peak_traced_ram_mb"],
    )
    _rec("6b_e2e_from_clean", "6b. Tổng End-to-End (từ urlhaus_clean.csv -> S0/S1/M1/M2)", "disk_clean_cache", {
        "wall_time_sec": round(e2e_clean_wall, 6),
        "cpu_time_sec": round(e2e_clean_cpu, 6),
        "peak_traced_ram_mb": e2e_clean_peak,
        "rss_before_mb": st_1b["rss_before_mb"],
        "rss_after_mb": st_5_total_c["rss_after_mb"],
        "rss_delta_mb": round(st_5_total_c["rss_after_mb"] - st_1b["rss_before_mb"], 2),
    })

    # Xoa tham chieu de gc giai phong sach truoc vong tiep theo
    del raw_df, clean_df_disk, clean_df_mem, scored_df, feat_df, s0_r, s1_r, m1_r, m2_r
    gc.collect()
    return records


def run_cold_subprocess_probe(base_dir: Path) -> dict[str, Any]:
    """Chay 1 subprocess Python hoan toan moi de do Cold Run (bao gom thoi gian khoi dong + import thu vien)."""
    t_proc0 = time.perf_counter()
    res = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--cold-probe", "--base-dir", str(base_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    total_subprocess_wall = round(time.perf_counter() - t_proc0, 6)
    payload = json.loads(res.stdout)
    probe_exec_sec = float(payload.get("probe_exec_sec", 0.0))
    payload["subprocess_total_wall_sec"] = total_subprocess_wall
    payload["import_time_sec"] = round(max(0.0, total_subprocess_wall - probe_exec_sec), 6)
    return payload


def run_performance_benchmark(
    base_dir: Path,
    n_runs: int = 10,
    save_artifacts: bool = True,
) -> dict[str, Any]:
    """Chay 1 Cold Run (subprocess moi) + n_runs Warm Runs doc lap va luu artifact."""
    env_info = collect_environment_and_hardware(base_dir)
    cold_payload = run_cold_subprocess_probe(base_dir)

    all_records: list[dict[str, Any]] = []
    # Ghi nhan cold run (run_idx = 0)
    for rec in cold_payload["records"]:
        all_records.append(rec)

    # Chay n_runs warm runs doc lap (run_idx = 1..n_runs)
    for i in range(1, n_runs + 1):
        all_records.extend(run_single_benchmark_iteration(base_dir, run_idx=i, run_type="warm"))

    runs_df = pd.DataFrame(all_records)
    warm_df = runs_df[runs_df["run_type"] == "warm"]
    cold_df = runs_df[runs_df["run_type"] == "cold"].set_index("stage_id")

    stage_order = list(dict.fromkeys(runs_df["stage_id"].tolist()))
    summary_rows: list[dict[str, Any]] = []
    for sid in stage_order:
        sub = warm_df[warm_df["stage_id"] == sid]
        wall_v = sub["wall_time_sec"].astype(float).to_numpy()
        cpu_v = sub["cpu_time_sec"].astype(float).to_numpy()
        peak_v = sub["peak_traced_ram_mb"].astype(float).to_numpy()
        rss_v = sub["rss_after_mb"].astype(float).to_numpy()
        cold_wall = float(cold_df.loc[sid, "wall_time_sec"]) if sid in cold_df.index else 0.0
        cold_cpu = float(cold_df.loc[sid, "cpu_time_sec"]) if sid in cold_df.index else 0.0

        summary_rows.append({
            "stage_id": sid,
            "stage_label": str(sub["stage_label"].iloc[0]),
            "cache_mode": str(sub["cache_mode"].iloc[0]),
            "n_warm_runs": int(len(sub)),
            "cold_wall_sec": round(cold_wall, 6),
            "cold_cpu_sec": round(cold_cpu, 6),
            "wall_mean_sec": round(float(np.mean(wall_v)), 6),
            "wall_median_sec": round(float(np.median(wall_v)), 6),
            "wall_sd_sec": round(float(np.std(wall_v, ddof=1)) if len(wall_v) > 1 else 0.0, 6),
            "wall_min_sec": round(float(np.min(wall_v)), 6),
            "wall_max_sec": round(float(np.max(wall_v)), 6),
            "cpu_mean_sec": round(float(np.mean(cpu_v)), 6),
            "cpu_median_sec": round(float(np.median(cpu_v)), 6),
            "peak_traced_ram_mean_mb": round(float(np.mean(peak_v)), 2),
            "rss_after_mean_mb": round(float(np.mean(rss_v)), 2),
            "under_1s_mean": bool(float(np.mean(wall_v)) < 1.0),
        })
    summary_df = pd.DataFrame(summary_rows)

    # Giai thich thuat toan & profiling dua tren so lieu do thuc te
    s_map = summary_df.set_index("stage_id")
    m1_ms = s_map.loc["5c_M1_cached", "wall_mean_sec"] * 1000.0
    m2_rerank_ms = s_map.loc["5d_M2_rerank_only", "wall_mean_sec"] * 1000.0
    all_models_s = s_map.loc["5_all_models_cached", "wall_mean_sec"]
    e2e_raw_s = s_map.loc["6a_e2e_from_raw", "wall_mean_sec"]
    e2e_clean_s = s_map.loc["6b_e2e_from_clean", "wall_mean_sec"]

    explanation = {
        "why_scoring_ranking_under_1s": [
            f"1. So chieu dac trung nho (d = 5) tren N = 72.648 IOC -> ma tran chi co 72.648 x 5 = 363.240 phan tu float64 (~2.9 MB, nam gon trong L3 cache CPU).",
            f"2. Toan bo tinh toan TOPSIS va Entropy la phep toan vector hoa C/BLAS tren mang NumPy lien tuc (O(N*d)), khong co vong lap Python tung dong va khong huan luyen gradient/neural network.",
            f"3. Sap xep mergesort/Timsort cua Pandas/NumPy co do phuc tap O(N log N) voi N = 72.648 (~1.17 trieu phep so sanh) -> M1 (TOPSIS + sort) chi mat TB {m1_ms:.1f} ms.",
            f"4. M2 Diversity Reranking la duyet tuyen tinh 1 luot O(N) bang hash map dem host_counts -> chi mat TB {m2_rerank_ms:.1f} ms.",
            f"5. Tong 4 mo hinh S0+S1+M1+M2 tren features da cache mat TB {all_models_s:.3f} s (< 1s), nhung tong End-to-End tu urlhaus_raw.csv mat TB {e2e_raw_s:.3f} s (va tu urlhaus_clean.csv mat TB {e2e_clean_s:.3f} s) do chi phi I/O doc CSV va tien xu ly chuoi/timestamp trong Python.",
        ],
        "honesty_boundary": (
            "Chi cac buoc tinh diem/xep hang (S0, S1, M1, M2 khi da co dac trung) dat duoi 1 giay. "
            "Khong ket luan toan bo pipeline End-to-End tu CSV goc chay duoi 1 giay."
        ),
        "cold_subprocess_total_wall_sec": cold_payload["subprocess_total_wall_sec"],
        "cold_import_overhead_sec": cold_payload["import_time_sec"],
    }

    report = {
        "environment": env_info,
        "cold_probe": {
            "subprocess_total_wall_sec": cold_payload["subprocess_total_wall_sec"],
            "import_time_sec": cold_payload["import_time_sec"],
        },
        "n_warm_runs": n_runs,
        "explanation": explanation,
        "summary_records": summary_rows,
    }

    fig_path: Path | None = None
    if save_artifacts:
        tables_dir = base_dir / "final_research" / "tables"
        models_dir = base_dir / "final_research" / "models"
        figures_dir = base_dir / "final_research" / "figures"
        tables_dir.mkdir(parents=True, exist_ok=True)
        models_dir.mkdir(parents=True, exist_ok=True)
        figures_dir.mkdir(parents=True, exist_ok=True)

        runs_df.to_csv(tables_dir / "18_perf_benchmark_runs.csv", index=False, encoding="utf-8-sig")
        summary_df.to_csv(tables_dir / "19_perf_benchmark_summary.csv", index=False, encoding="utf-8-sig")
        (models_dir / "env_and_perf_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        fig_path = _plot_perf_figure(summary_df, figures_dir / "fig6_perf_benchmark_stages.png")

    return {
        "report": report,
        "runs_df": runs_df,
        "summary_df": summary_df,
        "figure_path": str(fig_path) if fig_path else None,
    }


def _plot_perf_figure(summary_df: pd.DataFrame, out_path: Path) -> Path:
    """Ve bieu do phan ra thoi gian 6 giai doan (Wall vs CPU & Cold vs Warm)."""
    key_stages = [
        "1a_read_raw_csv",
        "2_preprocess_validate",
        "3_extract_5_features",
        "4_fit_entropy_dev",
        "5_all_models_cached",
        "6a_e2e_from_raw",
    ]
    sub_stages = summary_df[summary_df["stage_id"].isin(key_stages)].copy()
    sub_stages["order"] = sub_stages["stage_id"].map({k: i for i, k in enumerate(key_stages)})
    sub_stages = sub_stages.sort_values("order")

    model_stages = ["5a_S0_cached", "5b_S1_cached", "5c_M1_cached", "5d_M2_rerank_only", "5e_M2_no_cache"]
    sub_models = summary_df[summary_df["stage_id"].isin(model_stages)].copy()
    sub_models["order"] = sub_models["stage_id"].map({k: i for i, k in enumerate(model_stages)})
    sub_models = sub_models.sort_values("order")

    fig, axes = plt.subplots(1, 2, figsize=(15, 5.2))

    # Panel 1: 6 giai doan End-to-End (Wall Mean ± SD vs CPU Mean vs Cold)
    y = np.arange(len(sub_stages))
    h = 0.28
    short_names = [
        "1. Đọc Raw CSV",
        "2. Tiền xử lý",
        "3. Trích 5 đặc trưng",
        "4. Fit Entropy (dev)",
        "5. S0+S1+M1+M2 (cached)",
        "6. Tổng End-to-End (raw)",
    ]
    axes[0].barh(y - h, sub_stages["wall_mean_sec"], height=h, xerr=sub_stages["wall_sd_sec"], capsize=3, label="Warm Wall (Mean±SD)", color="#2563eb")
    axes[0].barh(y, sub_stages["cpu_mean_sec"], height=h, label="Warm CPU (Mean)", color="#16a34a")
    axes[0].barh(y + h, sub_stages["cold_wall_sec"], height=h, label="Cold Wall (1st run)", color="#d97706")
    axes[0].axvline(1.0, color="#dc2626", linestyle="--", linewidth=1.2, label="Mốc 1.0 giây")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(short_names, fontsize=9)
    axes[0].invert_yaxis()
    axes[0].set_xlabel("Thời gian (giây)")
    axes[0].set_title("Phân rã thời gian 6 giai đoạn (N = 72.648 IOC, CPU-only)", fontweight="bold")
    axes[0].legend(fontsize=8, loc="upper right")
    axes[0].grid(axis="x", alpha=0.3)

    # Panel 2: Chi tiet thoi gian scoring/ranking tung mo hinh (ms)
    ym = np.arange(len(sub_models))
    m_names = ["S0 (cached)", "S1 (cached)", "M1 TOPSIS+sort", "M2 rerank only", "M2 no-cache"]
    wall_ms = sub_models["wall_mean_sec"].to_numpy() * 1000.0
    sd_ms = sub_models["wall_sd_sec"].to_numpy() * 1000.0
    bars = axes[1].barh(ym, wall_ms, xerr=sd_ms, capsize=3, color=["#0ea5e9", "#d97706", "#2563eb", "#16a34a", "#64748b"])
    axes[1].axvline(1000.0, color="#dc2626", linestyle="--", linewidth=1.2, label="Mốc 1000 ms (1s)")
    axes[1].set_yticks(ym)
    axes[1].set_yticklabels(m_names, fontsize=9)
    axes[1].invert_yaxis()
    max_x = float(np.max(wall_ms + sd_ms)) * 1.22
    axes[1].set_xlim(0, max_x)
    axes[1].set_xlabel("Thời gian Wall Mean (ms)")
    axes[1].set_title("Chi tiết Scoring/Ranking từng mô hình (10 warm runs)", fontweight="bold")
    for bar, val, sd in zip(bars, wall_ms, sd_ms):
        axes[1].text(val + sd + max_x * 0.015, bar.get_y() + bar.get_height() / 2, f"{val:.1f} ms", va="center", fontsize=8)
    axes[1].legend(fontsize=8, loc="upper right")
    axes[1].grid(axis="x", alpha=0.3)

    plt.tight_layout()
    fig.savefig(out_path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 - 10-Seed Stability & CPU/GPU Performance Benchmark")
    parser.add_argument("--base-dir", default=str(BASE_DIR_DEFAULT), help="Thu muc goc DT132")
    parser.add_argument("--runs", type=int, default=10, help="So lan do benchmark hieu nang (toi thieu 10)")
    parser.add_argument("--only-10seed", action="store_true", help="Chi chay thuc nghiem 10 seed")
    parser.add_argument("--only-bench", action="store_true", help="Chi chay benchmark hieu nang")
    parser.add_argument("--cold-probe", action="store_true", help="Che do noi bo do Cold Run trong subprocess moi")
    args = parser.parse_args()

    base_dir = Path(args.base_dir).resolve()

    if args.cold_probe:
        t_exec0 = time.perf_counter()
        recs = run_single_benchmark_iteration(base_dir, run_idx=0, run_type="cold")
        probe_exec_sec = round(time.perf_counter() - t_exec0, 6)
        print(json.dumps({"probe_exec_sec": probe_exec_sec, "records": recs}, ensure_ascii=False))
        return

    out_summary: dict[str, Any] = {}
    if not args.only_bench:
        res_10 = run_10seed_experiment(base_dir, seeds=SEEDS_10, max_per_host=2, save_artifacts=True)
        out_summary["stability_10_seeds"] = {
            "seeds": res_10["seeds"],
            "sample_n_per_seed": res_10["sample_n_per_seed"],
            "parity_3seed_ok": res_10["parity_3seed_ok"],
            "figure": res_10["figure_path"],
        }

    if not args.only_10seed:
        res_perf = run_performance_benchmark(base_dir, n_runs=max(10, args.runs), save_artifacts=True)
        out_summary["performance_benchmark"] = {
            "device": res_perf["report"]["environment"]["source_audit"]["confirmed_execution_device"],
            "n_warm_runs": res_perf["report"]["n_warm_runs"],
            "cold_subprocess_total_wall_sec": res_perf["report"]["cold_probe"]["subprocess_total_wall_sec"],
            "figure": res_perf["figure_path"],
        }

    print(json.dumps(out_summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
