"""
DT132 - Chon 20 IOC dai dien co chu dich tu bang audit 100 IOC (10_mau_100_ioc_audit.csv)
de tao bang huong dan xac minh thu cong an toan.
KHONG sua scoring, KHONG tu xac minh, KHONG bia ground truth, KHONG truy cap IOC/API.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from score_rank import _save_dataframes_as_xlsx


def _evidence_guidance(row: pd.Series, group_name: str) -> str:
    """De xuat bang chung can tim phu hop nhom mau va ngu canh host/metadata."""
    host = str(row.get("host_offline", "")).lower()
    shared_platforms = ("github.com", "raw.githubusercontent.com", "dropbox.com", "trycloudflare.com", "discord")
    is_shared = any(p in host for p in shared_platforms)

    base_notes = []
    if group_name == "Top_S0":
        base_notes.append("Kiem tra URL/payload co thuc su phan phoi ma doc gan moc 2026-10-09 hay la bao gia/link lanh tinh.")
    elif group_name == "Top_S1":
        base_notes.append("Doi chieu hash payload va detection doc lap xem nhom dat tran metadata S1 co gia tri canh bao SOM trong SOC.")
    elif group_name == "ThayDoiHangManh":
        base_notes.append("Xac minh nguyen nhan lech hang S0 vs S1 (do thieu tags/offline) co anh huong den muc do nguy hiem thuc te hay khong.")
    elif group_name == "Thieu_Tags":
        base_notes.append("Tim ho malware, kieu tep (ELF/PE/script) va hanh vi mang vi URLhaus khong co tags.")
    elif group_name == "Offline":
        base_notes.append("Kiem tra lich su sandbox/passive DNS xem URL tung hoat dong doc hai hay da bi go bo/false positive.")

    if is_shared:
        base_notes.append("Luu y host dung chung: chi xac nhan theo full URL/path cu the, khong ket luan ca domain.")
    return " ".join(base_notes)


def _reference_sources(row: pd.Series) -> str:
    """Chi ghi ten nguon tham chieu doc lap phu hop (khong tu goi API)."""
    if str(row.get("status_urlhaus_snapshot", "")).lower() == "offline":
        return "VirusTotal; URLScan.io (lich su quet); MalwareBazaar; Passive DNS / WHOIS"
    return "VirusTotal; URLScan.io; Hybrid Analysis / Any.Run; MalwareBazaar; SOC/SIEM Telemetry noi bo"


def select_purposive_20(audit_100_df: pd.DataFrame) -> pd.DataFrame:
    """
    Chon 20 IOC dai dien co chu dich tu 100 mau (4 IOC/nhom, khong trung lap):
    1. Top_S0: 4 IOC rank_S0 nho nhat
    2. Top_S1: 4 IOC rank_S1 nho nhat (chua chon)
    3. ThayDoiHangManh: 4 IOC abs_rank_shift_S0_S1 lon nhat (chua chon)
    4. Thieu_Tags: 4 IOC tags_urlhaus rong (chua chon)
    5. Offline: 4 IOC status_urlhaus_snapshot == 'offline' (chua chon)
    """
    df = audit_100_df.copy()
    for col in ["rank_S0", "rank_S1", "rank_S2", "rank_S3", "abs_rank_shift_S0_S1"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    selected: list[tuple[str, str]] = []
    seen: set[str] = set()

    # 1. Top S0
    for cid in df.sort_values(["rank_S0", "id"], ascending=[True, True]).head(4)["id"]:
        seen.add(cid)
        selected.append((cid, "Top_S0"))

    # 2. Top S1
    pool_s1 = df[~df["id"].isin(seen)].sort_values(["rank_S1", "id"], ascending=[True, True]).head(4)
    for cid in pool_s1["id"]:
        seen.add(cid)
        selected.append((cid, "Top_S1"))

    # 3. Thay doi hang manh
    pool_shift = (
        df[~df["id"].isin(seen)]
        .sort_values(["abs_rank_shift_S0_S1", "rank_S0", "id"], ascending=[False, True, True])
        .head(4)
    )
    for cid in pool_shift["id"]:
        seen.add(cid)
        selected.append((cid, "ThayDoiHangManh"))

    # 4. Thieu tags
    pool_notags = (
        df[(~df["id"].isin(seen)) & (df["tags_urlhaus"].astype(str).str.strip() == "")]
        .sort_values(["rank_S0", "id"], ascending=[True, True])
        .head(4)
    )
    for cid in pool_notags["id"]:
        seen.add(cid)
        selected.append((cid, "Thieu_Tags"))

    # 5. Offline
    pool_offline = (
        df[(~df["id"].isin(seen)) & (df["status_urlhaus_snapshot"].astype(str).str.lower() == "offline")]
        .sort_values(["rank_S0", "id"], ascending=[True, True])
        .head(4)
    )
    for cid in pool_offline["id"]:
        seen.add(cid)
        selected.append((cid, "Offline"))

    sel_df = pd.DataFrame(selected, columns=["id", "nhom_mau"])
    merged = sel_df.merge(df, on="id", how="left")
    return merged


def build_manual_audit_20(base_dir: Path) -> dict:
    results_dir = base_dir / "results"
    audit_100_csv = results_dir / "10_mau_100_ioc_audit.csv"
    audit_100_df = pd.read_csv(audit_100_csv, dtype=str, keep_default_na=False)

    picked = select_purposive_20(audit_100_df)

    guide_df = pd.DataFrame({
        "id": picked["id"],
        "nhom_mau": picked["nhom_mau"],
        "url_defanged": picked["url_defanged"],
        "score_S0": picked["score_S0"],
        "score_S1": picked["score_S1"],
        "score_S2": picked["score_S2"],
        "score_S3": picked["score_S3"],
        "rank_S0": picked["rank_S0"],
        "rank_S1": picked["rank_S1"],
        "rank_S2": picked["rank_S2"],
        "rank_S3": picked["rank_S3"],
        "status_urlhaus_snapshot": picked["status_urlhaus_snapshot"],
        "tags_urlhaus": picked["tags_urlhaus"],
        "bang_chung_can_tim": picked.apply(lambda r: _evidence_guidance(r, r["nhom_mau"]), axis=1),
        "nguon_tham_chieu_doc_lap": picked.apply(_reference_sources, axis=1),
        "thoi_diem_xac_minh": "",
        "ket_qua_xac_minh": "",
        "phan_loai_du_kien": "",
    })

    rules_df = pd.DataFrame([
        {
            "muc": "Quy_tac_chon_mau",
            "noi_dung": "Chon co chu dich 20 IOC tu 10_mau_100_ioc_audit.csv: 4 Top_S0 + 4 Top_S1 + 4 ThayDoiHangManh + 4 Thieu_Tags + 4 Offline (khong trung lap).",
        },
        {
            "muc": "Gioi_han_mau",
            "noi_dung": "Mau chon co chu dich (purposive sample) phuc vu kiem tra thu cong co trong tam, KHONG dai dien xac suat cho 72.648 IOC va KHONG dung de suy rong ty le toan feed.",
        },
        {
            "muc": "Phan_loai_supported",
            "noi_dung": "Chi gan 'supported' khi co it nhat 1-2 nguon doc lap xac nhan URL/payload thuc su doc hai va phu hop boi canh phong thu.",
        },
        {
            "muc": "Phan_loai_contradicted",
            "noi_dung": "Chi gan 'contradicted' khi nguon doc lap cho thay URL/tep la lanh tinh (benign/false positive) hoac bi gan nhan sai.",
        },
        {
            "muc": "Phan_loai_inconclusive",
            "noi_dung": "Gan 'inconclusive' khi khong du du lieu lich su/khong tim thay mau tren cac nguon doc lap hoac bang chung mau thuan.",
        },
    ])

    csv_out = results_dir / "13_mau_20_ioc_huong_dan_xac_minh.csv"
    xlsx_out = results_dir / "DT132_huong_dan_xac_minh_20_ioc.xlsx"

    guide_df.to_csv(csv_out, index=False, encoding="utf-8-sig")
    _save_dataframes_as_xlsx(
        xlsx_out,
        [
            ("HuongDan_20_IOC", guide_df),
            ("QuyTac_GioiHan", rules_df),
        ],
    )

    return {
        "count": int(len(guide_df)),
        "group_counts": guide_df["nhom_mau"].value_counts().to_dict(),
        "outputs": [str(csv_out), str(xlsx_out)],
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    out = build_manual_audit_20(base_dir)
    print(json.dumps(out, ensure_ascii=False, indent=2))
