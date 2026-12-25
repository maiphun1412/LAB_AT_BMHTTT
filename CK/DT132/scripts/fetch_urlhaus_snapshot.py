"""
DT132 - Script thu thap snapshot URLhaus online doc lap (khong tu dong chay trong pipeline offline).
Ho tro:
1. Tai CSV dump cong khai cua URLhaus (https://urlhaus.abuse.ch/downloads/csv/)
2. Hoac goi URLhaus API v1 neu co bien moi truong URLHAUS_AUTH_KEY (khong doc/sua .env).

Su dung:
    python scripts/fetch_urlhaus_snapshot.py --mode csv --out-dir data/snapshots
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import ssl
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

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

URLHAUS_CSV_ZIP_URL = "https://urlhaus.abuse.ch/downloads/csv/"
URLHAUS_API_RECENT_URL = "https://urlhaus-api.abuse.ch/v1/urls/recent/"
URLHAUS_CSV_V2_TEMPLATE = "https://urlhaus-api.abuse.ch/v2/files/exports/{auth_key}/recent.csv"
TERMS_URL = "https://urlhaus.abuse.ch/api/"


def _mask_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "<REDACTED_AUTH_KEY>")
    return text


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_csv_snapshot(out_dir: Path, timeout: int = 60) -> dict:
    """Tai URLhaus CSV dump (ZIP) va giai nen ra file CSV kem metadata SHA-256."""
    out_dir.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        URLHAUS_CSV_ZIP_URL,
        headers={"User-Agent": "DT132-Academic-Research/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        raw_zip = resp.read()

    fetch_utc = datetime.now(timezone.utc)
    ts_tag = fetch_utc.strftime("%Y%m%dT%H%M%SZ")
    csv_bytes = None
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        for name in zf.namelist():
            if name.lower().endswith(".csv") or "csv" in name.lower():
                csv_bytes = zf.read(name)
                break
    if csv_bytes is None:
        raise ValueError("Khong tim thay file CSV ben trong goi ZIP tu URLhaus.")

    csv_path = out_dir / f"urlhaus_snapshot_{ts_tag}.csv"
    csv_path.write_bytes(csv_bytes)

    meta = {
        "source_url": URLHAUS_CSV_ZIP_URL,
        "terms_of_use": TERMS_URL,
        "fetch_timestamp_utc": fetch_utc.isoformat(),
        "zip_sha256": sha256_bytes(raw_zip),
        "csv_sha256": sha256_bytes(csv_bytes),
        "csv_file": str(csv_path),
        "size_bytes": len(csv_bytes),
    }
    meta_path = out_dir / f"urlhaus_snapshot_{ts_tag}.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def fetch_api_recent(out_dir: Path, timeout: int = 30, env_path: Path | None = None) -> dict:
    """Goi URLhaus API v1 /urls/recent/ (yeu cau URLHAUS_AUTH_KEY trong env hoac .env)."""
    load_env_config(env_path)
    auth_key = os.environ.get("URLHAUS_AUTH_KEY", "").strip()
    if not auth_key:
        raise RuntimeError(
            "BLOCKED: Thieu bien moi truong URLHAUS_AUTH_KEY de goi URLhaus API. "
            "Khong tu sua .env; vui long thiet lap URLHAUS_AUTH_KEY thu cong hoac dung --mode csv."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        URLHAUS_API_RECENT_URL,
        headers={
            "Auth-Key": auth_key,
            "User-Agent": "DT132-Academic-Research/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        payload = resp.read()

    fetch_utc = datetime.now(timezone.utc)
    ts_tag = fetch_utc.strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"urlhaus_api_recent_{ts_tag}.json"
    json_path.write_bytes(payload)

    parsed = json.loads(payload.decode("utf-8", errors="replace"))
    urls_list = parsed.get("urls", []) if isinstance(parsed, dict) else []
    schema_cols = sorted(list(urls_list[0].keys())) if urls_list and isinstance(urls_list[0], dict) else []

    meta = {
        "source_url": URLHAUS_API_RECENT_URL,
        "terms_of_use": TERMS_URL,
        "fetch_timestamp_utc": fetch_utc.isoformat(),
        "query_status": parsed.get("query_status") if isinstance(parsed, dict) else None,
        "ioc_count": len(urls_list),
        "schema_columns": schema_cols,
        "json_sha256": sha256_bytes(payload),
        "json_file": str(json_path),
        "size_bytes": len(payload),
    }
    meta_path = out_dir / f"urlhaus_api_recent_{ts_tag}.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def fetch_csv_v2_recent(out_dir: Path, timeout: int = 60, env_path: Path | None = None) -> dict:
    """Tai URLhaus CSV Export v2 (/v2/files/exports/{AUTH_KEY}/recent.csv), an toan tuyet doi khong lo key."""
    load_env_config(env_path)
    auth_key = os.environ.get("URLHAUS_AUTH_KEY", "").strip()
    if not auth_key:
        raise RuntimeError("BLOCKED: Thieu bien moi truong URLHAUS_AUTH_KEY trong env hoac .env.")

    out_dir.mkdir(parents=True, exist_ok=True)
    url = URLHAUS_CSV_V2_TEMPLATE.format(auth_key=auth_key)
    masked_url = URLHAUS_CSV_V2_TEMPLATE.format(auth_key="<REDACTED_AUTH_KEY>")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "DT132-Academic-Research/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
            csv_bytes = resp.read()
    except urllib.error.HTTPError as exc:
        body_snippet = ""
        try:
            body_snippet = _mask_secret(exc.read().decode("utf-8", errors="replace")[:300], auth_key)
        except Exception:
            pass
        raise RuntimeError(
            f"HTTP {exc.code} {exc.reason} tai {masked_url}"
            + (f" | response: {body_snippet}" if body_snippet else "")
        ) from None
    except Exception as exc:
        raise RuntimeError(_mask_secret(str(exc), auth_key)) from None

    fetch_utc = datetime.now(timezone.utc)
    ts_tag = fetch_utc.strftime("%Y%m%dT%H%M%SZ")
    csv_path = out_dir / f"urlhaus_v2_recent_{ts_tag}.csv"
    csv_path.write_bytes(csv_bytes)

    meta = {
        "source_url": masked_url,
        "terms_of_use": TERMS_URL,
        "fetch_timestamp_utc": fetch_utc.isoformat(),
        "csv_sha256": sha256_bytes(csv_bytes),
        "csv_file": str(csv_path),
        "size_bytes": len(csv_bytes),
    }
    meta_path = out_dir / f"urlhaus_v2_recent_{ts_tag}.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 - Thu thap snapshot URLhaus online")
    parser.add_argument(
        "--mode",
        choices=["csv", "api", "csv_v2"],
        default="csv_v2",
        help="Nguon thu thap: csv_v2 (export v2 recent.csv), api (v1 recent), hoac csv (dump cu)",
    )
    parser.add_argument("--out-dir", default="data/snapshots", help="Thu muc luu snapshot")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    try:
        if args.mode == "csv":
            meta = fetch_csv_snapshot(out_dir)
        elif args.mode == "api":
            meta = fetch_api_recent(out_dir)
        else:
            meta = fetch_csv_v2_recent(out_dir)
        print(json.dumps(meta, indent=2, ensure_ascii=False))
    except (urllib.error.URLError, RuntimeError, ValueError) as exc:
        print(f"[ERROR] {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
