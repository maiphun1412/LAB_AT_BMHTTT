"""
DT132 - Buoc 1-3: Doc, tao manifest SHA-256, kiem tra schema/chat luong va lam sach read-only du lieu URLhaus.
Tuyet doi xu ly offline, KHONG truy cap URL IOC hay ket noi mang.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

EXPECTED_COLUMNS = [
    "id",
    "dateadded",
    "url",
    "url_status",
    "last_online",
    "threat",
    "tags",
    "urlhaus_link",
    "reporter",
]


def compute_sha256(file_path: Path) -> str:
    """Tinh SHA-256 cua file goc theo tung chunk."""
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_header_metadata(file_path: Path) -> dict:
    """Trich xuat metadata tu phan comment header cua URLhaus CSV."""
    source_name = "abuse.ch URLhaus Database Dump (CSV)"
    snapshot_utc_str = None
    terms_url = None
    header_lines = []

    with file_path.open("r", encoding="utf-8", errors="replace") as f:
        for _ in range(25):
            line = f.readline()
            if not line:
                break
            stripped = line.strip()
            if not stripped.startswith("#"):
                break
            header_lines.append(stripped)
            if "Last updated:" in stripped:
                m = re.search(r"Last updated:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{2}:[0-9]{2}:[0-9]{2})", stripped)
                if m:
                    snapshot_utc_str = m.group(1)
            if "Terms Of Use:" in stripped:
                terms_url = stripped.split("Terms Of Use:", 1)[-1].strip()
            if "abuse.ch URLhaus" in stripped:
                source_name = stripped.lstrip("# ").strip()

    return {
        "source_name": source_name,
        "snapshot_updated_utc_raw": snapshot_utc_str,
        "snapshot_updated_utc_iso": (
            datetime.strptime(snapshot_utc_str, "%Y-%m-%d %H:%M:%S")
            .replace(tzinfo=timezone.utc)
            .isoformat()
            if snapshot_utc_str
            else None
        ),
        "terms_reference": terms_url or "https://urlhaus.abuse.ch/api/",
        "header_line_count": len(header_lines),
    }


def _find_header_line_index(file_path: Path) -> int:
    """Tim dong `# id,dateadded,...` trong file CSV URLhaus."""
    with file_path.open("r", encoding="utf-8", errors="replace") as f:
        for idx, line in enumerate(f):
            s = line.strip()
            if s.startswith("#") and "id,dateadded,url" in s:
                return idx
    raise ValueError("Khong tim thay dong khai bao schema '# id,dateadded,url,...' trong file CSV.")


def _extract_host_offline(raw_url: str) -> str:
    """Trich host chi de quan sat phan bo (KHONG gop URL theo host, KHONG truy cap mang)."""
    if not raw_url:
        return ""
    try:
        return (urlsplit(raw_url).hostname or "").lower()
    except Exception:
        return ""


def ingest_and_clean(
    raw_csv_path: Path,
    clean_csv_path: Path,
    stats_csv_path: Path,
    anomalies_csv_path: Path,
    manifest_json_path: Path,
    snapshot_override: str | None = None,
) -> dict:
    """
    Doc file URLhaus CSV offline, kiem tra schema, missing, trung lap, bat thuong timestamp,
    luu manifest SHA-256 va xuat du lieu da lam sach.
    """
    if not raw_csv_path.exists():
        raise FileNotFoundError(f"Khong tim thay file du lieu nguon: {raw_csv_path}")

    run_utc = datetime.now(timezone.utc)
    sha256_hex = compute_sha256(raw_csv_path)
    header_meta = parse_header_metadata(raw_csv_path)

    snapshot_iso = snapshot_override or header_meta.get("snapshot_updated_utc_iso")
    if not snapshot_iso:
        raise ValueError("Khong xac dinh duoc thoi diem snapshot UTC.")
    snapshot_dt = pd.to_datetime(snapshot_iso, utc=True)

    header_idx = _find_header_line_index(raw_csv_path)
    df = pd.read_csv(
        raw_csv_path,
        skiprows=header_idx,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8",
        on_bad_lines="warn",
    )
    # Loai bo dau '# ' o ten cot dau tien
    df.columns = [c.lstrip("# ").strip() for c in df.columns]

    actual_cols = list(df.columns)
    missing_schema_cols = [c for c in EXPECTED_COLUMNS if c not in actual_cols]
    extra_schema_cols = [c for c in actual_cols if c not in EXPECTED_COLUMNS]
    if missing_schema_cols:
        raise ValueError(f"Schema thieu cot bat buoc: {missing_schema_cols}")

    raw_row_count = int(len(df))

    # Chuan hoa khoang trang dau/cuoi, giu nguyen URL day du (khong cat path/query/port)
    for col in EXPECTED_COLUMNS:
        df[col] = df[col].astype(str).str.strip()

    # Thong ke missing / "None" / rong tren tung cot truoc khi lam sach
    missing_stats = {}
    for col in EXPECTED_COLUMNS:
        is_missing = (df[col] == "") | (df[col].str.lower().isin(["none", "null", "nan"]))
        missing_stats[col] = int(is_missing.sum())

    # Kiem tra trung ID & trung URL chinh xac
    non_empty_id = df[df["id"] != ""]
    dup_id_mask = non_empty_id.duplicated(subset=["id"], keep=False)
    dup_id_count = int(non_empty_id.duplicated(subset=["id"], keep="first").sum())

    non_empty_url = df[df["url"] != ""]
    dup_url_mask = non_empty_url.duplicated(subset=["url"], keep=False)
    dup_url_count = int(non_empty_url.duplicated(subset=["url"], keep="first").sum())

    # Parse timestamp UTC (khong sua gia tri goc)
    df["dateadded_utc"] = pd.to_datetime(df["dateadded"], format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
    df["last_online_raw_clean"] = df["last_online"].replace({"None": "", "none": "", "NULL": "", "null": ""})
    df["last_online_utc"] = pd.to_datetime(
        df["last_online_raw_clean"], format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce"
    )

    invalid_dateadded_mask = df["dateadded_utc"].isna()
    invalid_last_online_mask = (df["last_online_raw_clean"] != "") & df["last_online_utc"].isna()
    future_dateadded_mask = df["dateadded_utc"].notna() & (df["dateadded_utc"] > snapshot_dt)
    future_last_online_mask = df["last_online_utc"].notna() & (df["last_online_utc"] > snapshot_dt)
    last_online_before_added_mask = (
        df["dateadded_utc"].notna()
        & df["last_online_utc"].notna()
        & (df["last_online_utc"] < df["dateadded_utc"])
    )
    missing_url_mask = df["url"] == ""
    invalid_url_scheme_mask = (df["url"] != "") & (~df["url"].str.lower().str.match(r"^https?://"))

    # Thu thap cac dong bat thuong can kiem tra (01_anomaly_cases.csv)
    anomaly_reasons = pd.Series("", index=df.index)

    def _append_reason(mask: pd.Series, reason: str) -> None:
        nonlocal anomaly_reasons
        anomaly_reasons = anomaly_reasons.where(
            ~mask,
            anomaly_reasons.apply(lambda s: f"{s}; {reason}" if s else reason),
        )

    _append_reason(missing_url_mask, "missing_url")
    _append_reason(invalid_url_scheme_mask, "non_http_scheme")
    _append_reason(invalid_dateadded_mask, "invalid_dateadded")
    _append_reason(invalid_last_online_mask, "invalid_last_online")
    _append_reason(future_dateadded_mask, "dateadded_after_snapshot")
    _append_reason(future_last_online_mask, "last_online_after_snapshot")
    _append_reason(last_online_before_added_mask, "last_online_before_dateadded")
    _append_reason(df["id"].isin(non_empty_id.loc[dup_id_mask, "id"]), "duplicate_id")
    _append_reason(df["url"].isin(non_empty_url.loc[dup_url_mask, "url"]), "duplicate_exact_url")

    anomalies_df = df.loc[anomaly_reasons != "", EXPECTED_COLUMNS].copy()
    anomalies_df["anomaly_reason"] = anomaly_reasons[anomaly_reasons != ""]

    # Lam sach read-only:
    # - Loai dong thieu URL hoac dateadded khong hop le (khong the tinh age_days/freshness)
    # - Khu trung theo exact URL (giu ban ghi moi nhat theo dateadded_utc, sau do giu ban ghi dau)
    # - TUYET DOI KHONG gop cac URL khac path/port chi vi cung host
    valid_mask = (~missing_url_mask) & (~invalid_dateadded_mask)
    clean_df = df.loc[valid_mask].copy()

    clean_df["url_status_clean"] = clean_df["url_status"].str.lower().replace({"": "unknown", "none": "unknown"})
    clean_df["threat_clean"] = clean_df["threat"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["tags_clean"] = clean_df["tags"].replace({"None": "", "none": "", "null": ""})
    clean_df["reporter_clean"] = clean_df["reporter"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
    clean_df["host_offline"] = clean_df["url"].apply(_extract_host_offline)

    # Sap xep de neu co exact duplicate URL thi giu ban ghi moi nhat
    clean_df = clean_df.sort_values(by=["dateadded_utc", "id"], ascending=[False, False], kind="mergesort")
    exact_url_dedup_dropped = int(clean_df.duplicated(subset=["url"], keep="first").sum())
    clean_df = clean_df.drop_duplicates(subset=["url"], keep="first").reset_index(drop=True)

    # Luu file sach (giu nguyen file goc)
    clean_csv_path.parent.mkdir(parents=True, exist_ok=True)
    export_cols = [
        "id",
        "dateadded",
        "dateadded_utc",
        "url",
        "host_offline",
        "url_status_clean",
        "last_online_raw_clean",
        "last_online_utc",
        "threat_clean",
        "tags_clean",
        "urlhaus_link",
        "reporter_clean",
    ]
    clean_df[export_cols].to_csv(clean_csv_path, index=False, encoding="utf-8-sig")

    anomalies_csv_path.parent.mkdir(parents=True, exist_ok=True)
    anomalies_df.to_csv(anomalies_csv_path, index=False, encoding="utf-8-sig")

    # Bang thong ke nguon (00_thong_ke_nguon.csv)
    status_counts = clean_df["url_status_clean"].value_counts().to_dict()
    stats_rows = [
        {"chi_so": "source_file", "gia_tri": str(raw_csv_path.name), "ghi_chu": "File goc giu nguyen read-only"},
        {"chi_so": "sha256", "gia_tri": sha256_hex, "ghi_chu": "Checksum SHA-256 cua file goc"},
        {"chi_so": "snapshot_utc", "gia_tri": snapshot_dt.isoformat(), "ghi_chu": "Thoi diem snapshot cua URLhaus"},
        {"chi_so": "run_timestamp_utc", "gia_tri": run_utc.isoformat(), "ghi_chu": "Thoi diem chay script phan tich"},
        {"chi_so": "schema_columns", "gia_tri": ",".join(actual_cols), "ghi_chu": f"Thieu={len(missing_schema_cols)}, Du={len(extra_schema_cols)}"},
        {"chi_so": "raw_rows", "gia_tri": raw_row_count, "ghi_chu": "Tong so dong du lieu tho"},
        {"chi_so": "clean_rows", "gia_tri": int(len(clean_df)), "ghi_chu": "So dong hop le sau lam sach & khu trung exact URL"},
        {"chi_so": "duplicate_id_rows", "gia_tri": dup_id_count, "ghi_chu": "So dong trung ID trong du lieu tho"},
        {"chi_so": "duplicate_exact_url_rows", "gia_tri": dup_url_count, "ghi_chu": "So dong trung URL chinh xac trong du lieu tho"},
        {"chi_so": "unique_hosts_observed", "gia_tri": int(clean_df["host_offline"].nunique()), "ghi_chu": "Chi thong ke tham khao, KHONG gop URL theo host"},
        {"chi_so": "invalid_dateadded_rows", "gia_tri": int(invalid_dateadded_mask.sum()), "ghi_chu": "dateadded khong parse duoc"},
        {"chi_so": "invalid_last_online_rows", "gia_tri": int(invalid_last_online_mask.sum()), "ghi_chu": "last_online khac rong nhung khong parse duoc"},
        {"chi_so": "dateadded_after_snapshot_rows", "gia_tri": int(future_dateadded_mask.sum()), "ghi_chu": "dateadded > thoi diem snapshot"},
        {"chi_so": "last_online_after_snapshot_rows", "gia_tri": int(future_last_online_mask.sum()), "ghi_chu": "last_online > thoi diem snapshot (co the do do tre dong bo dump)"},
        {"chi_so": "last_online_before_dateadded_rows", "gia_tri": int(last_online_before_added_mask.sum()), "ghi_chu": "last_online < dateadded"},
        {"chi_so": "anomaly_total_rows", "gia_tri": int(len(anomalies_df)), "ghi_chu": "Tong so dong co it nhat 1 bat thuong"},
    ]
    for col, cnt in missing_stats.items():
        stats_rows.append({"chi_so": f"missing_or_none_{col}", "gia_tri": cnt, "ghi_chu": "Rong hoac gia tri 'None'/'null'"})
    for st, cnt in status_counts.items():
        stats_rows.append({"chi_so": f"clean_status_{st}", "gia_tri": int(cnt), "ghi_chu": "Trang thai tai thoi diem snapshot 2026-10-09"})

    pd.DataFrame(stats_rows).to_csv(stats_csv_path, index=False, encoding="utf-8-sig")

    manifest = {
        "project": "DT132 - Danh gia chat luong Threat Feed (URLhaus) theo Freshness & Actionability",
        "source_file": str(raw_csv_path),
        "sha256": sha256_hex,
        "header_metadata": header_meta,
        "snapshot_utc": snapshot_dt.isoformat(),
        "run_timestamp_utc": run_utc.isoformat(),
        "schema": {
            "expected_columns": EXPECTED_COLUMNS,
            "actual_columns": actual_cols,
            "missing_columns": missing_schema_cols,
            "extra_columns": extra_schema_cols,
        },
        "counts": {
            "raw_rows": raw_row_count,
            "clean_rows": int(len(clean_df)),
            "dropped_invalid_rows": int((~valid_mask).sum()),
            "dropped_exact_duplicate_urls": exact_url_dedup_dropped,
            "duplicate_id_rows": dup_id_count,
            "duplicate_exact_url_rows": dup_url_count,
            "anomaly_rows": int(len(anomalies_df)),
            "unique_hosts_observed": int(clean_df["host_offline"].nunique()),
        },
        "missing_or_none": missing_stats,
        "timestamp_anomalies": {
            "invalid_dateadded": int(invalid_dateadded_mask.sum()),
            "invalid_last_online": int(invalid_last_online_mask.sum()),
            "dateadded_after_snapshot": int(future_dateadded_mask.sum()),
            "last_online_after_snapshot": int(future_last_online_mask.sum()),
            "last_online_before_dateadded": int(last_online_before_added_mask.sum()),
        },
        "status_distribution_clean": status_counts,
        "notes": [
            "Du lieu xu ly hoan toan offline, khong truy cap URL IOC.",
            "Khong gop cac URL khac path/port chi vi cung host.",
            "Trang thai online/offline thuoc thoi diem snapshot 2026-10-09 UTC, khong phai hien tai.",
        ],
    }
    manifest_json_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_json_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    result = ingest_and_clean(
        raw_csv_path=base_dir / "data" / "urlhaus_raw.csv",
        clean_csv_path=base_dir / "data" / "urlhaus_clean.csv",
        stats_csv_path=base_dir / "results" / "00_thong_ke_nguon.csv",
        anomalies_csv_path=base_dir / "results" / "01_anomaly_cases.csv",
        manifest_json_path=base_dir / "results" / "manifest.json",
    )
    print(json.dumps({
        "sha256": result["sha256"],
        "snapshot_utc": result["snapshot_utc"],
        "run_timestamp_utc": result["run_timestamp_utc"],
        "counts": result["counts"],
        "missing_or_none": result["missing_or_none"],
        "timestamp_anomalies": result["timestamp_anomalies"],
        "status_distribution_clean": result["status_distribution_clean"],
    }, ensure_ascii=False, indent=2))
