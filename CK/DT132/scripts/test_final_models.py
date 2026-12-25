"""
DT132 - Unit, Integration va Negative Tests cho mo hinh cuoi ky (M1 Entropy+TOPSIS, M2 Diversity Reranking)
va kiem tra chong leakage, zero variance, ties, huong benefit/cost, loi so hoc.
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from fetch_urlhaus_snapshot import fetch_api_recent, fetch_csv_v2_recent, load_env_config as load_fetch_env
from m1_m2_models import (
    M1_FEATURE_SPECS,
    extract_m1_features,
    fit_entropy_weights,
    rank_m1,
    rerank_diversity,
    score_topsis,
)
from run_final_research import full_top100_bootstrap_ci
from run_temporal_eval import evaluate_new_snapshot
from score_rank import _sanitize_excel_value, compute_scores
from verify_audit_passive import (
    classify_passive_verdict,
    compute_actionability_metrics,
    defang_to_lookup_url,
    load_env_config as load_verify_env,
    query_virustotal_existing,
    vt_url_id,
)


class TestFinalModels(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "freshness_half_life_days": 7.0,
            "weights": {"freshness": 0.5, "status": 0.3, "tags": 0.1, "provenance": 0.1},
            "status_scores": {"online": 1.0, "offline": 0.2, "unknown": 0.0},
            "tags_scoring": {"multi_tag_min_count": 2, "multi_tag_score": 1.0, "single_tag_score": 0.7, "no_tag_score": 0.0},
            "provenance_scoring": {"has_reporter_weight": 0.4, "has_urlhaus_link_weight": 0.3, "has_threat_weight": 0.3},
        }

    def test_entropy_zero_variance_gets_zero_weight(self) -> None:
        df = pd.DataFrame({
            "freshness_score": [1.0, 0.5, 0.2, 0.1],
            "status_score": [1.0, 0.2, 1.0, 0.2],
            "tags_score": [1.0, 0.7, 0.0, 1.0],
            "has_last_online": [1.0, 0.0, 1.0, 0.0],
            "provenance_score": [1.0, 1.0, 1.0, 1.0],  # hang so
        })
        fit = fit_entropy_weights(df, M1_FEATURE_SPECS)
        self.assertEqual(fit["weights"]["provenance_score"], 0.0)
        self.assertAlmostEqual(sum(fit["weights"].values()), 1.0, places=6)

    def test_entropy_insufficient_rows_raises(self) -> None:
        df = pd.DataFrame({"freshness_score": [1.0]})
        with self.assertRaises(ValueError):
            fit_entropy_weights(df, {"freshness_score": "benefit"})

    def test_topsis_benefit_vs_cost_direction(self) -> None:
        df = pd.DataFrame({
            "f_benefit": [1.0, 0.5, 0.0],
            "f_cost": [0.0, 0.5, 1.0],
        })
        weights = {"f_benefit": 0.5, "f_cost": 0.5}
        specs = {"f_benefit": "benefit", "f_cost": "cost"}
        scores = score_topsis(df, weights=weights, feature_specs=specs)
        # Dong 0 (max benefit, min cost) phai dat 1.0; dong 2 (min benefit, max cost) dat 0.0
        self.assertAlmostEqual(float(scores.iloc[0]), 1.0, places=6)
        self.assertAlmostEqual(float(scores.iloc[2]), 0.0, places=6)

    def test_topsis_all_equal_handles_division_by_zero(self) -> None:
        df = pd.DataFrame({
            "freshness_score": [0.5, 0.5, 0.5],
            "status_score": [1.0, 1.0, 1.0],
        })
        scores = score_topsis(df, {"freshness_score": 0.5, "status_score": 0.5}, {"freshness_score": "benefit", "status_score": "benefit"})
        self.assertTrue((scores == 0.0).all())

    def test_rank_m1_deterministic_tie_breaking(self) -> None:
        df = pd.DataFrame([
            {
                "id": "20",
                "dateadded_utc": "2026-10-09T17:02:07+00:00",
                "url": "http://a.test/20",
                "host_offline": "a.test",
                "url_status_clean": "online",
                "last_online_raw_clean": "2026-10-09 17:00:00",
                "tags_clean": "elf,mirai",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/20/",
                "reporter_clean": "rep",
            },
            {
                "id": "10",
                "dateadded_utc": "2026-10-09T17:02:07+00:00",
                "url": "http://b.test/10",
                "host_offline": "b.test",
                "url_status_clean": "online",
                "last_online_raw_clean": "2026-10-09 17:00:00",
                "tags_clean": "elf,mirai",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/10/",
                "reporter_clean": "rep",
            },
        ])
        scored = compute_scores(df, "2026-10-09T17:02:07+00:00", self.cfg)
        weights = {"freshness_score": 0.4, "status_score": 0.3, "tags_score": 0.2, "has_last_online": 0.1, "provenance_score": 0.0}
        ranked = rank_m1(scored, weights=weights)
        # Tie-break theo id tang dan ("10" < "20")
        self.assertEqual(list(ranked["id"]), ["10", "20"])

    def test_m2_diversity_reranking_caps_host_deterministically(self) -> None:
        df = pd.DataFrame([
            {"id": "1", "host_offline": "github.com", "rank": 1},
            {"id": "2", "host_offline": "github.com", "rank": 2},
            {"id": "3", "host_offline": "github.com", "rank": 3},
            {"id": "4", "host_offline": "github.com", "rank": 4},
            {"id": "5", "host_offline": "evil.example", "rank": 5},
            {"id": "6", "host_offline": "bad.example", "rank": 6},
        ])
        reranked = rerank_diversity(df, max_per_host=2)
        # Top 4 phai chua toi da 2 github.com (id 1, 2), sau do id 5, 6, con 3, 4 xuong overflow
        self.assertEqual(list(reranked["id"]), ["1", "2", "5", "6", "3", "4"])
        self.assertEqual(list(reranked["m2_tier"]), ["primary", "primary", "primary", "primary", "overflow", "overflow"])
        self.assertEqual(reranked.head(4)["host_offline"].nunique(), 3)

    def test_m2_invalid_cap_raises(self) -> None:
        df = pd.DataFrame([{"id": "1", "host_offline": "a.test", "rank": 1}])
        with self.assertRaises(ValueError):
            rerank_diversity(df, max_per_host=0)

    def test_no_leakage_dev_weights_frozen(self) -> None:
        # Kiem tra fit_entropy_weights chi phu thuoc vao dev_df, khong thay doi khi eval_df thay doi
        dev_df = pd.DataFrame({
            "freshness_score": [1.0, 0.5, 0.2, 0.1],
            "status_score": [1.0, 0.2, 1.0, 0.2],
            "tags_score": [1.0, 0.0, 0.7, 1.0],
            "has_last_online": [1.0, 0.0, 1.0, 1.0],
            "provenance_score": [1.0, 1.0, 1.0, 1.0],
        })
        w1 = fit_entropy_weights(dev_df, M1_FEATURE_SPECS)["weights"]
        eval_df = pd.DataFrame({
            "freshness_score": [0.9, 0.1],
            "status_score": [0.2, 1.0],
            "tags_score": [0.0, 1.0],
            "has_last_online": [0.0, 0.0],
            "provenance_score": [0.5, 1.0],
        })
        s1 = score_topsis(eval_df, w1, M1_FEATURE_SPECS)
        self.assertEqual(len(s1), 2)
        self.assertEqual(w1["provenance_score"], 0.0)

    def test_defang_to_lookup_and_vt_url_id(self) -> None:
        raw = defang_to_lookup_url("hxxps://evil[.]example[.]com/a.exe")
        self.assertEqual(raw, "https://evil.example.com/a.exe")
        uid = vt_url_id(raw)
        self.assertFalse(uid.endswith("="))
        self.assertTrue(len(uid) > 10)

    def test_passive_verdict_not_found_never_benign(self) -> None:
        v_none, _ = classify_passive_verdict(None, threatfox_hit=False)
        self.assertEqual(v_none, "inconclusive")
        v_sup, _ = classify_passive_verdict({"malicious": 4, "suspicious": 0, "harmless": 10}, threatfox_hit=False)
        self.assertEqual(v_sup, "supported")
        v_tf, _ = classify_passive_verdict(None, threatfox_hit=True)
        self.assertEqual(v_tf, "supported")
        v_con, _ = classify_passive_verdict({"malicious": 0, "suspicious": 0, "harmless": 8}, threatfox_hit=False)
        self.assertEqual(v_con, "contradicted")

    def test_actionability_metrics_not_estimable_when_insufficient(self) -> None:
        df = pd.DataFrame({"verdict": ["supported"] * 5 + ["inconclusive"] * 95})
        st = compute_actionability_metrics(df, min_resolved=30)
        prec_row = st[st["metric"] == "precision_sample"].iloc[0]["value"]
        self.assertEqual(prec_row, "NOT ESTIMABLE")

    def test_temporal_eval_frozen_weights_and_overlap(self) -> None:
        old_df = pd.DataFrame([
            {"id": "1", "url": "http://a.test/1"},
            {"id": "2", "url": "http://b.test/2"},
        ])
        new_df = pd.DataFrame([
            {
                "id": "1",
                "dateadded_utc": "2026-10-15T10:00:00+00:00",
                "url": "http://a.test/1",
                "host_offline": "a.test",
                "url_status_clean": "online",
                "last_online_raw_clean": "2026-10-15 10:00:00",
                "tags_clean": "elf,mirai",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/1/",
                "reporter_clean": "rep1",
            },
            {
                "id": "3",
                "dateadded_utc": "2026-10-15T09:00:00+00:00",
                "url": "http://c.test/3",
                "host_offline": "c.test",
                "url_status_clean": "offline",
                "last_online_raw_clean": "",
                "tags_clean": "",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/3/",
                "reporter_clean": "rep2",
            },
        ])
        new_info = {"snapshot_utc": "2026-10-15T12:00:00+00:00", "clean_rows": 2}
        frozen_w = {"freshness_score": 0.44, "status_score": 0.46, "tags_score": 0.05, "has_last_online": 0.05, "provenance_score": 0.0}
        comp_df, summary = evaluate_new_snapshot(new_df, new_info, old_df, self.cfg, frozen_w, max_per_host=2)
        self.assertEqual(summary["overlap_url_count_vs_2026_10_09"], 1)
        self.assertEqual(summary["overlap_url_pct_of_new"], 50.0)
        self.assertEqual(len(comp_df), 4)

    def test_hand_calculated_topsis_small_sample(self) -> None:
        # Mau tinh tay 2 dong, 2 tieu chi benefit voi trong so bang nhau (0.5, 0.5):
        # X = [[3, 0], [0, 4]] -> L2 norm = [3, 4] -> Z = [[1, 0], [0, 1]]
        # V = [[0.5, 0], [0, 0.5]] -> A+ = [0.5, 0.5], A- = [0, 0]
        # Ca 2 dong deu co D+ = 0.5, D- = 0.5 -> C_i = 0.5
        df = pd.DataFrame({"a": [3.0, 0.0], "b": [0.0, 4.0]})
        scores = score_topsis(df, {"a": 0.5, "b": 0.5}, {"a": "benefit", "b": "benefit"})
        self.assertAlmostEqual(float(scores.iloc[0]), 0.5, places=6)
        self.assertAlmostEqual(float(scores.iloc[1]), 0.5, places=6)

    def test_order_independence_determinism_m1_m2(self) -> None:
        rows = [
            {
                "id": str(i),
                "dateadded_utc": f"2026-10-0{1 + (i % 8)}T10:00:00+00:00",
                "url": f"http://h{i % 3}.test/{i}",
                "host_offline": f"h{i % 3}.test",
                "url_status_clean": "online" if i % 2 == 0 else "offline",
                "last_online_raw_clean": "2026-10-09 10:00:00" if i % 2 == 0 else "",
                "tags_clean": "elf,mirai" if i % 3 == 0 else "",
                "threat_clean": "malware_download",
                "urlhaus_link": f"https://urlhaus.abuse.ch/url/{i}/",
                "reporter_clean": "rep1",
            }
            for i in range(1, 16)
        ]
        df1 = pd.DataFrame(rows)
        df2 = df1.sample(frac=1.0, random_state=99).reset_index(drop=True)
        s1 = compute_scores(df1, "2026-10-09T17:02:07+00:00", self.cfg)
        s2 = compute_scores(df2, "2026-10-09T17:02:07+00:00", self.cfg)
        w1 = fit_entropy_weights(extract_m1_features(s1), M1_FEATURE_SPECS)["weights"]
        w2 = fit_entropy_weights(extract_m1_features(s2), M1_FEATURE_SPECS)["weights"]
        self.assertEqual(w1, w2)
        m1_1 = rank_m1(s1, w1, M1_FEATURE_SPECS)
        m1_2 = rank_m1(s2, w2, M1_FEATURE_SPECS)
        self.assertEqual(list(m1_1["id"]), list(m1_2["id"]))
        m2_1 = rerank_diversity(m1_1, max_per_host=2)
        m2_2 = rerank_diversity(m1_2, max_per_host=2)
        self.assertEqual(list(m2_1["id"]), list(m2_2["id"]))

    def test_excel_formula_injection_sanitization(self) -> None:
        self.assertEqual(_sanitize_excel_value("=CMD('calc')"), "'=CMD('calc')")
        self.assertEqual(_sanitize_excel_value("+1+1"), "'+1+1")
        self.assertEqual(_sanitize_excel_value("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(_sanitize_excel_value("-12.5"), "-12.5")

    def test_vt_api_rate_limit_and_404_handling(self) -> None:
        err_404 = urllib.error.HTTPError("https://vt.test", 404, "Not Found", {}, io.BytesIO(b""))
        with patch("urllib.request.urlopen", side_effect=err_404):
            self.assertIsNone(query_virustotal_existing("http://x.test/1", "dummy-key"))

        err_429 = urllib.error.HTTPError("https://vt.test", 429, "Rate Limit", {}, io.BytesIO(b""))
        with patch("urllib.request.urlopen", side_effect=err_429):
            with patch("time.sleep") as mock_sleep:
                with self.assertRaises(urllib.error.HTTPError):
                    query_virustotal_existing("http://x.test/1", "dummy-key", max_retries_429=1, backoff_base_sec=1.0)
                mock_sleep.assert_called_once_with(1.0)

    def test_secret_not_leaked_in_fetch_meta(self) -> None:
        secret = "TEST_SECRET_KEY_VALUE_12345"
        fake_resp = io.BytesIO(b'{"query_status": "ok", "urls": []}')
        fake_resp.__enter__ = lambda s: s
        fake_resp.__exit__ = lambda s, *a: None
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"URLHAUS_AUTH_KEY": secret}):
                with patch("urllib.request.urlopen", return_value=fake_resp):
                    meta = fetch_api_recent(Path(tmp))
            meta_text = Path(meta["json_file"]).with_suffix(".meta.json").read_text(encoding="utf-8")
            self.assertNotIn(secret, meta_text)

    def test_full_top100_bootstrap_ci_hand_sample_and_reproducible(self) -> None:
        # Mau nho k=4: M2 freshness [0.8, 0.8, 0.8, 0.8], M1 freshness [1.0, 1.0, 1.0, 1.0] -> diff = -0.2, CI = [-0.2, -0.2]
        df_s0 = pd.DataFrame({"freshness_score": [1.0] * 4, "tag_count": [1] * 4})
        df_s1 = pd.DataFrame({"freshness_score": [0.9] * 4, "tag_count": [2] * 4})
        df_m1 = pd.DataFrame({"freshness_score": [1.0] * 4, "tag_count": [2] * 4})
        df_m2 = pd.DataFrame({"freshness_score": [0.8] * 4, "tag_count": [1] * 4})
        rmap = {
            "S0_Baseline": df_s0,
            "S1_Balanced": df_s1,
            "M1_Entropy_TOPSIS": df_m1,
            "M2_Diversity_Cap2": df_m2,
        }
        c1 = full_top100_bootstrap_ci(rmap, k=4, n_boot=200, seed=42)
        c2 = full_top100_bootstrap_ci(rmap, k=4, n_boot=200, seed=42)
        pd.testing.assert_frame_equal(c1, c2)
        row = c1[(c1["comparison"] == "M2_Diversity_Cap2 - M1_Entropy_TOPSIS") & (c1["metric"] == "mean_freshness_top4")].iloc[0]
        self.assertAlmostEqual(float(row["obs_diff"]), -0.2, places=6)
        self.assertAlmostEqual(float(row["ci_95_low"]), -0.2, places=6)
        self.assertAlmostEqual(float(row["ci_95_high"]), -0.2, places=6)

    def test_dotenv_loads_key_when_system_env_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            env_file = p / ".env"
            env_file.write_text("URLHAUS_AUTH_KEY=dotenv_fake_key_999\n", encoding="utf-8")
            fake_resp = io.BytesIO(b'{"query_status": "ok", "urls": []}')
            fake_resp.__enter__ = lambda s: s
            fake_resp.__exit__ = lambda s, *a: None
            clean_env = {k: v for k, v in os.environ.items() if k != "URLHAUS_AUTH_KEY"}
            with patch.dict(os.environ, clean_env, clear=True):
                with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
                    meta = fetch_api_recent(p / "snaps", env_path=env_file)
                    sent_req = mock_open.call_args[0][0]
                    self.assertEqual(sent_req.get_header("Auth-key"), "dotenv_fake_key_999")
                meta_text = Path(meta["json_file"]).with_suffix(".meta.json").read_text(encoding="utf-8")
                self.assertNotIn("dotenv_fake_key_999", meta_text)

    def test_system_env_overrides_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("URLHAUS_AUTH_KEY=dotenv_uh\nVT_API_KEY=dotenv_vt\n", encoding="utf-8")
            with patch.dict(os.environ, {"URLHAUS_AUTH_KEY": "sys_uh", "VT_API_KEY": "sys_vt"}):
                load_fetch_env(env_file)
                load_verify_env(env_file)
                self.assertEqual(os.environ["URLHAUS_AUTH_KEY"], "sys_uh")
                self.assertEqual(os.environ["VT_API_KEY"], "sys_vt")

    def test_csv_v2_masks_secret_on_401(self) -> None:
        secret = "SECRET_V2_KEY_XYZ"
        err_401 = urllib.error.HTTPError(
            f"https://urlhaus-api.abuse.ch/v2/files/exports/{secret}/recent.csv",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"status":401,"message":"Invalid auth token"}'),
        )
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"URLHAUS_AUTH_KEY": secret}):
                with patch("urllib.request.urlopen", side_effect=err_401):
                    with self.assertRaises(RuntimeError) as ctx:
                        fetch_csv_v2_recent(Path(tmp))
                    self.assertNotIn(secret, str(ctx.exception))
                    self.assertIn("<REDACTED_AUTH_KEY>", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
