"""Perbarui snapshot pelamar dari tabel publik yang merangkum rilis BKN."""
from datetime import datetime, timedelta, timezone
from html import unescape
import json
import re

import requests

from database import connect
from scraper import ROOT, write_json


SOURCE_URL = "https://pejuangpns.com/p/pendaftar-cpns-2026"
DESTINATION = ROOT / "data" / "applicant_snapshot.json"
MONTHS = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4,
    "mei": 5, "juni": 6, "juli": 7, "agustus": 8,
    "september": 9, "oktober": 10, "november": 11, "desember": 12,
}
ALIASES = {
    "Kejaksaan Agung Republik Indonesia": "Kejaksaan Republik Indonesia",
    "Kementerian Kependudukan dan Pembangunan Keluarga/BKKBN":
        "Kementerian Kependudukan Dan Pembangunan Keluarga/Badan Kependudukan Dan Keluarga Berencana Nasional",
    "Kepolisian Negara Republik Indonesia": "Kepolisian Negara",
    "Mahkamah Agung Republik Indonesia": "Mahkamah Agung RI",
}


def number(value):
    return int(value.replace(".", ""))


def latest_panel(page):
    panels = list(re.finditer(r'<section\s+id="panel-[^"]+"', page, re.I))
    if not panels:
        raise ValueError("Panel statistik pelamar tidak ditemukan pada sumber")
    start = panels[0].start()
    end = panels[1].start() if len(panels) > 1 else len(page)
    return page[start:end]


def release_time(panel):
    match = re.search(
        r"Data BKN per\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s+pukul\s+(\d{1,2})[.:](\d{2})\s+WIB",
        panel, re.I,
    )
    if not match:
        raise ValueError("Waktu rilis BKN tidak ditemukan pada sumber")
    day, month, year, hour, minute = match.groups()
    month_number = MONTHS.get(month.lower())
    if not month_number:
        raise ValueError(f"Nama bulan tidak dikenali: {month}")
    return datetime(int(year), month_number, int(day), int(hour), int(minute),
                    tzinfo=timezone(timedelta(hours=7)))


def source_totals(panel):
    applicant = re.search(r"Total pelamar</div>\s*<div[^>]*>([\d.]+)</div>", panel, re.I)
    submitted = re.search(r"Sudah submit</div>\s*<div[^>]*>([\d.]+)</div>", panel, re.I)
    if not applicant or not submitted:
        raise ValueError("Ringkasan total pelamar tidak ditemukan pada sumber")
    return number(applicant.group(1)), number(submitted.group(1))


def source_rows(panel, agencies):
    rows = []
    pattern = re.compile(
        r'title="([^"]+?):\s*([\d.]+)\s+pelamar,\s*([\d.]+)\s+submit\s*\([^)]*\)"',
        re.I,
    )
    for match in pattern.finditer(panel):
        source_name, applicants, submitted = match.groups()
        source_name = unescape(source_name).strip()
        agency = ALIASES.get(source_name, source_name)
        if agency not in agencies:
            raise ValueError(f"Instansi sumber tidak cocok dengan database: {source_name}")
        rows.append(dict(instansi=agency, applicants=number(applicants), submitted=number(submitted)))
    if not rows:
        raise ValueError("Rincian pelamar per instansi tidak ditemukan pada sumber")
    names = [row["instansi"] for row in rows]
    if len(names) != len(set(names)):
        raise ValueError("Instansi ganda ditemukan pada snapshot sumber")
    return rows


def main():
    response = requests.get(SOURCE_URL, timeout=(15, 60), headers={"User-Agent": "Atlas-SSCASN/1.0"})
    response.raise_for_status()
    panel = latest_panel(response.text)
    released = release_time(panel)
    expected_applicants, expected_submitted = source_totals(panel)
    with connect(readonly=True) as db:
        agencies = {row[0] for row in db.execute("""SELECT DISTINCT instansi FROM formasi_detail
            WHERE lower(nama_event) LIKE '%casn nasional%'""")}
    rows = source_rows(panel, agencies)
    total_applicants = sum(row["applicants"] for row in rows)
    total_submitted = sum(row["submitted"] for row in rows)
    if (total_applicants, total_submitted) != (expected_applicants, expected_submitted):
        raise ValueError("Jumlah rincian instansi tidak sama dengan ringkasan sumber")
    snapshot = {
        "as_of": released.isoformat(),
        "source_label": "BKN melalui PejuangPNS",
        "source_url": SOURCE_URL,
        "total_applicants": total_applicants,
        "total_submitted": total_submitted,
        "rows": rows,
    }
    if DESTINATION.exists():
        existing = json.loads(DESTINATION.read_text(encoding="utf8"))
        if all(existing.get(key) == value for key, value in snapshot.items()):
            print(f"Snapshot {released:%d-%m-%Y %H:%M WIB} sudah terbaru")
            return
    snapshot["published_at"] = datetime.now(timezone(timedelta(hours=7))).isoformat()
    write_json(DESTINATION, snapshot)
    print(f"Snapshot {released:%d-%m-%Y %H:%M WIB}: {total_applicants} pelamar, "
          f"{total_submitted} submit, {len(rows)} instansi")


if __name__ == "__main__":
    main()
