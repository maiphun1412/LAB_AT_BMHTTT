"""
DT132 - Danh gia mau 100 IOC (Audit Offline, khong thay doi S0-S3 hoac pipeline hien co):
1. Chon mau 100 IOC tai lap tu snapshot 2026-10-09:
   - Top 20 cua S0_Baseline
   - Top 20 cua S1_Balanced (khong trung da chon)
   - 20 IOC thay doi hang manh nhat |rank_S1 - rank_S0| (khong trung da chon)
   - Phan con lai lay ngau nhien khong trung voi seed=42 de du 100 IOC.
2. Vo hieu hoa URL (defang) de hien thi an toan.
3. Phan biet ro metadata URLhaus voi nguon xac minh doc lap; khong tu bia nhan/ground truth.
4. Khong tinh false-positive rate khi chua co bang chung xac minh doc lap (ghi ro ty le chua xac minh).
5. Phan tich loi, nhom metadata thieu, host dung chung va thay doi thu hang lon; xuat CSV + Excel.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from run_experiments import SCENARIOS, rank_dataframe
from score_rank import _save_dataframes_as_xlsx, compute_scores, load_scoring_config


def defang_url(url: str) -> str:
    """Vo hieu hoa URL (hxxp/hxxps va [.] trong host) de tranh click nham khi audit."""
    s = str(url or "").strip()
    if not s:
        return ""
    s = re.sub(r"^https://", "hxxps://", s, flags=re.IGNORECASE)
    s = re.sub(r"^http://", "hxxp://", s, flags=re.IGNORECASE)
    # Tach scheme + host + phan duoi de chi defang dau cham trong host
    m = re.match(r"^(hxxps?://)([^/?#]+)(.*)$", s, flags=re.IGNORECASE)
    if m:
        scheme, host, rest = m.group(1), m.group(2), m.group(3)
        host_defanged = host.replace(".", "[.]")
        return f"{scheme}{host_defanged}{rest}"
    return s.replace(".", "[.]")


def select_audit_sample_100(
    scored_map: dict[str, pd.DataFrame],
    seed: int = 42,
    total_target: int = 100,
) -> pd.DataFrame:
    """
    Chon mau 100 IOC tai lap:
    - Top 20 S0
    - Top 20 S1 (bo sung nhung ID chua co)
    - 20 IOC co |rank_S1 - rank_S0| lon nhat (bo sung nhung ID chua co)
    - Phan con lai lay ngau nhien khong trung voi random_state=seed.
    """
    s0 = scored_map["S0_Baseline"][["id", "rank", "freshness_score"]].rename(
        columns={"rank": "rank_S0", "freshness_score": "score_S0"}
    )
    s1 = scored_map["S1_Balanced"][
        [
            "id",
            "url",
            "host_offline",
            "dateadded_utc",
            "last_online_utc",
            "url_status_clean",
            "tags_clean",
            "threat_clean",
            "urlhaus_link",
            "reporter_clean",
            "tag_count",
            "status_score",
            "tags_score",
            "provenance_score",
            "rank",
            "priority_score",
        ]
    ].rename(columns={"rank": "rank_S1", "priority_score": "score_S1"})
    s2 = scored_map["S2_FreshnessHeavy"][["id", "rank", "priority_score"]].rename(
        columns={"rank": "rank_S2", "priority_score": "score_S2"}
    )
    s3 = scored_map["S3_MetadataHeavy"][["id", "rank", "priority_score"]].rename(
        columns={"rank": "rank_S3", "priority_score": "score_S3"}
    )

    merged = s1.merge(s0, on="id").merge(s2, on="id").merge(s3, on="id")
    merged["abs_rank_shift_S0_S1"] = (merged["rank_S1"] - merged["rank_S0"]).abs()
    merged["max_rank_shift_S0_S3"] = merged[["rank_S0", "rank_S1", "rank_S2", "rank_S3"]].max(axis=1) - merged[
        ["rank_S0", "rank_S1", "rank_S2", "rank_S3"]
    ].min(axis=1)

    selected_records: list[tuple[str, str]] = []
    seen_ids: set[str] = set()

    # 1. Top 20 S0
    top20_s0 = merged.sort_values(by=["rank_S0", "id"], ascending=[True, True]).head(20)
    for cid in top20_s0["id"]:
        if cid not in seen_ids:
            seen_ids.add(cid)
            selected_records.append((cid, "Top20_S0"))

    # 2. Top 20 S1 (lay du 20 IOC moi chua trung, hoac ghi nhan thuoc Top20_S1)
    top20_s1_pool = merged[~merged["id"].isin(seen_ids)].sort_values(by=["rank_S1", "id"], ascending=[True, True]).head(20)
    for cid in top20_s1_pool["id"]:
        seen_ids.add(cid)
        selected_records.append((cid, "Top20_S1_BoSung"))

    # 3. 20 IOC thay doi hang manh nhat |rank_S1 - rank_S0|
    shift_pool = (
        merged[~merged["id"].isin(seen_ids)]
        .sort_values(by=["abs_rank_shift_S0_S1", "max_rank_shift_S0_S3", "id"], ascending=[False, False, True])
        .head(20)
    )
    for cid in shift_pool["id"]:
        seen_ids.add(cid)
        selected_records.append((cid, "Top20_ThayDoiHangManh"))

    # 4. Phan con lai lay ngau nhien khong trung voi seed=42
    remaining_needed = max(0, total_target - len(selected_records))
    if remaining_needed > 0:
        rand_pool = (
            merged[~merged["id"].isin(seen_ids)]
            .sort_values(by=["id"], ascending=[True])
            .sample(n=remaining_needed, replace=False, random_state=seed)
        )
        for cid in rand_pool["id"]:
            seen_ids.add(cid)
            selected_records.append((cid, f"Random_Seed{seed}"))

    sel_df = pd.DataFrame(selected_records, columns=["id", "nguon_chon_mau"])
    sample_df = sel_df.merge(merged, on="id", how="left")

    # Bo sung co ghi chu giao nhau giua Top 20 S0 & Top 20 S1 de minh bach
    top20_s0_ids = set(merged.nsmallest(20, "rank_S0")["id"])
    top20_s1_ids = set(merged.nsmallest(20, "rank_S1")["id"])

    def _describe_membership(row: pd.Series) -> str:
        tags_m = []
        if row["id"] in top20_s0_ids:
            tags_m.append("Top20_S0")
        if row["id"] in top20_s1_ids:
            tags_m.append("Top20_S1")
        if row["nguon_chon_mau"] == "Top20_ThayDoiHangManh":
            tags_m.append("Top20_ThayDoiHangManh")
        if row["nguon_chon_mau"].startswith("Random_"):
            tags_m.append(row["nguon_chon_mau"])
        return "; ".join(tags_m)

    sample_df["chi_tiet_nguon_chon"] = sample_df.apply(_describe_membership, axis=1)
    return sample_df


def build_audit_outputs(base_dir: Path, seed: int = 42) -> dict:
    clean_csv = base_dir / "data" / "urlhaus_clean.csv"
    manifest_path = base_dir / "results" / "manifest.json"
    config_path = base_dir / "config" / "scoring_config.json"
    results_dir = base_dir / "results"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_cfg = load_scoring_config(config_path)
    clean_df = pd.read_csv(clean_csv, dtype=str, keep_default_na=False)
    snapshot_iso = manifest["snapshot_utc"]

    scored_map: dict[str, pd.DataFrame] = {}
    for sc_name, weights in SCENARIOS.items():
        cfg = {**base_cfg, "weights": weights}
        sc = compute_scores(clean_df, snapshot_iso, cfg)
        col = "freshness_score" if sc_name == "S0_Baseline" else "priority_score"
        scored_map[sc_name] = rank_dataframe(sc, score_col=col, rank_col="rank")

    sample_df = select_audit_sample_100(scored_map, seed=seed, total_target=100)

    # Bang audit chinh (khong tu bia nhan / ground truth)
    audit_df = pd.DataFrame({
        "id": sample_df["id"],
        "nguon_chon_mau": sample_df["nguon_chon_mau"],
        "chi_tiet_nguon_chon": sample_df["chi_tiet_nguon_chon"],
        "url_defanged": sample_df["url"].apply(defang_url),
        "host_offline": sample_df["host_offline"],
        "score_S0": sample_df["score_S0"],
        "score_S1": sample_df["score_S1"],
        "score_S2": sample_df["score_S2"],
        "score_S3": sample_df["score_S3"],
        "rank_S0": sample_df["rank_S0"],
        "rank_S1": sample_df["rank_S1"],
        "rank_S2": sample_df["rank_S2"],
        "rank_S3": sample_df["rank_S3"],
        "abs_rank_shift_S0_S1": sample_df["abs_rank_shift_S0_S1"],
        "tags_urlhaus": sample_df["tags_clean"],
        "status_urlhaus_snapshot": sample_df["url_status_clean"],
        "reporter_urlhaus": sample_df["reporter_clean"],
        "threat_urlhaus": sample_df["threat_clean"],
        "bang_chung_metadata_offline": sample_df.apply(
            lambda r: (
                f"URLhaus snapshot 2026-10-09: status={r['url_status_clean']}, "
                f"tags={'(trong)' if not r['tags_clean'] else r['tags_clean']}, "
                f"reporter={r['reporter_clean'] or '(trong)'}, "
                f"dateadded={r['dateadded_utc']}. Chua co bang chung xac minh doc lap."
            ),
            axis=1,
        ),
        "nguon_xac_minh_doc_lap": "Chua co (chi moi co metadata URLhaus; can tra cuu thu dong doc lap)",
        "thoi_diem_xac_minh": "Chua xac minh",
        "ket_luan": "Chua xac minh (Pending Independent Verification)",
        "muc_do_tin_cay": "Chua xac dinh (khong dung metadata URLhaus lam ground truth)",
    })

    # Bang phan tich loi, nhom metadata thieu, host dung chung va thay doi thu hang lon
    lo_dt = pd.to_datetime(sample_df["last_online_utc"], utc=True, errors="coerce")
    snap_dt = pd.to_datetime(snapshot_iso, utc=True)

    host_counts = sample_df["host_offline"].value_counts()
    shared_hosts = set(host_counts[host_counts >= 2].index)

    analysis_rows = [
        {
            "nhom_phan_tich": "Thieu_Metadata",
            "chi_tieu": "Khong co tags (tags_clean rong)",
            "so_luong_trong_100": int((sample_df["tags_clean"] == "").sum()),
            "ty_le_phan_tram": round(float((sample_df["tags_clean"] == "").mean() * 100), 2),
            "ghi_chu": "Mat diem tags_score trong S1-S3, gay tut hang manh du moi (freshness cao).",
        },
        {
            "nhom_phan_tich": "Thieu_Metadata",
            "chi_tieu": "Thieu reporter (reporter_clean rong/unknown)",
            "so_luong_trong_100": int(sample_df["reporter_clean"].isin(["", "unknown", "None"]).sum()),
            "ty_le_phan_tram": round(float(sample_df["reporter_clean"].isin(["", "unknown", "None"]).mean() * 100), 2),
            "ghi_chu": "Anh huong thanh phan provenance_score.",
        },
        {
            "nhom_phan_tich": "Thieu_Metadata",
            "chi_tieu": "last_online_utc rong/khong hop le",
            "so_luong_trong_100": int(lo_dt.isna().sum()),
            "ty_le_phan_tram": round(float(lo_dt.isna().mean() * 100), 2),
            "ghi_chu": "Khong co moc last_online_utc de doi chieu thoi gian song.",
        },
        {
            "nhom_phan_tich": "Bat_Thuong_Du_Lieu",
            "chi_tieu": "last_online_utc > snapshot_utc (2026-10-09T17:02:07Z)",
            "so_luong_trong_100": int((lo_dt > snap_dt).sum()),
            "ty_le_phan_tram": round(float((lo_dt > snap_dt).mean() * 100), 2),
            "ghi_chu": "Bat thuong dong ho/cap nhat giua header dump va dong du lieu.",
        },
        {
            "nhom_phan_tich": "Host_Dung_Chung",
            "chi_tieu": "So host xuat hien >= 2 lan trong 100 mau",
            "so_luong_trong_100": int(len(shared_hosts)),
            "ty_le_phan_tram": round(float(sample_df["host_offline"].isin(shared_hosts).mean() * 100), 2),
            "ghi_chu": f"Cac host lap lai nhieu lan (top: {', '.join(f'{h}({c})' for h, c in host_counts.head(5).items())}).",
        },
        {
            "nhom_phan_tich": "Thay_Doi_Thu_Hang",
            "chi_tieu": "IOC thay doi hang |rank_S1 - rank_S0| >= 1000",
            "so_luong_trong_100": int((sample_df["abs_rank_shift_S0_S1"] >= 1000).sum()),
            "ty_le_phan_tram": round(float((sample_df["abs_rank_shift_S0_S1"] >= 1000).mean() * 100), 2),
            "ghi_chu": "Chu yeu do offline hoac thieu tags khien S1 tut hang sau so voi S0.",
        },
        {
            "nhom_phan_tich": "Thay_Doi_Thu_Hang",
            "chi_tieu": "IOC offline nhung co tags (bi giam hang manh o S1/S3)",
            "so_luong_trong_100": int(((sample_df["url_status_clean"] == "offline") & (sample_df["tags_clean"] != "")).sum()),
            "ty_le_phan_tram": round(float(((sample_df["url_status_clean"] == "offline") & (sample_df["tags_clean"] != "")).mean() * 100), 2),
            "ghi_chu": "Can xac minh doc lap xem da thuc su ngung hoat dong hay chi tam gian doan.",
        },
        {
            "nhom_phan_tich": "Thay_Doi_Thu_Hang",
            "chi_tieu": "IOC online nhung khong co tags",
            "so_luong_trong_100": int(((sample_df["url_status_clean"] == "online") & (sample_df["tags_clean"] == "")).sum()),
            "ty_le_phan_tram": round(float(((sample_df["url_status_clean"] == "online") & (sample_df["tags_clean"] == "")).mean() * 100), 2),
            "ghi_chu": "De bi tut hang du dang online vi mat diem tags_score.",
        },
    ]
    analysis_df = pd.DataFrame(analysis_rows)

    # Bang tom tat xac minh & quy tac False-Positive Sample
    summary_df = pd.DataFrame([
        {
            "chi_so": "Tong_so_IOC_mau",
            "gia_tri": int(len(audit_df)),
            "ghi_chu": "20 Top S0 + 20 Top S1 bo sung + 20 thay doi hang manh + 40 ngau nhien (seed=42).",
        },
        {
            "chi_so": "So_IOC_da_xac_minh_doc_lap",
            "gia_tri": 0,
            "ghi_chu": "Chua thuc hien tra cuu ben ngoai vi chay hoan toan offline.",
        },
        {
            "chi_so": "Ty_le_chua_xac_minh",
            "gia_tri": "100/100 (100.0%)",
            "ghi_chu": "Khong su dung url_status hay tags cua URLhaus lam ground truth.",
        },
        {
            "chi_so": "False_Positive_Sample_Rate",
            "gia_tri": "Chua the uoc luong",
            "ghi_chu": "Chi tinh false-positive sample khi co bang chung doc lap du manh (VirusTotal/URLScan/Sandbox/SOC).",
        },
    ])

    audit_csv = results_dir / "10_mau_100_ioc_audit.csv"
    analysis_csv = results_dir / "11_phan_tich_100_ioc_audit.csv"
    summary_csv = results_dir / "12_tom_tat_xac_minh_audit.csv"
    audit_xlsx = results_dir / "DT132_audit_100_ioc.xlsx"

    audit_df.to_csv(audit_csv, index=False, encoding="utf-8-sig")
    analysis_df.to_csv(analysis_csv, index=False, encoding="utf-8-sig")
    summary_df.to_csv(summary_csv, index=False, encoding="utf-8-sig")

    _save_dataframes_as_xlsx(
        audit_xlsx,
        [
            ("TomTat_XacMinh", summary_df),
            ("Bang_Audit_100_IOC", audit_df),
            ("PhanTich_Loi_Metadata_Host", analysis_df),
        ],
    )

    return {
        "sample_count": int(len(audit_df)),
        "selection_breakdown": audit_df["nguon_chon_mau"].value_counts().to_dict(),
        "unverified_count": int(len(audit_df)),
        "false_positive_sample_rate": "Chua the uoc luong (100% chua xac minh doc lap)",
        "outputs": [str(audit_csv), str(analysis_csv), str(summary_csv), str(audit_xlsx)],
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    res = build_audit_outputs(base_dir, seed=42)
    print(json.dumps(res, ensure_ascii=False, indent=2))
