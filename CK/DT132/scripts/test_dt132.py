"""
DT132 - Unit & Negative Tests cho cac truong hop du lieu loi, khong gop host,
ham suy giam mu Freshness va kiem tra cau hinh trong so.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from audit_sample_100 import defang_url, select_audit_sample_100
from ingest_clean import ingest_and_clean
from prepare_manual_audit_20 import select_purposive_20
from run_experiments import build_controlled_snapshot_samples
from score_rank import compute_scores, load_scoring_config


class TestDT132Pipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "freshness_half_life_days": 7.0,
            "weights": {"freshness": 0.5, "status": 0.3, "tags": 0.1, "provenance": 0.1},
            "status_scores": {"online": 1.0, "offline": 0.2, "unknown": 0.0},
            "tags_scoring": {"multi_tag_min_count": 2, "multi_tag_score": 1.0, "single_tag_score": 0.7, "no_tag_score": 0.0},
            "provenance_scoring": {"has_reporter_weight": 0.4, "has_urlhaus_link_weight": 0.3, "has_threat_weight": 0.3},
        }

    def test_keep_full_urls_same_host_and_detect_anomalies(self) -> None:
        sample_csv = "\n".join([
            "# abuse.ch URLhaus Database Dump (CSV)",
            "# Last updated: 2026-10-09 17:02:07 (UTC)",
            "# id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter",
            '"101","2026-10-09 17:02:07","http://1.2.3.4:8080/a.bin","online","2026-10-09 17:02:07","malware_download","elf,mirai","https://urlhaus.abuse.ch/url/101/","rep1"',
            '"102","2026-10-09 17:02:07","http://1.2.3.4:8080/b.bin","online","2026-10-09 17:02:07","malware_download","elf","https://urlhaus.abuse.ch/url/102/","rep1"',
            '"103","2026-10-09 17:02:07","http://1.2.3.4:8080/b.bin","offline","2026-10-09 17:02:07","malware_download","None","https://urlhaus.abuse.ch/url/103/","rep1"',
            '"104","bad-timestamp","","online","2026-10-10 00:00:00","malware_download","None","https://urlhaus.abuse.ch/url/104/","rep2"',
            '"105","2026-10-09 10:00:00","http://5.6.7.8/c.exe","online","2026-10-09 09:00:00","malware_download","None","https://urlhaus.abuse.ch/url/105/","rep2"',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            raw = p / "raw.csv"
            raw.write_text(sample_csv, encoding="utf-8")
            manifest = ingest_and_clean(
                raw_csv_path=raw,
                clean_csv_path=p / "clean.csv",
                stats_csv_path=p / "stats.csv",
                anomalies_csv_path=p / "anomalies.csv",
                manifest_json_path=p / "manifest.json",
            )
            clean_df = pd.read_csv(p / "clean.csv", dtype=str)
            # Khong gop cung host: /a.bin, /b.bin (khu trung 102/103) va /c.exe -> con 3 dong sach
            self.assertEqual(len(clean_df), 3)
            self.assertEqual(manifest["counts"]["dropped_invalid_rows"], 1)
            self.assertEqual(manifest["timestamp_anomalies"]["invalid_dateadded"], 1)
            self.assertEqual(manifest["timestamp_anomalies"]["last_online_before_dateadded"], 1)

    def test_missing_schema_column_raises(self) -> None:
        bad_csv = "# id,dateadded,url\n1,2026-10-09 00:00:00,http://1.1.1.1/x\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            raw = p / "bad.csv"
            raw.write_text(bad_csv, encoding="utf-8")
            with self.assertRaises(ValueError):
                ingest_and_clean(
                    raw_csv_path=raw,
                    clean_csv_path=p / "clean.csv",
                    stats_csv_path=p / "stats.csv",
                    anomalies_csv_path=p / "anomalies.csv",
                    manifest_json_path=p / "manifest.json",
                    snapshot_override="2026-10-09T17:02:07+00:00",
                )

    def test_freshness_exponential_decay(self) -> None:
        df = pd.DataFrame([
            {
                "id": "1",
                "dateadded_utc": "2026-10-09T17:02:07+00:00",
                "url": "http://a.test/1",
                "url_status_clean": "online",
                "tags_clean": "mirai,elf",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/1/",
                "reporter_clean": "rep",
            },
            {
                "id": "2",
                "dateadded_utc": "2026-10-02T17:02:07+00:00",
                "url": "http://a.test/2",
                "url_status_clean": "offline",
                "tags_clean": "",
                "threat_clean": "malware_download",
                "urlhaus_link": "https://urlhaus.abuse.ch/url/2/",
                "reporter_clean": "rep",
            },
        ])
        res = compute_scores(df, "2026-10-09T17:02:07+00:00", self.cfg)
        self.assertAlmostEqual(float(res.loc[0, "freshness_score"]), 1.0, places=5)
        self.assertAlmostEqual(float(res.loc[1, "freshness_score"]), 0.5, places=5)

    def test_invalid_weights_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cfg.json"
            bad_cfg = {**self.cfg, "weights": {"freshness": 0.9, "status": 0.3, "tags": 0.1, "provenance": 0.1}}
            p.write_text(json.dumps(bad_cfg), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_scoring_config(p)

    def test_controlled_snapshot_samples_reproducible_and_single_cutoff(self) -> None:
        rows = [
            {"id": str(i), "dateadded_utc": f"2026-10-0{i} 10:00:00+00:00", "url": f"http://x.test/{i}"}
            for i in range(1, 10)
        ]
        df = pd.DataFrame(rows)
        snap = "2026-10-09T17:02:07+00:00"
        s1 = build_controlled_snapshot_samples(df, snap, seeds=(42, 102, 202), sample_fraction=1 / 3)
        s2 = build_controlled_snapshot_samples(df, snap, seeds=(42, 102, 202), sample_fraction=1 / 3)
        self.assertEqual(len(s1), 3)
        for a, b in zip(s1, s2):
            self.assertEqual(a["cutoff_utc"], snap)
            self.assertEqual(a["sample_n"], 3)
            self.assertEqual(list(a["df"]["id"]), list(b["df"]["id"]))

    def test_defang_url_and_reproducible_audit_selection(self) -> None:
        self.assertEqual(defang_url("http://1.2.3.4:8080/a.bin"), "hxxp://1[.]2[.]3[.]4:8080/a.bin")
        self.assertEqual(defang_url("https://evil.example.com/p.exe"), "hxxps://evil[.]example[.]com/p.exe")
        rows = []
        for i in range(1, 121):
            rows.append({
                "id": str(i),
                "url": f"http://host{i % 10}.test/{i}",
                "host_offline": f"host{i % 10}.test",
                "dateadded_utc": "2026-10-09T10:00:00+00:00",
                "last_online_utc": "2026-10-09T10:00:00+00:00",
                "url_status_clean": "online" if i % 2 == 0 else "offline",
                "tags_clean": "elf,mirai" if i % 3 == 0 else "",
                "threat_clean": "malware_download",
                "urlhaus_link": f"https://urlhaus.abuse.ch/url/{i}/",
                "reporter_clean": "rep1",
                "tag_count": 2 if i % 3 == 0 else 0,
                "status_score": 1.0 if i % 2 == 0 else 0.2,
                "tags_score": 1.0 if i % 3 == 0 else 0.0,
                "provenance_score": 1.0,
                "freshness_score": round(1.0 - i * 0.005, 6),
                "priority_score": round(1.0 - ((121 - i) * 0.005 if i % 2 == 0 else i * 0.005), 6),
                "rank": i,
            })
        df_base = pd.DataFrame(rows)
        df_s1 = df_base.sort_values(by=["priority_score", "id"], ascending=[False, True]).reset_index(drop=True)
        df_s1["rank"] = df_s1.index + 1
        scored_map = {
            "S0_Baseline": df_base,
            "S1_Balanced": df_s1,
            "S2_FreshnessHeavy": df_s1,
            "S3_MetadataHeavy": df_s1,
        }
        a1 = select_audit_sample_100(scored_map, seed=42, total_target=100)
        a2 = select_audit_sample_100(scored_map, seed=42, total_target=100)
        self.assertEqual(len(a1), 100)
        self.assertEqual(a1["id"].nunique(), 100)
        self.assertEqual(list(a1["id"]), list(a2["id"]))

    def test_select_purposive_20_unique_groups(self) -> None:
        rows = []
        for i in range(1, 41):
            rows.append({
                "id": str(i),
                "url_defanged": f"hxxp://h{i}[.]test/p",
                "host_offline": f"h{i}.test",
                "score_S0": 1.0 - i * 0.01,
                "score_S1": 1.0 - (41 - i) * 0.01,
                "score_S2": 0.8,
                "score_S3": 0.7,
                "rank_S0": i,
                "rank_S1": 41 - i,
                "rank_S2": i,
                "rank_S3": i,
                "abs_rank_shift_S0_S1": abs((41 - i) - i),
                "tags_urlhaus": "" if i % 3 == 0 else "elf,mirai",
                "status_urlhaus_snapshot": "offline" if i % 2 == 0 else "online",
            })
        p20 = select_purposive_20(pd.DataFrame(rows))
        self.assertEqual(len(p20), 20)
        self.assertEqual(p20["id"].nunique(), 20)
        self.assertEqual(
            set(p20["nhom_mau"].unique()),
            {"Top_S0", "Top_S1", "ThayDoiHangManh", "Thieu_Tags", "Offline"},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
