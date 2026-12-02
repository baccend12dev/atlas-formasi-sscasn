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
EVENT_API = "https://api-rekrutmen.bkn.go.id/portal/api/event"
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


def download(url, path):
    if os.name == "nt":
        # Klien sistem yang telah teruji pada endpoint publik ini.
        env = dict(os.environ, SSCASN_DEST=str(path), SSCASN_URL=url)
        cmd = ("$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
               "$r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 180 -Uri $env:SSCASN_URL "
               "-OutFile $env:SSCASN_DEST -PassThru; [int]$r.StatusCode")
        return int(subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], env=env))

    import requests
    response = requests.get(url, timeout=(15, 180))
    response.raise_for_status()
    path.write_bytes(response.content)
    return response.status_code


def fetch():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    paths = []
    try:
        with NamedTemporaryFile(dir=RAW.parent, delete=False) as temp:
            event_path = Path(temp.name)
            paths.append(event_path)
        status = download(EVENT_API, event_path)
        _, event_body = read_payload(event_path)
        events = [event for event in event_body["data"] if event.get("event_id")]
        if not events:
            raise ValueError("Respons BKN tidak berisi event SSCASN")

        rows = []
        for event in events:
            with NamedTemporaryFile(dir=RAW.parent, delete=False) as temp:
                event_formasi_path = Path(temp.name)
                paths.append(event_formasi_path)
            status = download(f"{API}/{event['event_id']}", event_formasi_path)
            _, event_formasi = read_payload(event_formasi_path)
            rows.extend(event_formasi["data"])

        write_json(RAW, dict(status=200, error=False, message="success", data=rows))
        return status
    finally:
        for path in paths:
            path.unlink(missing_ok=True)


def metadata(data, body, status):
    return dict(url=API + "/{event_id}", event_url=EVENT_API, parameters={},
                http_status=status, record_count=len(body["data"]),
                fetched_at=datetime.fromtimestamp(RAW.stat().st_mtime, timezone.utc).isoformat(),
                bytes=len(data), sha256=digest(data),
                structure={k: type(v).__name__ for k, v in body.items()})
