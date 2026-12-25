"""
DT132 - Buoc 4-7: Tinh age_days, Freshness baseline (half-life 7 ngay),
phan tich metadata Actionability, xep hang bo sung co trong so cau hinh duoc
va xuat cac file CSV/Excel ket qua.
"""

from __future__ import annotations

import json
import math
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd


def load_scoring_config(config_path: Path) -> dict:
    """Doc va kiem tra tinh hop le cua cau hinh trong so."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    weights = cfg.get("weights", {})
    total_w = sum(float(v) for v in weights.values())
    if not math.isclose(total_w, 1.0, rel_tol=1e-6, abs_tol=1e-6):
        raise ValueError(f"Tong trong so phai bang 1.0, hien tai = {total_w}")
    half_life = float(cfg.get("freshness_half_life_days", 7.0))
    if half_life <= 0:
        raise ValueError("freshness_half_life_days phai > 0")
    return cfg


def compute_scores(clean_df: pd.DataFrame, snapshot_iso: str, cfg: dict) -> pd.DataFrame:
    """Tinh age_days, baseline freshness_score va cac thanh phan Actionability metadata."""
    df = clean_df.copy()
    snapshot_dt = pd.to_datetime(snapshot_iso, utc=True)
    df["dateadded_utc"] = pd.to_datetime(df["dateadded_utc"], utc=True, errors="coerce")

    # age_days tinh tai thoi diem snapshot (khong dung ngay chay de dam bao tai lap)
    age_seconds = (snapshot_dt - df["dateadded_utc"]).dt.total_seconds()
    df["age_days"] = (age_seconds / 86400.0).clip(lower=0.0).round(6)

    half_life = float(cfg["freshness_half_life_days"])
    # Ham suy giam mu: 2^(-age_days / half_life)
    df["freshness_score"] = np.power(0.5, df["age_days"] / half_life).round(6)

    # 1. Status score
    status_map = cfg["status_scores"]
    df["status_score"] = df["url_status_clean"].map(lambda s: float(status_map.get(str(s).lower(), 0.0)))

    # 2. Tags richness score
    t_cfg = cfg["tags_scoring"]

    def _score_tags(tag_str: str) -> tuple[int, float]:
        raw = str(tag_str or "").strip()
        if not raw:
            return 0, float(t_cfg["no_tag_score"])
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        cnt = len(parts)
        if cnt >= int(t_cfg["multi_tag_min_count"]):
            return cnt, float(t_cfg["multi_tag_score"])
        if cnt == 1:
            return cnt, float(t_cfg["single_tag_score"])
        return 0, float(t_cfg["no_tag_score"])

    tag_parsed = df["tags_clean"].apply(_score_tags)
    df["tag_count"] = [x[0] for x in tag_parsed]
    df["tags_score"] = [x[1] for x in tag_parsed]

    # 3. Provenance score (reporter, urlhaus_link, threat)
    p_cfg = cfg["provenance_scoring"]
    has_rep = (~df["reporter_clean"].isin(["", "unknown", "None"])).astype(float)
    has_link = df["urlhaus_link"].astype(str).str.startswith("https://").astype(float)
    has_threat = (~df["threat_clean"].isin(["", "unknown", "None"])).astype(float)
    df["provenance_score"] = (
        has_rep * float(p_cfg["has_reporter_weight"])
        + has_link * float(p_cfg["has_urlhaus_link_weight"])
        + has_threat * float(p_cfg["has_threat_weight"])
    ).round(4)

    # 4. Priority score (Phuong phap bo sung minh bach, KHONG tu nhan la ground truth)
    w = cfg["weights"]
    df["priority_score"] = (
        float(w["freshness"]) * df["freshness_score"]
        + float(w["status"]) * df["status_score"]
        + float(w["tags"]) * df["tags_score"]
        + float(w["provenance"]) * df["provenance_score"]
    ).round(6)

    return df


def build_actionability_metadata_table(df: pd.DataFrame) -> pd.DataFrame:
    """Tao bang phan tich metadata cho Actionability (status, tags, provenance)."""
    total = len(df)
    rows = []

    for st, cnt in df["url_status_clean"].value_counts().items():
        rows.append({
            "nhom_metadata": "url_status",
            "gia_tri": st,
            "so_luong": int(cnt),
            "ty_le_phan_tram": round(cnt * 100.0 / total, 2) if total else 0.0,
            "freshness_tb": round(float(df.loc[df["url_status_clean"] == st, "freshness_score"].mean()), 4),
            "ghi_chu": "Trang thai tai snapshot 2026-10-09 UTC, khong phai ground truth hien tai",
        })

    has_tag_mask = df["tag_count"] > 0
    for label, mask in [("co_tags", has_tag_mask), ("khong_co_tags", ~has_tag_mask)]:
        cnt = int(mask.sum())
        rows.append({
            "nhom_metadata": "tags_coverage",
            "gia_tri": label,
            "so_luong": cnt,
            "ty_le_phan_tram": round(cnt * 100.0 / total, 2) if total else 0.0,
            "freshness_tb": round(float(df.loc[mask, "freshness_score"].mean()), 4) if cnt else 0.0,
            "ghi_chu": "Do phu nhan tags cua URLhaus",
        })

    for th, cnt in df["threat_clean"].value_counts().head(10).items():
        rows.append({
            "nhom_metadata": "threat_type",
            "gia_tri": th,
            "so_luong": int(cnt),
            "ty_le_phan_tram": round(cnt * 100.0 / total, 2) if total else 0.0,
            "freshness_tb": round(float(df.loc[df["threat_clean"] == th, "freshness_score"].mean()), 4),
            "ghi_chu": "Phan loai threat tu URLhaus",
        })

    for rep, cnt in df["reporter_clean"].value_counts().head(10).items():
        rows.append({
            "nhom_metadata": "top_reporter_provenance",
            "gia_tri": rep,
            "so_luong": int(cnt),
            "ty_le_phan_tram": round(cnt * 100.0 / total, 2) if total else 0.0,
            "freshness_tb": round(float(df.loc[df["reporter_clean"] == rep, "freshness_score"].mean()), 4),
            "ghi_chu": "Nguon dong gop du lieu (provenance)",
        })

    return pd.DataFrame(rows)


def _sanitize_excel_value(val):
    """Loai bo ky tu dieu khien va chan Excel formula injection cho du lieu URLhaus."""
    if pd.isna(val):
        return ""
    if isinstance(val, (int, float, np.integer, np.floating)):
        return val.item() if hasattr(val, "item") else val
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(val))
    if s.startswith(("=", "+", "-", "@")) and not re.match(r"^-?\d+(\.\d+)?$", s):
        s = "'" + s
    return s[:32000]


def _col_letter(idx: int) -> str:
    """Chuyen chi so cot 1-based sang chu cai Excel (A, B, ..., AA)."""
    res = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res = chr(65 + rem) + res
    return res


def _save_dataframes_as_xlsx(excel_path: Path, sheets: list[tuple[str, pd.DataFrame]]) -> None:
    """Xuat nhieu DataFrame ra file .xlsx chuan OOXML bang zipfile (khong tao temp file he thong)."""
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
    ]
    workbook_sheets = []
    wb_rels = []
    for i, (name, _) in enumerate(sheets, start=1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        workbook_sheets.append(f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        )
    content_types.append("</Types>")

    with zipfile.ZipFile(excel_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(workbook_sheets)}</sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(wb_rels)}</Relationships>',
        )
        for i, (_, df_in) in enumerate(sheets, start=1):
            rows_xml = []
            all_rows = [list(df_in.columns)] + [list(r) for r in df_in.itertuples(index=False, name=None)]
            for r_idx, row_vals in enumerate(all_rows, start=1):
                cells = []
                for c_idx, val in enumerate(row_vals, start=1):
                    ref = f"{_col_letter(c_idx)}{r_idx}"
                    clean_v = _sanitize_excel_value(val)
                    if isinstance(clean_v, (int, float)) and not (isinstance(clean_v, float) and math.isnan(clean_v)):
                        cells.append(f'<c r="{ref}"><v>{clean_v}</v></c>')
                    else:
                        txt = escape(str(clean_v))
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{txt}</t></is></c>')
                rows_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(rows_xml)}</sheetData></worksheet>'
            )
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml)


def run_scoring_pipeline(
    clean_csv_path: Path,
    manifest_json_path: Path,
    config_path: Path,
    results_dir: Path,
) -> dict:
    """Chay toan bo buoc tinh diem, xep hang va xuat file CSV + Excel."""
    manifest = json.loads(manifest_json_path.read_text(encoding="utf-8"))
    cfg = load_scoring_config(config_path)
    clean_df = pd.read_csv(clean_csv_path, dtype=str, keep_default_na=False)

    scored_df = compute_scores(clean_df, manifest["snapshot_utc"], cfg)

    # Sap xep Baseline (freshness_score giam dan, dateadded_utc giam dan, id tang dan)
    baseline_df = scored_df.sort_values(
        by=["freshness_score", "dateadded_utc", "id"],
        ascending=[False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    baseline_df["rank_baseline"] = baseline_df.index + 1

    # Sap xep Phuong phap de xuat (priority_score giam dan)
    proposed_df = scored_df.sort_values(
        by=["priority_score", "freshness_score", "id"],
        ascending=[False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    proposed_df["rank_proposed"] = proposed_df.index + 1

    # Map rank_baseline vao proposed_df de so sanh
    base_rank_map = dict(zip(baseline_df["id"], baseline_df["rank_baseline"]))
    proposed_df["rank_baseline"] = proposed_df["id"].map(base_rank_map)
    proposed_df["rank_shift"] = proposed_df["rank_baseline"] - proposed_df["rank_proposed"]

    out_cols_base = [
        "rank_baseline",
        "id",
        "dateadded",
        "age_days",
        "freshness_score",
        "url",
        "url_status_clean",
        "tags_clean",
        "reporter_clean",
    ]
    baseline_path = results_dir / "02_baseline_freshness.csv"
    baseline_df[out_cols_base].to_csv(baseline_path, index=False, encoding="utf-8-sig")

    out_cols_prop = [
        "rank_proposed",
        "rank_baseline",
        "rank_shift",
        "id",
        "dateadded",
        "age_days",
        "freshness_score",
        "status_score",
        "tags_score",
        "provenance_score",
        "priority_score",
        "url",
        "url_status_clean",
        "tags_clean",
        "threat_clean",
        "reporter_clean",
    ]
    proposed_path = results_dir / "03_proposed_priority.csv"
    proposed_df[out_cols_prop].to_csv(proposed_path, index=False, encoding="utf-8-sig")

    # Top 10 so sanh Baseline vs Proposed
    top10_base = baseline_df.head(10)[["rank_baseline", "id", "url", "age_days", "freshness_score", "url_status_clean", "tags_clean"]].copy()
    top10_base = top10_base.rename(columns={
        "rank_baseline": "thu_hang",
        "id": "base_id",
        "url": "base_url",
        "age_days": "base_age_days",
        "freshness_score": "base_freshness",
        "url_status_clean": "base_status",
        "tags_clean": "base_tags",
    })
    top10_prop = proposed_df.head(10)[["rank_proposed", "rank_baseline", "id", "url", "age_days", "freshness_score", "priority_score", "url_status_clean", "tags_clean"]].copy()
    top10_prop = top10_prop.rename(columns={
        "rank_proposed": "thu_hang_prop",
        "rank_baseline": "prop_old_rank",
        "id": "prop_id",
        "url": "prop_url",
        "age_days": "prop_age_days",
        "freshness_score": "prop_freshness",
        "priority_score": "prop_priority_score",
        "url_status_clean": "prop_status",
        "tags_clean": "prop_tags",
    })
    top10_compare = pd.concat([top10_base.reset_index(drop=True), top10_prop.reset_index(drop=True)], axis=1)
    top10_path = results_dir / "04_top10_so_sanh.csv"
    top10_compare.to_csv(top10_path, index=False, encoding="utf-8-sig")

    # Bang phan tich metadata Actionability
    meta_df = build_actionability_metadata_table(scored_df)
    meta_path = results_dir / "05_actionability_metadata_analysis.csv"
    meta_df.to_csv(meta_path, index=False, encoding="utf-8-sig")

    # Xuat file Excel tong hop chuan OOXML
    stats_df = pd.read_csv(results_dir / "00_thong_ke_nguon.csv", dtype=str, keep_default_na=False)
    anomalies_df = pd.read_csv(results_dir / "01_anomaly_cases.csv", dtype=str, keep_default_na=False)
    excel_path = results_dir / "DT132_ket_qua_tong_hop.xlsx"
    _save_dataframes_as_xlsx(
        excel_path,
        [
            ("ThongKeNguon", stats_df),
            ("ActionabilityMeta", meta_df),
            ("Top10_SoSanh", top10_compare),
            ("Top100_Baseline", baseline_df[out_cols_base].head(100)),
            ("Top100_Proposed", proposed_df[out_cols_prop].head(100)),
            ("AnomalyCases_Mau", anomalies_df.head(200)),
        ],
    )

    return {
        "rows_scored": int(len(scored_df)),
        "mean_age_days": round(float(scored_df["age_days"].mean()), 4),
        "median_age_days": round(float(scored_df["age_days"].median()), 4),
        "mean_freshness": round(float(scored_df["freshness_score"].mean()), 4),
        "mean_priority": round(float(scored_df["priority_score"].mean()), 4),
        "top10_overlap_count": int(len(set(top10_base["base_id"]).intersection(set(top10_prop["prop_id"])))),
        "outputs": [
            str(baseline_path),
            str(proposed_path),
            str(top10_path),
            str(meta_path),
            str(excel_path),
        ],
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    summary = run_scoring_pipeline(
        clean_csv_path=base_dir / "data" / "urlhaus_clean.csv",
        manifest_json_path=base_dir / "results" / "manifest.json",
        config_path=base_dir / "config" / "scoring_config.json",
        results_dir=base_dir / "results",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
