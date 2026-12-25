"""
DT132 - Script kiem tra nhanh truoc buoi bao ve (Demo Readiness Check).
Kiem tra: du lieu, code, thu vien, 36 tests, ket qua benchmark, bieu do PNG va tai lieu demo.
Chay tu thu muc CK/DT132:
    python final_research/demo/demo_check.py
"""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def main() -> None:
    print(f"[DT132 Demo Check] Workspace: {BASE_DIR}")
    required_files = [
        "data/urlhaus_clean.csv",
        "data/urlhaus_raw.csv",
        "config/scoring_config.json",
        "results/manifest.json",
        "scripts/score_rank.py",
        "scripts/m1_m2_models.py",
        "scripts/run_final_research.py",
        "scripts/verify_audit_passive.py",
        "scripts/test_dt132.py",
        "scripts/test_final_models.py",
        "scripts/test_demo_lab.py",
        "final_research/demo/lab_backend.py",
        "final_research/demo/demo_cli.py",
        "final_research/data/data_manifest.json",
        "final_research/models/model_config.json",
        "final_research/tables/benchmark_summary.xlsx",
        "final_research/tables/03_benchmark_s0_to_m2.csv",
        "final_research/tables/11_age_bucket_analysis.csv",
        "final_research/tables/12_rank_shift_contradictions.csv",
        "final_research/figures/fig1_eda_age_and_status.png",
        "final_research/figures/fig2_entropy_weights_and_ablation.png",
        "final_research/figures/fig3_tradeoff_host_vs_freshness.png",
        "final_research/figures/fig4_sensitivity_halflife_and_stability.png",
        "final_research/audit/stratified_audit_100_ioc.csv",
        "final_research/audit/ground_truth_status.csv",
        "final_research/demo/DEMO_GUIDE_VI.md",
        "final_research/reproducibility_report.md",
    ]
    missing = [f for f in required_files if not (BASE_DIR / f).exists()]
    if missing:
        print(f"[FAIL] Thieu file bat buoc: {missing}")
        raise SystemExit(1)
    print(f"[PASS] Tat ca {len(required_files)} file/artifact cot loi deu ton tai.")

    for pkg in ("pandas", "numpy", "openpyxl", "scipy", "matplotlib"):
        importlib.import_module(pkg)
    print("[PASS] Tat ca 5 thu vien (pandas, numpy, openpyxl, scipy, matplotlib) san sang.")

    for test_script in ("scripts/test_dt132.py", "scripts/test_final_models.py", "scripts/test_demo_lab.py"):
        res = subprocess.run([sys.executable, "-B", str(BASE_DIR / test_script)], capture_output=True, text=True)
        if res.returncode != 0:
            print(f"[FAIL] {test_script}:\n{res.stderr}")
            raise SystemExit(1)
        print(f"[PASS] {test_script}")

    print("[READY] He thong san sang cho buoi demo offline!")


if __name__ == "__main__":
    main()
