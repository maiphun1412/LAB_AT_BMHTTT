"""
DT132 - IOC Quality Lab Backend (Offline 100%, Thread-safe, Read-only Standard Cache).

Tai su dung truc tiep pipeline chinh thuc:
- ingest_clean.py (parse_header_metadata)
- score_rank.py (compute_scores, load_scoring_config, _sanitize_excel_value)
- m1_m2_models.py (M1_FEATURE_SPECS, extract_m1_features, fit_entropy_weights, score_topsis, rank_m1, rerank_diversity)
- audit_sample_100.py (defang_url)
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import io
import ipaddress
import json
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"
FR_DIR = BASE_DIR / "final_research"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audit_sample_100 import defang_url
from m1_m2_models import (
    M1_FEATURE_SPECS,
    extract_m1_features,
    fit_entropy_weights,
    rank_m1,
    rerank_diversity,
)
from run_experiments import rank_dataframe
from score_rank import _sanitize_excel_value, compute_scores, load_scoring_config

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_IMPORT_ROWS = 100_000
MAX_FIELD_LEN = 4096
EXPECTED_IMPORT_COLS = ["id", "dateadded", "url", "url_status", "last_online", "threat", "tags", "urlhaus_link", "reporter"]


def _extract_host(raw_url: str) -> str:
    try:
        return (urlsplit(str(raw_url)).hostname or "").lower()
    except Exception:
        return ""


_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


def _normalize_ioc_query(raw_query: str) -> tuple[str, str, str]:
    """Chuan hoa an toan URL, IP hoac domain; tu choi XSS/ky tu dieu khien/scheme la."""
    q = str(raw_query or "").strip()
    if not q:
        raise ValueError("Vui lòng nhập URL, IP hoặc domain cần kiểm tra.")
    if len(q) > MAX_FIELD_LEN:
        raise ValueError(f"Độ dài IOC vượt quá giới hạn {MAX_FIELD_LEN} ký tự.")
    if any(ch in q for ch in ("<", ">", '"', "'", "\r", "\n", "\x00", " ", "\t")):
        raise ValueError("Đầu vào chứa ký tự không hợp lệ cho URL/IP/domain.")

    refanged = q.replace("[.]", ".").replace("(.)", ".")
    low = refanged.lower()
    if low.startswith("hxxp://"):
        refanged = "http://" + refanged[7:]
        low = refanged.lower()
    elif low.startswith("hxxps://"):
        refanged = "https://" + refanged[8:]
        low = refanged.lower()

    if "://" in refanged:
        parts = urlsplit(refanged)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            raise ValueError("Chỉ hỗ trợ URL giao thức http/https hợp lệ.")
        host_only = (parts.hostname or "").lower()
        if not host_only:
            raise ValueError("URL không có host hợp lệ.")
        norm_url = f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path or '/'}"
        if parts.query:
            norm_url += f"?{parts.query}"
        # Giu nguyen path neu goc khong co trailing slash va parts.path == ""
        if not parts.path and not refanged.endswith("/"):
            norm_url = f"{parts.scheme.lower()}://{parts.netloc.lower()}"
            if parts.query:
                norm_url += f"?{parts.query}"
        return "url", norm_url, defang_url(norm_url)

    # Kiem tra xem co scheme nguy hiem khong (vd javascript:alert(1))
    if ":" in refanged:
        # Co the la IPv6 hoac host:port hoac scheme la
        try:
            ip_obj = ipaddress.ip_address(refanged.strip("[]"))
            ip_str = str(ip_obj)
            return "ip", ip_str, ip_str
        except ValueError:
            if re.match(r"^[a-z0-9.-]+:\d{1,5}$", low):
                host_part = low.split(":", 1)[0]
                if _DOMAIN_RE.match(host_part):
                    return "domain", host_part, defang_url(host_part)
            raise ValueError("Đầu vào không phải URL, IP hoặc domain hợp lệ.")

    try:
        ip_obj = ipaddress.ip_address(refanged)
        ip_str = str(ip_obj)
        return "ip", ip_str, ip_str
    except ValueError:
        pass

    if _DOMAIN_RE.match(low):
        return "domain", low, defang_url(low)
    raise ValueError("Đầu vào không phải URL, IP hoặc domain hợp lệ.")


def _get_process_rss_mb() -> float:
    """Do WorkingSetSize (RSS) cua tien trinh hien tai bang Win32 API (0% overhead)."""
    try:
        class _PMC(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = _PMC()
        pmc.cb = ctypes.sizeof(pmc)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(_PMC), ctypes.wintypes.DWORD]
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return float(pmc.WorkingSetSize) / (1024 * 1024)
    except Exception:
        pass
    return 0.0


def _build_dataset_bundle(
    clean_df: pd.DataFrame,
    snapshot_utc: str,
    base_cfg: dict,
    m1_weights: dict[str, float],
    anomalies_df: pd.DataFrame | None = None,
    audit_df: pd.DataFrame | None = None,
    is_sandbox: bool = False,
    weights_mode: str = "frozen_dev_2026_10_09",
    domain_warnings: list[str] | None = None,
) -> dict:
    """Tinh toan S0, S1, M1, M2(Cap=2) va lap chi muc tra cuu nhanh trong RAM."""
    t0 = time.perf_counter()
    rss_before = _get_process_rss_mb()

    scored = compute_scores(clean_df, snapshot_utc, base_cfg)
    s0_r = rank_dataframe(scored, "freshness_score", "rank")
    s1_r = rank_dataframe(scored, "priority_score", "rank")
    m1_r = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
    m2_r = rerank_diversity(m1_r, max_per_host=2)

    # Tinh L2 norms tren tap features de IOC Analyzer hien thi dung phep tinh TOPSIS
    feat_df = extract_m1_features(m1_r)
    active_cols = [c for c, w in m1_weights.items() if float(w) > 0.0 and c in feat_df.columns]
    l2_norms = {
        c: float(np.sqrt(np.sum(feat_df[c].to_numpy(dtype=np.float64) ** 2)))
        for c in M1_FEATURE_SPECS.keys()
    }
    ideal_pos: dict[str, float] = {}
    ideal_neg: dict[str, float] = {}
    for c in active_cols:
        norm_val = l2_norms[c]
        w_val = float(m1_weights.get(c, 0.0))
        if norm_val > 1e-15:
            v_col = (feat_df[c].to_numpy(dtype=np.float64) / norm_val) * w_val
            ideal_pos[c] = float(np.max(v_col))
            ideal_neg[c] = float(np.min(v_col))
        else:
            ideal_pos[c] = 0.0
            ideal_neg[c] = 0.0

    # Hop nhat thong tin rank S0, S1, M1, M2 vao bang chinh (thu tu theo M1)
    master = m1_r.copy()
    id_str = master["id"].astype(str)
    master["rank_M1"] = master["rank"].astype(int)
    master["rank_S0"] = master["id"].map(dict(zip(s0_r["id"], s0_r["rank"].astype(int))))
    master["rank_S1"] = master["id"].map(dict(zip(s1_r["id"], s1_r["rank"].astype(int))))
    master["rank_M2"] = master["id"].map(dict(zip(m2_r["id"], m2_r["rank"].astype(int))))
    master["search_blob"] = (
        id_str
        + " "
        + master["url"].astype(str).str.lower()
        + " "
        + master["host_offline"].astype(str).str.lower()
        + " "
        + master["tags_clean"].astype(str).str.lower()
        + " "
        + master["reporter_clean"].astype(str).str.lower()
    )

    # Gan trang thai Anomaly & Evidence (chi 100 IOC audit co verdict; con lai NOT_CHECKED)
    if anomalies_df is not None and not anomalies_df.empty:
        anom_map = dict(zip(anomalies_df["id"].astype(str), anomalies_df["anomaly_reason"].astype(str)))
        master["anomaly_reason"] = id_str.map(anom_map).fillna("")
    else:
        master["anomaly_reason"] = ""

    if audit_df is not None and not audit_df.empty:
        ev_verdict = dict(zip(audit_df["id"].astype(str), audit_df["verdict"].astype(str)))
        ev_source = dict(zip(audit_df["id"].astype(str), audit_df["verification_source"].astype(str)))
        ev_reason = dict(zip(audit_df["id"].astype(str), audit_df["evidence_reason"].astype(str)))
        ev_stratum = dict(zip(audit_df["id"].astype(str), audit_df["stratum_source"].astype(str)))
        master["evidence_verdict"] = id_str.map(ev_verdict).fillna("NOT_CHECKED")
        master["evidence_source"] = id_str.map(ev_source).fillna("NONE")
        master["evidence_reason"] = id_str.map(ev_reason).fillna("Chua kiem chung doc lap")
        master["evidence_stratum"] = id_str.map(ev_stratum).fillna("")
    else:
        master["evidence_verdict"] = "NOT_CHECKED"
        master["evidence_source"] = "NONE"
        master["evidence_reason"] = "Chua kiem chung doc lap"
        master["evidence_stratum"] = ""

    id_to_pos = {iid: idx for idx, iid in enumerate(id_str)}
    url_to_pos = {u.lower(): idx for idx, u in enumerate(master["url"].astype(str))}

    elapsed = round(time.perf_counter() - t0, 4)
    rss_after = _get_process_rss_mb()
    df_mb = float(master.memory_usage(deep=False).sum()) / (1024 * 1024)
    peak_ram_mb = round(max(rss_after - rss_before, df_mb), 2)

    return {
        "master": master,
        "s0_r": s0_r,
        "s1_r": s1_r,
        "m1_r": m1_r,
        "m2_r": m2_r,
        "id_to_pos": id_to_pos,
        "url_to_pos": url_to_pos,
        "snapshot_utc": snapshot_utc,
        "base_cfg": base_cfg,
        "m1_weights": m1_weights,
        "l2_norms": l2_norms,
        "ideal_pos": ideal_pos,
        "ideal_neg": ideal_neg,
        "active_cols": active_cols,
        "is_sandbox": is_sandbox,
        "weights_mode": weights_mode,
        "domain_warnings": domain_warnings or [],
        "build_sec": elapsed,
        "peak_ram_mb": peak_ram_mb,
        "total_rows": int(len(master)),
        "unique_hosts": int(master["host_offline"].nunique()),
        "anomaly_rows": int((master["anomaly_reason"] != "").sum()),
    }


class IOCLabEngine:
    """Quan ly standard_cache (bat bien) va sandbox_cache (co lap, thread-safe)."""

    def __init__(self, base_dir: Path = BASE_DIR) -> None:
        self.base_dir = base_dir
        self.fr_dir = base_dir / "final_research"
        self._lock = threading.RLock()
        self._standard_bundle: dict | None = None
        self._sandbox_bundle: dict | None = None
        self._active_mode: str = "standard"

    def ensure_standard_loaded(self) -> dict:
        with self._lock:
            if self._standard_bundle is None:
                manifest = json.loads((self.base_dir / "results" / "manifest.json").read_text(encoding="utf-8"))
                base_cfg = load_scoring_config(self.base_dir / "config" / "scoring_config.json")
                model_cfg = json.loads((self.fr_dir / "models" / "model_config.json").read_text(encoding="utf-8"))
                m1_weights = model_cfg["m1_entropy_fit_dev"]["weights"]
                clean_df = pd.read_csv(self.base_dir / "data" / "urlhaus_clean.csv", dtype=str, keep_default_na=False)
                anom_df = pd.read_csv(self.base_dir / "results" / "01_anomaly_cases.csv", dtype=str, keep_default_na=False)
                audit_df = pd.read_csv(self.fr_dir / "audit" / "stratified_audit_100_ioc.csv", dtype=str, keep_default_na=False)
                self._standard_bundle = _build_dataset_bundle(
                    clean_df=clean_df,
                    snapshot_utc=manifest["snapshot_utc"],
                    base_cfg=base_cfg,
                    m1_weights=m1_weights,
                    anomalies_df=anom_df,
                    audit_df=audit_df,
                    is_sandbox=False,
                    weights_mode="frozen_dev_2026_10_09",
                )
            return self._standard_bundle

    def get_active_bundle(self) -> dict:
        with self._lock:
            std = self.ensure_standard_loaded()
            if self._active_mode == "sandbox" and self._sandbox_bundle is not None:
                return self._sandbox_bundle
            return std

    def switch_to_standard(self) -> dict:
        with self._lock:
            self._active_mode = "standard"
            self._sandbox_bundle = None
            return self.ensure_standard_loaded()

    def import_sandbox_csv(
        self,
        raw_bytes: bytes,
        snapshot_utc_input: str = "",
        refit_entropy: bool = False,
    ) -> dict:
        """
        Import CSV thu nghiem vao sandbox_cache (KHONG sua standard_cache hay du lieu goc).
        Khong suy dien snapshot_utc tu max(dateadded); bat buoc co header '# Last updated:' hoac snapshot_utc_input.
        """
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise ValueError(f"File vuot qua gioi han {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("File CSV khong phai encoding UTF-8 hop le.") from exc

        # Tim snapshot_utc tu header '# Last updated:' neu co
        header_snap = None
        lines = text.splitlines()
        skip_rows = 0
        for idx, line in enumerate(lines[:30]):
            s = line.strip()
            if s.startswith("#"):
                m = re.search(r"Last updated:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{2}:[0-9]{2}:[0-9]{2})", s)
                if m:
                    header_snap = pd.to_datetime(m.group(1), utc=True).isoformat()
                if "id,dateadded,url" in s:
                    skip_rows = idx
                    break
            elif "id,dateadded,url" in s:
                skip_rows = idx
                break

        snap_str = (snapshot_utc_input or "").strip() or header_snap
        if not snap_str:
            raise ValueError(
                "Thieu snapshot_utc tin cay (khong co '# Last updated:' trong header va khong nhap snapshot_utc). "
                "Khong tu suy dien snapshot_utc tu max(dateadded)."
            )
        try:
            snap_dt = pd.to_datetime(snap_str, utc=True)
            if pd.isna(snap_dt):
                raise ValueError("Invalid snapshot_utc")
            snap_iso = snap_dt.isoformat()
        except Exception as exc:
            raise ValueError(f"snapshot_utc khong hop le: {snap_str}") from exc

        df = pd.read_csv(io.StringIO(text), skiprows=skip_rows, dtype=str, keep_default_na=False)
        df.columns = [c.lstrip("# ").strip() for c in df.columns]
        missing_cols = [c for c in EXPECTED_IMPORT_COLS if c not in df.columns]
        if missing_cols:
            raise ValueError(f"Thieu cot schema bat buoc: {missing_cols}")
        if len(df) == 0:
            raise ValueError("File CSV khong co dong du lieu nao.")
        if len(df) > MAX_IMPORT_ROWS:
            raise ValueError(f"So dong ({len(df)}) vuot qua gioi han {MAX_IMPORT_ROWS}.")

        for col in EXPECTED_IMPORT_COLS:
            s_col = df[col].astype(str).str.strip()
            if int((s_col.str.len() > MAX_FIELD_LEN).sum()) > 0:
                raise ValueError(f"Cot '{col}' co gia tri vuot qua {MAX_FIELD_LEN} ky tu.")
            df[col] = s_col

        df["dateadded_utc"] = pd.to_datetime(df["dateadded"], utc=True, errors="coerce")
        df["last_online_raw_clean"] = df["last_online"].replace({"None": "", "none": "", "NULL": "", "null": ""})
        df["last_online_utc"] = pd.to_datetime(df["last_online_raw_clean"], utc=True, errors="coerce")

        # Phat hien anomaly cho sandbox
        anom_reasons = pd.Series("", index=df.index)
        for mask, r_txt in [
            (df["url"] == "", "missing_url"),
            ((df["url"] != "") & (~df["url"].str.lower().str.match(r"^https?://")), "non_http_scheme"),
            (df["dateadded_utc"].isna(), "invalid_dateadded"),
            (df["last_online_utc"].notna() & (df["last_online_utc"] > snap_dt), "last_online_after_snapshot"),
            (df["dateadded_utc"].notna() & df["last_online_utc"].notna() & (df["last_online_utc"] < df["dateadded_utc"]), "last_online_before_dateadded"),
        ]:
            anom_reasons = anom_reasons.where(~mask, anom_reasons.apply(lambda s: f"{s}; {r_txt}" if s else r_txt))

        anom_df = df.loc[anom_reasons != "", ["id"]].copy()
        anom_df["anomaly_reason"] = anom_reasons[anom_reasons != ""]

        valid_df = df.loc[(df["url"] != "") & df["dateadded_utc"].notna()].copy()
        if valid_df.empty:
            raise ValueError("Khong con dong hop le nao sau khi kiem tra URL va dateadded.")

        valid_df["url_status_clean"] = valid_df["url_status"].str.lower().replace({"": "unknown", "none": "unknown"})
        valid_df["threat_clean"] = valid_df["threat"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
        valid_df["tags_clean"] = valid_df["tags"].replace({"None": "", "none": "", "null": ""})
        valid_df["reporter_clean"] = valid_df["reporter"].replace({"": "unknown", "None": "unknown", "none": "unknown"})
        valid_df["host_offline"] = valid_df["url"].apply(_extract_host)
        valid_df = valid_df.sort_values(by=["dateadded_utc", "id"], ascending=[False, False], kind="mergesort")
        valid_df = valid_df.drop_duplicates(subset=["url"], keep="first").reset_index(drop=True)

        std = self.ensure_standard_loaded()
        base_cfg = std["base_cfg"]
        weights = std["m1_weights"]
        w_mode = "frozen_dev_2026_10_09"
        warnings: list[str] = []

        # Kiem tra domain shift so voi snapshot chuan
        scored_tmp = compute_scores(valid_df, snap_iso, base_cfg)
        feat_tmp = extract_m1_features(scored_tmp)
        if float(feat_tmp["provenance_score"].std(ddof=0)) > 1e-6:
            warnings.append("Domain shift: provenance_score co phuong sai > 0 (khac tap 2026-10-09 von co w=0).")
        if refit_entropy and len(feat_tmp) >= 4:
            dev_sub = feat_tmp.sample(frac=0.5, random_state=42)
            weights = fit_entropy_weights(dev_sub, M1_FEATURE_SPECS)["weights"]
            w_mode = "SANDBOX_REFIT_ENTROPY_50PCT"

        with self._lock:
            self._sandbox_bundle = _build_dataset_bundle(
                clean_df=valid_df,
                snapshot_utc=snap_iso,
                base_cfg=base_cfg,
                m1_weights=weights,
                anomalies_df=anom_df,
                audit_df=None,
                is_sandbox=True,
                weights_mode=w_mode,
                domain_warnings=warnings,
            )
            self._active_mode = "sandbox"
            return self._sandbox_bundle

    def query_iocs(
        self,
        q: str = "",
        status: str = "all",
        has_tags: str = "all",
        freshness_band: str = "all",
        completeness: str = "all",
        anomaly_only: bool = False,
        evidence_filter: str = "all",
        sort_by: str = "rank_M1",
        page: int = 1,
        page_size: int = 25,
    ) -> dict:
        bundle = self.get_active_bundle()
        df = bundle["master"]
        mask = pd.Series(True, index=df.index)

        if q.strip():
            needle = q.strip().lower()
            mask &= df["search_blob"].str.contains(needle, regex=False, na=False)
        if status in ("online", "offline", "unknown"):
            mask &= df["url_status_clean"] == status
        if has_tags == "yes":
            mask &= df["tag_count"].astype(int) > 0
        elif has_tags == "no":
            mask &= df["tag_count"].astype(int) == 0
        if freshness_band == "high":
            mask &= df["freshness_score"].astype(float) >= 0.8
        elif freshness_band == "mid":
            fs = df["freshness_score"].astype(float)
            mask &= (fs >= 0.3) & (fs < 0.8)
        elif freshness_band == "low":
            mask &= df["freshness_score"].astype(float) < 0.3
        if completeness == "complete":
            mask &= (df["tag_count"].astype(int) > 0) & (df["has_last_online"].astype(int) == 1)
        elif completeness == "partial":
            mask &= (df["tag_count"].astype(int) == 0) | (df["has_last_online"].astype(int) == 0)
        if anomaly_only:
            mask &= df["anomaly_reason"] != ""
        if evidence_filter in ("supported", "inconclusive", "NOT_CHECKED"):
            mask &= df["evidence_verdict"] == evidence_filter

        filtered = df.loc[mask]
        if sort_by in ("rank_S0", "rank_S1", "rank_M1", "rank_M2"):
            filtered = filtered.sort_values(by=sort_by, ascending=True, kind="mergesort")

        total_matched = int(len(filtered))
        page_size = max(1, min(100, int(page_size)))
        total_pages = max(1, (total_matched + page_size - 1) // page_size)
        page = max(1, min(total_pages, int(page)))
        start = (page - 1) * page_size
        slice_df = filtered.iloc[start : start + page_size]

        cols = [
            "id", "url", "host_offline", "age_days", "freshness_score",
            "url_status_clean", "tags_clean", "tag_count", "has_last_online",
            "threat_clean", "reporter_clean", "priority_score", "m1_score",
            "rank_S0", "rank_S1", "rank_M1", "rank_M2", "anomaly_reason",
            "evidence_verdict", "evidence_source", "evidence_reason",
        ]
        records = slice_df[cols].to_dict(orient="records")
        for r in records:
            r["url_defanged"] = defang_url(str(r.pop("url", "")))
        return {
            "total_dataset": bundle["total_rows"],
            "total_matched": total_matched,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "is_sandbox": bundle["is_sandbox"],
            "snapshot_utc": bundle["snapshot_utc"],
            "items": records,
        }

    def analyze_ioc(self, ioc_id: str) -> dict:
        bundle = self.get_active_bundle()
        pos = bundle["id_to_pos"].get(str(ioc_id).strip())
        if pos is None:
            raise KeyError(f"Khong tim thay IOC id={ioc_id}")

        row = bundle["master"].iloc[pos]
        w_m1 = bundle["m1_weights"]
        w_s1 = bundle["base_cfg"]["weights"]
        norms = bundle["l2_norms"]

        feats = {
            "freshness_score": float(row["freshness_score"]),
            "status_score": float(row["status_score"]),
            "tags_score": float(row["tags_score"]),
            "has_last_online": float(row["has_last_online"]),
            "provenance_score": float(row["provenance_score"]),
        }
        s1_terms = {
            "freshness_score": round(float(w_s1["freshness"]) * feats["freshness_score"], 6),
            "status_score": round(float(w_s1["status"]) * feats["status_score"], 6),
            "tags_score": round(float(w_s1["tags"]) * feats["tags_score"], 6),
            "provenance_score": round(float(w_s1["provenance"]) * feats["provenance_score"], 6),
        }
        m1_steps = []
        for f_name, val in feats.items():
            norm_val = norms.get(f_name, 0.0)
            z_ij = (val / norm_val) if norm_val > 1e-15 else 0.0
            w_val = float(w_m1.get(f_name, 0.0))
            m1_steps.append({
                "feature": f_name,
                "raw_value": round(val, 6),
                "l2_norm": round(norm_val, 4),
                "normalized_z": round(z_ij, 6),
                "entropy_weight": round(w_val, 6),
                "weighted_v": round(w_val * z_ij, 6),
            })

        return {
            "id": str(row["id"]),
            "url_defanged": defang_url(str(row["url"])),
            "host_offline": str(row["host_offline"]),
            "dateadded_utc": str(row["dateadded_utc"]),
            "age_days": float(row["age_days"]),
            "url_status": str(row["url_status_clean"]),
            "tags_clean": str(row["tags_clean"]),
            "reporter": str(row["reporter_clean"]),
            "anomaly_reason": str(row["anomaly_reason"]),
            "evidence_verdict": str(row["evidence_verdict"]),
            "evidence_source": str(row["evidence_source"]),
            "evidence_reason": str(row["evidence_reason"]),
            "scores": {
                "freshness_s0": float(row["freshness_score"]),
                "priority_s1": float(row["priority_score"]),
                "topsis_m1": float(row["m1_score"]),
            },
            "ranks": {
                "S0": int(row["rank_S0"]),
                "S1": int(row["rank_S1"]),
                "M1": int(row["rank_M1"]),
                "M2": int(row["rank_M2"]),
            },
            "s1_breakdown": s1_terms,
            "m1_breakdown": m1_steps,
            "weights_mode": bundle["weights_mode"],
        }

    def recompute_m2(self, top_k: int = 100, max_per_host: int = 2) -> dict:
        t0 = time.perf_counter()
        bundle = self.get_active_bundle()
        top_k = max(5, min(1000, int(top_k)))
        max_per_host = max(1, min(20, int(max_per_host)))

        m1_r = bundle["m1_r"]
        m2_new = rerank_diversity(m1_r, max_per_host=max_per_host)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        m1_top = m1_r.head(top_k)
        m2_top = m2_new.head(top_k)
        m1_ids = set(m1_top["id"].astype(str))
        m2_ids = set(m2_top["id"].astype(str))

        m2_rank_map = dict(zip(m2_new["id"].astype(str), m2_new["rank"].astype(int)))
        m1_rank_map = dict(zip(m1_r["id"].astype(str), m1_r["rank"].astype(int)))

        dropped = m1_top[~m1_top["id"].astype(str).isin(m2_ids)].head(25)
        added = m2_top[~m2_top["id"].astype(str).isin(m1_ids)].head(25)

        def _fmt_rows(sub_df: pd.DataFrame) -> list[dict]:
            out = []
            for _, r in sub_df.iterrows():
                cid = str(r["id"])
                out.append({
                    "id": cid,
                    "url_defanged": defang_url(str(r["url"])),
                    "host_offline": str(r["host_offline"]),
                    "freshness_score": float(r["freshness_score"]),
                    "tags_clean": str(r["tags_clean"]),
                    "rank_M1": int(m1_rank_map[cid]),
                    "rank_M2": int(m2_rank_map[cid]),
                })
            return out

        return {
            "top_k": top_k,
            "max_per_host": max_per_host,
            "elapsed_ms": elapsed_ms,
            "metrics": {
                "m1_unique_hosts": int(m1_top["host_offline"].nunique()),
                "m2_unique_hosts": int(m2_top["host_offline"].nunique()),
                "m1_mean_freshness": round(float(m1_top["freshness_score"].mean()), 6),
                "m2_mean_freshness": round(float(m2_top["freshness_score"].mean()), 6),
                "m1_tags_cov": round(float((m1_top["tag_count"].astype(int) > 0).mean()), 4),
                "m2_tags_cov": round(float((m2_top["tag_count"].astype(int) > 0).mean()), 4),
                "m1_online_ratio": round(float((m1_top["url_status_clean"] == "online").mean()), 4),
                "m2_online_ratio": round(float((m2_top["url_status_clean"] == "online").mean()), 4),
            },
            "kept_count": int(len(m1_ids.intersection(m2_ids))),
            "dropped_count": int(len(m1_ids - m2_ids)),
            "added_count": int(len(m2_ids - m1_ids)),
            "dropped_sample": _fmt_rows(dropped),
            "added_sample": _fmt_rows(added),
            "top_preview": _fmt_rows(m2_top.head(20)),
        }

    def export_safe_csv(self, model: str = "M1", top_k: int = 100) -> str:
        bundle = self.get_active_bundle()
        top_k = max(1, min(1000, int(top_k)))
        key_map = {"S0": "s0_r", "S1": "s1_r", "M1": "m1_r", "M2": "m2_r"}
        df_src = bundle[key_map.get(model, "m1_r")].head(top_k).copy()

        out_df = pd.DataFrame({
            "rank": df_src["rank"],
            "id": df_src["id"].map(_sanitize_excel_value),
            "url_defanged": df_src["url"].astype(str).map(defang_url).map(_sanitize_excel_value),
            "host_offline": df_src["host_offline"].map(_sanitize_excel_value),
            "age_days": df_src["age_days"],
            "freshness_score": df_src["freshness_score"],
            "status": df_src["url_status_clean"].map(_sanitize_excel_value),
            "tags": df_src["tags_clean"].map(_sanitize_excel_value),
            "reporter": df_src["reporter_clean"].map(_sanitize_excel_value),
        })
        return out_df.to_csv(index=False)

    def lookup_ioc(self, raw_query: str) -> dict:
        """Chuan hoa an toan va tim exact match trong toan bo snapshot hien tai."""
        input_type, norm_val, norm_defanged = _normalize_ioc_query(raw_query)
        bundle = self.get_active_bundle()
        master = bundle["master"]

        pos: int | None = None
        host_match_count = 0

        if input_type == "url":
            pos = bundle["url_to_pos"].get(norm_val)
            if pos is None:
                alt = norm_val.rstrip("/") if norm_val.endswith("/") else f"{norm_val}/"
                pos = bundle["url_to_pos"].get(alt)
        else:
            matches = master.index[master["host_offline"].astype(str).str.lower() == norm_val]
            host_match_count = int(len(matches))
            if host_match_count > 0:
                pos = int(matches[0])

        if pos is None:
            return {
                "status": "NOT_FOUND",
                "input_type": input_type,
                "normalized_value": norm_val,
                "normalized_defanged": norm_defanged,
                "snapshot_utc": bundle["snapshot_utc"],
                "total_searched": bundle["total_rows"],
            }

        row = master.iloc[pos]
        missing_meta = []
        if int(row["tag_count"]) == 0:
            missing_meta.append("tags")
        if int(row["has_last_online"]) == 0:
            missing_meta.append("last_online")

        return {
            "status": "FOUND",
            "input_type": input_type,
            "normalized_defanged": norm_defanged,
            "host_match_count": host_match_count if input_type != "url" else 1,
            "id": str(row["id"]),
            "url_defanged": defang_url(str(row["url"])),
            "host_offline": str(row["host_offline"]),
            "age_days": round(float(row["age_days"]), 4),
            "url_status": str(row["url_status_clean"]),
            "tags_clean": str(row["tags_clean"]),
            "reporter": str(row["reporter_clean"]),
            "scores": {
                "freshness_s0": round(float(row["freshness_score"]), 6),
                "priority_s1": round(float(row["priority_score"]), 6),
                "topsis_m1": round(float(row["m1_score"]), 6),
            },
            "ranks": {
                "S0": int(row["rank_S0"]),
                "S1": int(row["rank_S1"]),
                "M1": int(row["rank_M1"]),
                "M2": int(row["rank_M2"]),
            },
            "data_quality": {
                "completeness": "complete" if not missing_meta else "partial",
                "missing_fields": missing_meta,
                "anomaly_reason": str(row["anomaly_reason"]),
            },
            "evidence": {
                "verdict": str(row["evidence_verdict"]),
                "source": str(row["evidence_source"]),
                "reason": str(row["evidence_reason"]),
            },
            "snapshot_utc": bundle["snapshot_utc"],
            "weights_mode": bundle["weights_mode"],
        }

    def evaluate_new_ioc_sandbox(
        self,
        ioc_input: str,
        dateadded: str = "",
        url_status: str = "",
        tags: str = "",
        last_online: str = "",
        snapshot_utc: str = "",
    ) -> dict:
        """Danh gia thu 1 IOC moi trong Sandbox voi metadata hop le; thieu metadata -> INSUFFICIENT_DATA."""
        input_type, norm_val, norm_defanged = _normalize_ioc_query(ioc_input)

        missing_fields: list[str] = []
        date_str = str(dateadded or "").strip()
        snap_str = str(snapshot_utc or "").strip()
        status_str = str(url_status or "").strip().lower()
        tags_str = str(tags or "").strip()
        last_on_str = str(last_online or "").strip()

        if not date_str:
            missing_fields.append("dateadded")
        if not snap_str:
            missing_fields.append("snapshot_utc")
        if status_str not in ("online", "offline"):
            missing_fields.append("url_status (online/offline)")

        if missing_fields:
            return {
                "status": "INSUFFICIENT_DATA",
                "input_type": input_type,
                "normalized_defanged": norm_defanged,
                "missing_fields": missing_fields,
                "message": f"Thiếu metadata bắt buộc ({', '.join(missing_fields)}); không tự tạo điểm, timestamp hoặc bằng chứng.",
            }

        date_dt = pd.to_datetime(date_str, utc=True, errors="coerce")
        snap_dt = pd.to_datetime(snap_str, utc=True, errors="coerce")
        if pd.isna(date_dt) or pd.isna(snap_dt):
            return {
                "status": "INSUFFICIENT_DATA",
                "input_type": input_type,
                "normalized_defanged": norm_defanged,
                "missing_fields": ["dateadded/snapshot_utc UTC hợp lệ"],
                "message": "Định dạng thời gian dateadded hoặc snapshot_utc không hợp lệ (yêu cầu UTC ISO-8601).",
            }

        last_on_dt = pd.to_datetime(last_on_str, utc=True, errors="coerce") if last_on_str else pd.NaT
        if last_on_str and pd.isna(last_on_dt):
            return {
                "status": "INSUFFICIENT_DATA",
                "input_type": input_type,
                "normalized_defanged": norm_defanged,
                "missing_fields": ["last_online UTC hợp lệ"],
                "message": "Định dạng last_online không hợp lệ.",
            }

        url_for_eval = norm_val if input_type == "url" else f"http://{norm_val}/"
        host_for_eval = _extract_host(url_for_eval) if input_type == "url" else norm_val
        snap_iso = snap_dt.isoformat()

        one_df = pd.DataFrame([{
            "id": "sandbox_eval_1",
            "dateadded": date_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "dateadded_utc": date_dt,
            "url": url_for_eval,
            "url_status": status_str,
            "url_status_clean": status_str,
            "last_online": last_on_dt.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(last_on_dt) else "",
            "last_online_utc": last_on_dt,
            "threat": "malware_download",
            "threat_clean": "malware_download",
            "tags": tags_str,
            "tags_clean": tags_str,
            "urlhaus_link": "",
            "reporter": "sandbox_manual",
            "reporter_clean": "sandbox_manual",
            "host_offline": host_for_eval,
        }])

        std = self.ensure_standard_loaded()
        scored_one = compute_scores(one_df, snap_iso, std["base_cfg"])
        feat_one = extract_m1_features(scored_one).iloc[0]

        w_m1 = std["m1_weights"]
        norms = std["l2_norms"]
        ipos = std["ideal_pos"]
        ineg = std["ideal_neg"]

        d_pos_sq = 0.0
        d_neg_sq = 0.0
        for col in std["active_cols"]:
            norm_v = norms.get(col, 0.0)
            z_ij = (float(feat_one[col]) / norm_v) if norm_v > 1e-15 else 0.0
            v_ij = float(w_m1.get(col, 0.0)) * z_ij
            d_pos_sq += (v_ij - ipos[col]) ** 2
            d_neg_sq += (v_ij - ineg[col]) ** 2

        d_pos = float(np.sqrt(d_pos_sq))
        d_neg = float(np.sqrt(d_neg_sq))
        topsis_m1 = (d_neg / (d_pos + d_neg)) if (d_pos + d_neg) > 1e-15 else 0.0

        row_s = scored_one.iloc[0]
        missing_opt = []
        if not tags_str:
            missing_opt.append("tags")
        if pd.isna(last_on_dt):
            missing_opt.append("last_online")

        anom = []
        if date_dt > snap_dt:
            anom.append("dateadded_after_snapshot")
        if pd.notna(last_on_dt) and last_on_dt > snap_dt:
            anom.append("last_online_after_snapshot")
        if pd.notna(last_on_dt) and last_on_dt < date_dt:
            anom.append("last_online_before_dateadded")

        return {
            "status": "SANDBOX_EVALUATED",
            "input_type": input_type,
            "normalized_defanged": norm_defanged,
            "host_offline": host_for_eval,
            "age_days": round(float(row_s["age_days"]), 4),
            "url_status": status_str,
            "tags_clean": tags_str,
            "scores": {
                "freshness_s0": round(float(row_s["freshness_score"]), 6),
                "priority_s1": round(float(row_s["priority_score"]), 6),
                "topsis_m1": round(float(topsis_m1), 6),
            },
            "data_quality": {
                "completeness": "complete" if not missing_opt else "partial",
                "missing_fields": missing_opt,
                "anomaly_reason": "; ".join(anom),
            },
            "evidence": {
                "verdict": "NOT_CHECKED",
                "source": "NONE",
                "reason": "IOC mới đánh giá thử trên Sandbox; không truy vấn API bên ngoài.",
            },
            "snapshot_utc": snap_iso,
            "weights_mode": f"SANDBOX_REF_{std['weights_mode']}",
        }
