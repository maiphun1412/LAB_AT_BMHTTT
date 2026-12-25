"""
DT132 - Kiem thu toan tap (72.648 IOC), doi chieu artifact, sandbox isolation va bao mat cho IOC Quality Lab.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DEMO_DIR = BASE_DIR / "final_research" / "demo"
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from lab_backend import IOCLabEngine, MAX_FIELD_LEN, MAX_UPLOAD_BYTES


class TestIOCQualityLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = IOCLabEngine(BASE_DIR)
        cls.bundle = cls.engine.ensure_standard_loaded()

    def test_standard_cache_counts_and_performance(self) -> None:
        self.assertEqual(self.bundle["total_rows"], 72648)
        self.assertEqual(self.bundle["unique_hosts"], 18340)
        self.assertEqual(self.bundle["anomaly_rows"], 959)
        self.assertLess(self.bundle["build_sec"], 3.0)
        self.assertLess(self.bundle["peak_ram_mb"], 200.0)

    def test_exact_match_with_benchmark_artifacts(self) -> None:
        bench = pd.read_csv(BASE_DIR / "final_research" / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")

        m1_100 = self.bundle["m1_r"].head(100)
        self.assertAlmostEqual(float(m1_100["freshness_score"].mean()), float(bench.loc["M1_Entropy_TOPSIS", "mean_freshness_top100"]), places=6)
        self.assertEqual(int(m1_100["host_offline"].nunique()), int(bench.loc["M1_Entropy_TOPSIS", "unique_host_top100"]))

        m2_res = self.engine.recompute_m2(top_k=100, max_per_host=2)
        self.assertEqual(m2_res["metrics"]["m2_unique_hosts"], int(bench.loc["M2_Diversity_Cap2", "unique_host_top100"]))
        self.assertAlmostEqual(m2_res["metrics"]["m2_mean_freshness"], float(bench.loc["M2_Diversity_Cap2", "mean_freshness_top100"]), places=6)
        self.assertAlmostEqual(m2_res["metrics"]["m2_tags_cov"], float(bench.loc["M2_Diversity_Cap2", "tags_coverage_top100"]), places=4)
        self.assertEqual(m2_res["dropped_count"], 66)

    def test_evidence_counts_and_not_checked(self) -> None:
        df = self.bundle["master"]
        vc = df["evidence_verdict"].value_counts().to_dict()
        self.assertEqual(vc.get("supported"), 92)
        self.assertEqual(vc.get("inconclusive"), 8)
        self.assertEqual(vc.get("NOT_CHECKED"), 72548)

    def test_query_pagination_and_anomaly_filter(self) -> None:
        res = self.engine.query_iocs(anomaly_only=True, page=1, page_size=25)
        self.assertEqual(res["total_matched"], 959)
        self.assertEqual(len(res["items"]), 25)
        for item in res["items"]:
            self.assertNotIn("http://", item["url_defanged"])

    def test_analyzer_any_ioc_math(self) -> None:
        a = self.engine.analyze_ioc("3947060")
        self.assertEqual(a["ranks"]["S0"], 1)
        self.assertEqual(a["ranks"]["M1"], 128)
        self.assertEqual(a["ranks"]["M2"], 54)
        self.assertEqual(len(a["m1_breakdown"]), 5)

    def test_sandbox_rejects_missing_snapshot_utc(self) -> None:
        csv_no_snap = (
            "id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
            "1,2026-10-10 00:00:00,http://evil.test/a,online,,malware_download,elf,https://urlhaus.abuse.ch/url/1/,rep\n"
        ).encode("utf-8")
        with self.assertRaises(ValueError):
            self.engine.import_sandbox_csv(csv_no_snap, snapshot_utc_input="")

    def test_sandbox_isolation_and_limits(self) -> None:
        valid_csv = (
            "# Last updated: 2026-10-15 12:00:00 (UTC)\n"
            "# id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
            "1,2026-10-15 11:00:00,http://a.test/1,online,2026-10-15 11:00:00,malware_download,elf,https://urlhaus.abuse.ch/url/1/,r1\n"
            "2,2026-10-14 11:00:00,http://b.test/2,offline,,malware_download,,https://urlhaus.abuse.ch/url/2/,r2\n"
            "3,2026-10-13 11:00:00,http://c.test/3,online,,malware_download,mirai,https://urlhaus.abuse.ch/url/3/,r3\n"
            "4,2026-10-12 11:00:00,http://d.test/4,offline,,malware_download,exe,https://urlhaus.abuse.ch/url/4/,r4\n"
        ).encode("utf-8")
        sb = self.engine.import_sandbox_csv(valid_csv, refit_entropy=True)
        self.assertTrue(sb["is_sandbox"])
        self.assertEqual(sb["total_rows"], 4)
        self.assertEqual(sb["weights_mode"], "SANDBOX_REFIT_ENTROPY_50PCT")

        # Quay ve standard phai giu nguyen 72.648 IOC
        std = self.engine.switch_to_standard()
        self.assertFalse(std["is_sandbox"])
        self.assertEqual(std["total_rows"], 72648)

        # Tu choi file > MAX_UPLOAD_BYTES va field > MAX_FIELD_LEN
        with self.assertRaises(ValueError):
            self.engine.import_sandbox_csv(b"x" * (MAX_UPLOAD_BYTES + 1), snapshot_utc_input="2026-10-15T12:00:00Z")
        long_val = "a" * (MAX_FIELD_LEN + 5)
        bad_len_csv = (
            "id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
            f"1,2026-10-15 11:00:00,http://a.test/{long_val},online,,malware_download,,https://urlhaus.abuse.ch/url/1/,r1\n"
        ).encode("utf-8")
        with self.assertRaises(ValueError):
            self.engine.import_sandbox_csv(bad_len_csv, snapshot_utc_input="2026-10-15T12:00:00Z")

    def test_export_safe_csv_sanitizes_formulas_and_defangs(self) -> None:
        csv_txt = self.engine.export_safe_csv(model="M2", top_k=10)
        self.assertIn("hxxp", csv_txt)
        self.assertNotIn("http://", csv_txt)

        # Kiem tra formula injection tren sandbox
        evil_csv = (
            "# Last updated: 2026-10-15 12:00:00 (UTC)\n"
            "id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
            "101,2026-10-15 11:00:00,http://evil.test/a,online,,malware_download,=cmd|'/C calc'!A0,https://urlhaus.abuse.ch/url/101/,+rep\n"
            "102,2026-10-15 10:00:00,http://evil.test/b,online,,malware_download,@SUM(1+1),https://urlhaus.abuse.ch/url/102/,-rep\n"
        ).encode("utf-8")
        try:
            self.engine.import_sandbox_csv(evil_csv)
            out = self.engine.export_safe_csv(model="M2", top_k=10)
            self.assertIn("'=cmd", out)
            self.assertIn("'+rep", out)
            self.assertIn("'@SUM", out)
            self.assertIn("'-rep", out)
            self.assertNotIn("http://", out)
        finally:
            self.engine.switch_to_standard()

    def test_per_ioc_rank_exact_match_with_artifacts(self) -> None:
        master = self.bundle["master"]
        by_id = master.set_index(master["id"].astype(str))

        top20 = pd.read_csv(BASE_DIR / "final_research" / "tables" / "09_top20_comparison.csv")
        model_col = {
            "S0_Baseline": "rank_S0",
            "S1_Balanced": "rank_S1",
            "M1_Entropy_TOPSIS": "rank_M1",
            "M2_Diversity_Cap2": "rank_M2",
        }
        for _, r in top20.iterrows():
            col = model_col.get(str(r["mo_hinh"]))
            if col:
                self.assertEqual(int(by_id.loc[str(r["id"]), col]), int(r["rank"]))

        contra = pd.read_csv(BASE_DIR / "final_research" / "tables" / "12_rank_shift_contradictions.csv")
        for _, r in contra.iterrows():
            iid = str(r["id"])
            for col in ("rank_S0", "rank_S1", "rank_M1", "rank_M2"):
                self.assertEqual(int(by_id.loc[iid, col]), int(r[col]))

        notags = pd.read_csv(BASE_DIR / "final_research" / "tables" / "13_m2_top100_notags_and_dropped_m1.csv")
        for _, r in notags.iterrows():
            iid = str(r["id"])
            self.assertEqual(int(by_id.loc[iid, "rank_M1"]), int(r["rank_M1"]))
            self.assertEqual(int(by_id.loc[iid, "rank_M2"]), int(r["rank_M2"]))

    def test_sandbox_malformed_duplicates_and_immutability(self) -> None:
        before_top = self.bundle["master"].head(10)[["id", "m1_score", "rank_S0", "rank_M1", "rank_M2"]].copy()
        try:
            # Thieu cot bat buoc
            bad_cols = b"id,url\n1,http://a.test/1\n"
            with self.assertRaises(ValueError):
                self.engine.import_sandbox_csv(bad_cols, snapshot_utc_input="2026-10-15T12:00:00Z")

            # File rong / chi co header
            empty_rows = b"id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
            with self.assertRaises(ValueError):
                self.engine.import_sandbox_csv(empty_rows, snapshot_utc_input="2026-10-15T12:00:00Z")

            # Du lieu trung lap + thieu tags/last_online
            dup_csv = (
                "# Last updated: 2026-10-15 12:00:00 (UTC)\n"
                "id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"
                "1,2026-10-15 11:00:00,http://dup.test/1,online,,malware_download,,https://urlhaus.abuse.ch/url/1/,r1\n"
                "1,2026-10-15 11:00:00,http://dup.test/1,online,,malware_download,,https://urlhaus.abuse.ch/url/1/,r1\n"
                "2,2026-10-14 10:00:00,http://dup.test/2,offline,,malware_download,elf,https://urlhaus.abuse.ch/url/2/,\n"
            ).encode("utf-8")
            sb = self.engine.import_sandbox_csv(dup_csv)
            self.assertTrue(sb["is_sandbox"])
            self.assertGreaterEqual(sb["total_rows"], 2)
        finally:
            std = self.engine.switch_to_standard()

        self.assertFalse(std["is_sandbox"])
        self.assertEqual(std["total_rows"], 72648)
        self.assertEqual(std["unique_hosts"], 18340)
        self.assertEqual(std["anomaly_rows"], 959)
        after_top = self.engine.get_active_bundle()["master"].head(10)[["id", "m1_score", "rank_S0", "rank_M1", "rank_M2"]]
        pd.testing.assert_frame_equal(before_top, after_top)

    def test_check_ioc_exact_match_url_ip_domain(self) -> None:
        sample_url = str(self.bundle["master"].iloc[0]["url"])
        res_url = self.engine.lookup_ioc(sample_url)
        self.assertEqual(res_url["status"], "FOUND")
        self.assertEqual(res_url["input_type"], "url")
        self.assertEqual(res_url["id"], str(self.bundle["master"].iloc[0]["id"]))

        # Defanged URL lookup
        defanged_q = sample_url.replace("http://", "hxxp://").replace("https://", "hxxps://").replace(".", "[.]")
        res_def = self.engine.lookup_ioc(defanged_q)
        self.assertEqual(res_def["status"], "FOUND")
        self.assertEqual(res_def["id"], res_url["id"])

        # Exact IP lookup
        res_ip = self.engine.lookup_ioc("42.232.238.114")
        self.assertEqual(res_ip["status"], "FOUND")
        self.assertEqual(res_ip["input_type"], "ip")
        self.assertEqual(res_ip["evidence"]["verdict"], "inconclusive")

        # Exact domain lookup (ca defanged)
        res_dom = self.engine.lookup_ioc("github[.]com")
        self.assertEqual(res_dom["status"], "FOUND")
        self.assertEqual(res_dom["input_type"], "domain")
        self.assertGreater(res_dom["host_match_count"], 100)

    def test_check_ioc_not_found_and_sandbox_evaluate(self) -> None:
        nf = self.engine.lookup_ioc("https://never-seen-domain-dt132.example/payload.bin")
        self.assertEqual(nf["status"], "NOT_FOUND")
        self.assertEqual(nf["total_searched"], 72648)

        # Thieu metadata -> INSUFFICIENT_DATA, khong tu tao diem hay timestamp
        insuff = self.engine.evaluate_new_ioc_sandbox(
            ioc_input="never-seen-domain-dt132.example",
            dateadded="",
            url_status="online",
            snapshot_utc="",
        )
        self.assertEqual(insuff["status"], "INSUFFICIENT_DATA")
        self.assertIn("dateadded", insuff["missing_fields"])
        self.assertIn("snapshot_utc", insuff["missing_fields"])
        self.assertNotIn("scores", insuff)

        # Du metadata hop le -> danh gia thu Sandbox, evidence van la NOT_CHECKED
        ev = self.engine.evaluate_new_ioc_sandbox(
            ioc_input="https://never-seen-domain-dt132.example/payload.bin",
            dateadded="2026-10-09 12:00:00",
            url_status="online",
            tags="elf",
            last_online="2026-10-09 13:00:00",
            snapshot_utc="2026-10-09T17:02:07Z",
        )
        self.assertEqual(ev["status"], "SANDBOX_EVALUATED")
        self.assertEqual(ev["evidence"]["verdict"], "NOT_CHECKED")
        self.assertGreater(ev["scores"]["freshness_s0"], 0.9)
        self.assertGreater(ev["scores"]["topsis_m1"], 0.0)

    def test_check_ioc_xss_invalid_and_snapshot_immutability(self) -> None:
        before_top = self.bundle["master"].head(10)[["id", "m1_score", "rank_S0", "rank_M1", "rank_M2"]].copy()
        for bad in (
            "",
            "<script>alert(1)</script>",
            "javascript:alert(1)",
            "http://bad.test/a b",
            "a" * (MAX_FIELD_LEN + 10),
        ):
            with self.assertRaises(ValueError):
                self.engine.lookup_ioc(bad)

        self.engine.evaluate_new_ioc_sandbox(
            ioc_input="http://sandbox-new.test/bin",
            dateadded="2026-10-09 12:00:00",
            url_status="offline",
            snapshot_utc="2026-10-09T17:02:07Z",
        )
        b_now = self.engine.get_active_bundle()
        self.assertFalse(b_now["is_sandbox"])
        self.assertEqual(b_now["total_rows"], 72648)
        after_top = b_now["master"].head(10)[["id", "m1_score", "rank_S0", "rank_M1", "rank_M2"]]
        pd.testing.assert_frame_equal(before_top, after_top)

    def test_cli_steps_and_safe_export(self) -> None:
        import contextlib
        import io
        import json
        import shutil
        import demo_cli  # type: ignore

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            demo_cli.step_1_view_data(self.engine)
            demo_cli.step_3_analyze_ioc(self.engine, "3947060")
            demo_cli.step_3_analyze_ioc(self.engine, "github.com")
            demo_cli.step_3_analyze_ioc(self.engine, "https://not-exist-cli-dt132.example/a")
            demo_cli.step_4_compare_m1_m2(self.engine, top_k=50, cap=2)
            demo_cli.step_5_evidence_and_results()

        txt = buf.getvalue()
        self.assertIn("72,648", txt)
        self.assertIn("#3947060", txt)
        self.assertIn("2581 IOC cùng host", txt)
        self.assertIn("NOT_FOUND", txt)
        self.assertIn("92", txt)

        tmp_out = BASE_DIR / "final_research" / "demo" / "cli_output_test_tmp"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                saved = demo_cli.step_6_export_results(
                    self.engine, fmt="both", model="M2", top_k=10, out_dir=tmp_out
                )
            self.assertEqual(len(saved), 2)
            csv_data = saved[0].read_text(encoding="utf-8-sig")
            self.assertIn("hxxp", csv_data)
            self.assertNotIn("http://", csv_data)
            js_data = json.loads(saved[1].read_text(encoding="utf-8"))
            self.assertEqual(js_data["model"], "M2")
            self.assertEqual(js_data["m2_summary"]["m2_unique_hosts"], 8)
        finally:
            if tmp_out.exists():
                shutil.rmtree(tmp_out, ignore_errors=True)

    def test_cli_presentation_mode(self) -> None:
        import contextlib
        import io
        import re
        from unittest.mock import patch
        import demo_cli  # type: ignore

        clean_path = BASE_DIR / "data" / "urlhaus_clean.csv"
        stat_before = (clean_path.stat().st_mtime_ns, clean_path.stat().st_size)

        buf = io.StringIO()
        demo_cli._FORCE_COLOR = False
        with contextlib.redirect_stdout(buf):
            demo_cli.step_0_presentation(self.engine, interactive=False)
        txt = buf.getvalue()
        for k in range(1, 9):
            self.assertIn(f"GIAI ĐOẠN {k}/8", txt)
        for token in ("72,648", "36,324", "959", "92 supported", "[KHỚP 100%]"):
            self.assertIn(token, txt)

        stat_after = (clean_path.stat().st_mtime_ns, clean_path.stat().st_size)
        self.assertEqual(stat_before, stat_after)

        buf_nav = io.StringIO()
        with patch("builtins.input", side_effect=["", "b", "s", "q"]):
            with contextlib.redirect_stdout(buf_nav):
                demo_cli.step_0_presentation(self.engine, interactive=True)
        seen = re.findall(r"GIAI ĐOẠN (\d)/8", buf_nav.getvalue())
        self.assertEqual(seen, ["1", "2", "1", "3"])

    def test_interactive_research_cli_workflows(self) -> None:
        import contextlib
        import io
        from unittest.mock import patch
        import demo_cli  # type: ignore

        demo_cli._FORCE_COLOR = False
        sess = demo_cli.ResearchSession()
        bench_csv = BASE_DIR / "final_research" / "tables" / "03_benchmark_s0_to_m2.csv"
        bench_before = bench_csv.read_bytes()

        # 1. Invalid inputs handled cleanly without crash
        with patch("builtins.input", side_effect=["abc", "-1", "9999", "50"]):
            with contextlib.redirect_stdout(io.StringIO()):
                val = demo_cli._prompt_int("Top-K", 100, 1, 1000)
        self.assertEqual(val, 50)

        # 2. Continuous IOC switching + host multi-match selection + INSUFFICIENT_DATA for missing metadata
        buf_lookup = io.StringIO()
        with patch(
            "builtins.input",
            side_effect=[
                "3947060",
                "github.com",
                "2",
                "http://missing-meta-test.invalid/bin",
                "y",
                "",  # missing dateadded
                "online",
                "",
                "",
                "",  # missing snapshot_utc
                "m",
            ],
        ):
            with contextlib.redirect_stdout(buf_lookup):
                demo_cli.menu_5_lookup_ioc(self.engine, sess)
        txt_lookup = buf_lookup.getvalue()
        self.assertIn("Khớp IOC ID", txt_lookup)
        self.assertIn("HOST MATCH", txt_lookup)
        self.assertIn("INSUFFICIENT_DATA", txt_lookup)

        # 3. Sandbox recompute with half_life=3, Top-K=50, cap=1 + reset to standard
        buf_exp = io.StringIO()
        with patch("builtins.input", side_effect=["1", "50", "1", "3", "3", "m"]):
            with contextlib.redirect_stdout(buf_exp):
                demo_cli.menu_6_sandbox_experiments(self.engine, sess)
        txt_exp = buf_exp.getvalue()
        self.assertIn("SANDBOX (K=50, cap=1, hl=3d)", txt_exp)
        self.assertIn("CHUẨN (K=100, cap=2, hl=7d)", txt_exp)
        self.assertFalse(sess.is_sandbox)
        self.assertEqual(sess.half_life_days, 7.0)
        self.assertEqual(sess.top_k, 100)
        self.assertEqual(sess.max_per_host, 2)

        # 4. Feature extraction continuous loop + Entropy dev fit + Charts selector + Repro check
        buf_other = io.StringIO()
        with patch("builtins.input", side_effect=["3947060", "3947061", "m"]):
            with contextlib.redirect_stdout(buf_other):
                demo_cli.menu_2_feature_extract(self.engine, sess)
        with patch("builtins.input", side_effect=["1", "n", "m"]):
            with contextlib.redirect_stdout(buf_other):
                demo_cli.menu_3_entropy_weights(self.engine, sess)
        with patch("builtins.input", side_effect=["5", "m"]):
            with contextlib.redirect_stdout(buf_other):
                demo_cli.menu_7_charts_and_audit()
        with patch("builtins.input", side_effect=["1", "m"]):
            with contextlib.redirect_stdout(buf_other):
                demo_cli.menu_9_repro_and_tests(self.engine)

        txt_other = buf_other.getvalue()
        self.assertIn("freshness_score", txt_other)
        self.assertIn("KHÔNG phải supervised ML training", txt_other)
        self.assertIn("92 supported", txt_other)
        self.assertIn("KHỚP", txt_other)

        # Standard benchmark file must remain byte-for-byte immutable
        self.assertEqual(bench_before, bench_csv.read_bytes())

    def test_10seed_stability_and_perf_benchmark_artifacts_and_cli(self) -> None:
        import contextlib
        import io
        import json
        from unittest.mock import patch
        import demo_cli  # type: ignore

        tables_dir = BASE_DIR / "final_research" / "tables"
        figs_dir = BASE_DIR / "final_research" / "figures"
        models_dir = BASE_DIR / "final_research" / "models"

        f_10_detail = tables_dir / "16_stability_10_seeds.csv"
        f_10_sum = tables_dir / "17_stability_10_seeds_summary.csv"
        f_perf_runs = tables_dir / "18_perf_benchmark_runs.csv"
        f_perf_sum = tables_dir / "19_perf_benchmark_summary.csv"
        f_env_rep = models_dir / "env_and_perf_report.json"
        f_fig5 = figs_dir / "fig5_stability_10_seeds.png"
        f_fig6 = figs_dir / "fig6_perf_benchmark_stages.png"

        for p in (f_10_detail, f_10_sum, f_perf_runs, f_perf_sum, f_env_rep, f_fig5, f_fig6):
            self.assertTrue(p.exists(), f"Thieu artifact bat buoc: {p}")

        # 1. Kiem tra 10 seed (42..902) x 4 mo hinh = 40 dong & doi chieu 3 seed goc
        d10 = pd.read_csv(f_10_detail)
        s10 = pd.read_csv(f_10_sum)
        self.assertEqual(sorted(d10["seed"].unique().tolist()), [42, 102, 202, 302, 402, 502, 602, 702, 802, 902])
        self.assertEqual(len(d10), 40)
        self.assertTrue({"mean", "sd", "min", "max"}.issubset(set(s10.columns)))

        d3_old = pd.read_csv(tables_dir / "04_stability_3_seeds.csv")
        for seed in (42, 102, 202):
            for mod in ("S0_Baseline", "S1_Balanced", "M1_Entropy_TOPSIS", "M2_Diversity_Cap2"):
                r_old = d3_old[(d3_old["seed"] == seed) & (d3_old["mo_hinh"] == mod)].iloc[0]
                r_new = d10[(d10["seed"] == seed) & (d10["mo_hinh"] == mod)].iloc[0]
                for col in ("mean_freshness_top100", "unique_host_top100", "tags_coverage_top100", "spearman_rho_vs_s0"):
                    self.assertAlmostEqual(float(r_old[col]), float(r_new[col]), places=6)

        # 2. Kiem tra CPU/GPU report & 10 warm runs + 1 cold run benchmark
        rep = json.loads(f_env_rep.read_text(encoding="utf-8"))
        self.assertEqual(rep["environment"]["source_audit"]["confirmed_execution_device"], "CPU-only")
        self.assertEqual(rep["environment"]["source_audit"]["gpu_api_references_found"], 0)
        self.assertGreaterEqual(rep["n_warm_runs"], 10)

        p_runs = pd.read_csv(f_perf_runs)
        p_sum = pd.read_csv(f_perf_sum).set_index("stage_id")
        self.assertEqual(int((p_runs["run_type"] == "cold").sum()) > 0, True)
        self.assertGreaterEqual(int(p_runs[p_runs["run_type"] == "warm"]["run_idx"].nunique()), 10)
        for sid in ("1a_read_raw_csv", "2_preprocess_validate", "3_extract_5_features", "4_fit_entropy_dev", "5_all_models_cached", "6a_e2e_from_raw"):
            self.assertIn(sid, p_sum.index)
        self.assertLess(float(p_sum.loc["5_all_models_cached", "wall_mean_sec"]), 1.0)
        self.assertGreater(float(p_sum.loc["6a_e2e_from_raw", "wall_mean_sec"]), 1.0)

        # 3. Kiem tra menu_10_stability_and_benchmark trong CLI khong loi va khong sua 3-seed goc
        old_3seed_bytes = (tables_dir / "04_stability_3_seeds.csv").read_bytes()
        demo_cli._FORCE_COLOR = False
        buf = io.StringIO()
        with patch("builtins.input", side_effect=["1", "3", "m"]):
            with contextlib.redirect_stdout(buf):
                demo_cli.menu_10_stability_and_benchmark()
        out_txt = buf.getvalue()
        self.assertIn("THỰC NGHIỆM ỔN ĐỊNH 10 SEED", out_txt)
        self.assertIn("CPU-only", out_txt)
        self.assertEqual(old_3seed_bytes, (tables_dir / "04_stability_3_seeds.csv").read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
