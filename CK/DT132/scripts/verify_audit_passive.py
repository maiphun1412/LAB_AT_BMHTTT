"""
DT132 - Quy trinh xac minh thu dong 100 IOC phan tang qua nguon doc lap hop le (VirusTotal / ThreatFox).

NGUYEN TAC AN TOAN BAT BUOC:
1. Chi truy van bao cao DA TON TAI (VirusTotal GET /api/v3/urls/{id}, ThreatFox search_ioc).
2. KHONG gui URL de quet moi (khong goi POST /urls cua VT), KHONG truy cap truc tiep URL doc hai.
3. KHONG coi thieu ket qua (404 / no_result) la benign (contradicted); luon gan 'inconclusive'.
4. Chi tinh Precision / ty le canh bao sai khi so IOC xac minh doc lap dat nguong toi thieu;
   neu chua du ground truth, ghi ro 'NOT ESTIMABLE'.
5. Khong in hoac luu API key, khong doc/sua .env.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def load_env_config(env_path: Path | None = None) -> None:
    """Nap bien moi truong tu .env neu ton tai; uu tien env he thong (override=False)."""
    target = env_path or DEFAULT_ENV_PATH
    if target.exists():
        load_dotenv(dotenv_path=target, override=False)


def defang_to_lookup_url(defanged: str) -> str:
    """Khoi phuc chuoi URL trong bo nho chi de tinh hash/ID tra cuu API thu dong."""
    s = str(defanged or "").strip()
    if s.startswith("hxxps://"):
        s = "https://" + s[len("hxxps://") :]
    elif s.startswith("hxxp://"):
        s = "http://" + s[len("hxxp://") :]
    return s.replace("[.]", ".")


def vt_url_id(url: str) -> str:
    """Tao URL identifier cho VirusTotal API v3 (base64 urlsafe khong padding '=')."""
    return base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")


def classify_passive_verdict(vt_stats: dict | None, threatfox_hit: bool) -> tuple[str, str]:
    """
    Phan loai verdict dua tren bang chung doc lap thu dong:
    - supported: VT malicious >= 3 hoac co ban ghi khop tren ThreatFox.
    - contradicted: VT malicious == 0, suspicious == 0, harmless >= 5 va khong co ThreatFox hit.
    - inconclusive: thieu ket qua (404/not found) hoac chua du bang chung ket luan.
    """
    if threatfox_hit:
        return "supported", "ThreatFox passive search_ioc matched existing malicious IOC record."

    if vt_stats is not None:
        mal = int(vt_stats.get("malicious", 0))
        susp = int(vt_stats.get("suspicious", 0))
        harm = int(vt_stats.get("harmless", 0))
        undet = int(vt_stats.get("undetected", 0))
        if mal >= 3:
            return "supported", f"VirusTotal existing report: malicious={mal}, suspicious={susp}, harmless={harm}."
        if mal == 0 and susp == 0 and harm >= 5:
            return "contradicted", f"VirusTotal existing report: malicious=0, suspicious=0, harmless={harm}, undetected={undet}."
        return "inconclusive", f"VirusTotal existing report insufficient: malicious={mal}, suspicious={susp}, harmless={harm}."

    return "inconclusive", "No existing independent report found (not treated as benign)."


def query_virustotal_existing(
    url: str,
    api_key: str,
    timeout: int = 20,
    max_retries_429: int = 2,
    backoff_base_sec: float = 30.0,
) -> dict | None:
    """Chi truy van bao cao DA TON TAI tren VirusTotal (GET /api/v3/urls/{id}), co backoff khi 429."""
    uid = vt_url_id(url)
    for attempt in range(max_retries_429 + 1):
        req = urllib.request.Request(
            f"https://www.virustotal.com/api/v3/urls/{uid}",
            headers={"x-apikey": api_key, "User-Agent": "DT132-Academic-Research/1.0"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data.get("data", {}).get("attributes", {}).get("last_analysis_stats")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429 and attempt < max_retries_429:
                time.sleep(backoff_base_sec * (2 ** attempt))
                continue
            raise
    return None


def _is_already_verified(row: pd.Series) -> bool:
    src = str(row.get("verification_source", "")).strip()
    return bool(src) and not src.startswith("PENDING")


def query_threatfox_existing(url: str, auth_key: str, timeout: int = 20) -> bool:
    """Truy van thu dong IOC da ton tai tren ThreatFox (search_ioc)."""
    body = json.dumps({"query": "search_ioc", "search_term": url}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "DT132-Academic-Research/1.0"}
    if auth_key:
        headers["Auth-Key"] = auth_key
    req = urllib.request.Request("https://threatfox-api.abuse.ch/api/v1/", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return data.get("query_status") == "ok" and bool(data.get("data"))


def compute_actionability_metrics(audit_df: pd.DataFrame, min_resolved: int = 30) -> pd.DataFrame:
    """Chi tinh Precision/ty le canh bao sai khi so IOC co nhan xac minh doc lap >= min_resolved."""
    supported = int((audit_df["verdict"] == "supported").sum())
    contradicted = int((audit_df["verdict"] == "contradicted").sum())
    inconclusive = int((audit_df["verdict"] == "inconclusive").sum())
    resolved = supported + contradicted

    if resolved >= min_resolved:
        prec = f"{round(supported / resolved, 4)}"
        fp_rate = f"{round(contradicted / resolved, 4)}"
        note = f"Estimated from {resolved} resolved IOCs (min_resolved={min_resolved})."
    else:
        prec = "NOT ESTIMABLE"
        fp_rate = "NOT ESTIMABLE"
        note = f"Resolved={resolved} < min_resolved={min_resolved}; khong du ground truth doc lap."

    return pd.DataFrame([
        {"metric": "total_audit_sample", "value": int(len(audit_df)), "note": "Stratified 100 IOC sample"},
        {"metric": "verified_supported", "value": supported, "note": "Independent passive evidence confirms malicious"},
        {"metric": "verified_contradicted", "value": contradicted, "note": "Independent passive evidence contradicts"},
        {"metric": "inconclusive_pending", "value": inconclusive, "note": "Pending lookup or not found (never treated as benign)"},
        {"metric": "precision_sample", "value": prec, "note": note},
        {"metric": "false_positive_rate_sample", "value": fp_rate, "note": note},
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 - Xac minh thu dong 100 IOC qua VirusTotal / ThreatFox")
    parser.add_argument(
        "--audit-csv",
        default=str(Path(__file__).resolve().parent.parent / "final_research" / "audit" / "stratified_audit_100_ioc.csv"),
    )
    parser.add_argument(
        "--status-csv",
        default=str(Path(__file__).resolve().parent.parent / "final_research" / "audit" / "ground_truth_status.csv"),
    )
    parser.add_argument("--sleep-sec", type=float, default=15.5, help="Do tre giua cac request VT free tier")
    parser.add_argument("--max-items", type=int, default=100, help="So IOC toi da truy van trong 1 lan chay")
    args = parser.parse_args()

    load_env_config()
    vt_key = (os.environ.get("VT_API_KEY") or os.environ.get("VIRUSTOTAL_API_KEY") or "").strip()
    tf_key = (os.environ.get("THREATFOX_AUTH_KEY") or os.environ.get("URLHAUS_AUTH_KEY") or "").strip()

    audit_path = Path(args.audit_csv)
    status_path = Path(args.status_csv)
    audit_df = pd.read_csv(audit_path, dtype=str, keep_default_na=False)

    if not vt_key and not tf_key:
        status_df = compute_actionability_metrics(audit_df)
        status_df.to_csv(status_path, index=False, encoding="utf-8-sig")
        print(json.dumps({
            "status": "NO_API_KEYS",
            "message": "Chua co VT_API_KEY/VIRUSTOTAL_API_KEY hoac THREATFOX_AUTH_KEY trong environment. Giu nguyen trang thai inconclusive / NOT ESTIMABLE.",
            "how_to_configure": "PowerShell: $env:VT_API_KEY='<your_key>' (khong sua .env)",
            "audit_csv": str(audit_path),
            "ground_truth_status_csv": str(status_path),
        }, indent=2, ensure_ascii=False))
        return

    queried = 0
    skipped_existing = 0
    stopped_reason = "COMPLETED"

    for idx, row in audit_df.iterrows():
        if _is_already_verified(row):
            skipped_existing += 1
            continue
        if queried >= args.max_items:
            break
        lookup_url = defang_to_lookup_url(row["url_defanged"])
        try:
            vt_stats = query_virustotal_existing(lookup_url, vt_key) if vt_key else None
        except urllib.error.HTTPError as e:
            stopped_reason = f"STOPPED_VT_HTTP_{e.code}"
            break

        tf_hit = False
        tf_ok = False
        if tf_key:
            try:
                tf_hit = query_threatfox_existing(lookup_url, tf_key)
                tf_ok = True
            except urllib.error.HTTPError:
                tf_hit = False

        verdict, reason = classify_passive_verdict(vt_stats, tf_hit)

        sources = []
        if vt_key:
            sources.append("VirusTotal_v3_GET")
        if tf_ok:
            sources.append("ThreatFox_search_ioc")

        audit_df.at[idx, "verification_source"] = "+".join(sources) if sources else "NONE"
        audit_df.at[idx, "verification_date_utc"] = datetime.now(timezone.utc).isoformat()
        audit_df.at[idx, "verdict"] = verdict
        audit_df.at[idx, "evidence_reason"] = reason
        queried += 1

        # Luu checkpoint an toan sau moi IOC
        audit_df.to_csv(audit_path, index=False, encoding="utf-8-sig")
        status_df = compute_actionability_metrics(audit_df)
        status_df.to_csv(status_path, index=False, encoding="utf-8-sig")

        if vt_key and queried < args.max_items:
            time.sleep(args.sleep_sec)

    status_df = compute_actionability_metrics(audit_df)
    status_df.to_csv(status_path, index=False, encoding="utf-8-sig")
    print(json.dumps({
        "status": stopped_reason,
        "queried_new_count": queried,
        "skipped_existing_count": skipped_existing,
        "summary": status_df.to_dict(orient="records"),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
