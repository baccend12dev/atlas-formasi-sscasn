"""Pengambilan satu snapshot publik tanpa cookie atau parameter."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data/raw/formasi_raw.json"
OUT = ROOT / "output"
DB = ROOT / "data/sscasn.db"
API = "https://api-rekrutmen.bkn.go.id/portal/api/spf"
PAGE = "https://sscasn.bkn.go.id/daftar-formasi/"
COMPONENT = "https://sscasn.bkn.go.id/_astro/DaftarFormasi.muF0-Zga.js"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    Path(f.name).replace(path)


def read_payload(path):
    data = path.read_bytes()
    body = json.loads(data)
    if body.get("error") is not False or not isinstance(body.get("data"), list):
        raise ValueError("Respons BKN tidak berisi daftar formasi yang berhasil dimuat")
    return data, body


def fetch():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=RAW.parent, delete=False) as temp:
        path = Path(temp.name)
    try:
        if os.name == "nt":
            # Klien sistem yang telah teruji pada endpoint publik ini.
            env = dict(os.environ, SSCASN_DEST=str(path), SSCASN_URL=API)
            cmd = ("$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
                   "$r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 180 -Uri $env:SSCASN_URL "
                   "-OutFile $env:SSCASN_DEST -PassThru; [int]$r.StatusCode")
            status = int(subprocess.check_output(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], env=env))
        else:
            import requests
            response = requests.get(API, timeout=(15, 180))
            response.raise_for_status()
            status = response.status_code
            path.write_bytes(response.content)
        read_payload(path)
        path.replace(RAW)
        return status
    finally:
        path.unlink(missing_ok=True)


def metadata(data, body, status):
    return dict(url=API, parameters={}, http_status=status, record_count=len(body["data"]),
                fetched_at=datetime.fromtimestamp(RAW.stat().st_mtime, timezone.utc).isoformat(),
                bytes=len(data), sha256=digest(data),
                structure={k: type(v).__name__ for k, v in body.items()})
