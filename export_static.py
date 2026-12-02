"""Bangun situs statis di docs/ dari snapshot aktif SQLite."""
from collections import defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil

from database import connect, requirements
from processor import options, subevent
from web import ASSETS, LOGOS, ROOT, PAGE_SIZE

DEST = ROOT / "docs"
APPLICANT_SNAPSHOT = ROOT / "data" / "applicant_snapshot.json"
CARD = ("event_id", "nama_event", "sub", "sub_label", "instansi", "nama_jabatan",
        "lokasi_formasi", "jenis_formasi", "jenis_pengadaan", "penghasilan_max")
DETAIL = ("usia_min", "usia_max", "penghasilan_min", "penghasilan_max", "jobdesc",
          "periode", "jabatan_kode")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf8")


def intern(mapping, value):
    return mapping.setdefault(value, len(mapping))


def build(db):
    db.execute("BEGIN")
    lookup = {k: {} for k in CARD}
    education, combinations = {}, {}
    chunks = defaultdict(dict)
    documents = defaultdict(dict)
    rows = []
    quota = 0
    for entry in db.execute("SELECT raw_json FROM formasi_detail ORDER BY id"):
        r = json.loads(entry[0])
        r["sub"], r["sub_label"] = subevent(r)
        labels = tuple(intern(education, label) for label in options(r["nama_pendidikan"]))
        bucket = hashlib.sha256(r["id"].encode()).hexdigest()[:2]
        # Store shared requirements once per chunk to keep detail downloads small.
        refs = [intern(documents[bucket], json.dumps(rule, sort_keys=True, ensure_ascii=False))
                for _, rule in requirements(r)]
        chunks[bucket][r["id"]] = {**{k: r.get(k) for k in DETAIL}, "documents": refs}
        rows.append([r["id"], r["jumlah"], bucket, intern(combinations, labels),
                     *(intern(lookup[k], r[k]) for k in CARD)])
        quota += r["jumlah"] or 0
    if not rows:
        raise ValueError("Database tidak berisi formasi aktif.")
    snapshot = db.execute("SELECT fetched_at FROM scrape_runs ORDER BY run DESC LIMIT 1").fetchone()[0]
    data = DEST / "data"
    details = data / "detail"
    details.mkdir(parents=True, exist_ok=True)
    for bucket, records in chunks.items():
        write_json(details / (bucket+".json"), dict(records=records, documents=[json.loads(s) for s in documents[bucket]]))
    # Empty buckets on a subsequent snapshot must not retain withdrawn records.
    for path in details.glob("??.json"):
        if all(c in "0123456789abcdef" for c in path.stem) and path.stem not in chunks:
            path.unlink()
    write_json(data / "index.json", dict(summary=dict(total=len(rows), kuota=quota,
               instansi=len(lookup["instansi"]), snapshot=snapshot), pageSize=PAGE_SIZE,
               columns=CARD, values={k:list(v) for k,v in lookup.items()}, education=list(education),
               combinations=list(combinations), logos=LOGOS, rows=rows))
    applicant_data = json.loads(APPLICANT_SNAPSHOT.read_text(encoding="utf8"))
    quota_by_agency = dict(db.execute("""SELECT instansi,sum(jumlah) FROM formasi_detail
        WHERE lower(nama_event) LIKE '%casn nasional%' GROUP BY instansi"""))
    applicant_total = sum(row["applicants"] for row in applicant_data["rows"])
    submitted_total = sum(row["submitted"] for row in applicant_data["rows"])
    if (applicant_total, submitted_total) != (applicant_data["total_applicants"], applicant_data["total_submitted"]):
        raise ValueError("Total snapshot pelamar tidak sesuai dengan rincian instansi.")
    missing = [row["instansi"] for row in applicant_data["rows"] if row["instansi"] not in quota_by_agency]
    if missing:
        raise ValueError("Instansi snapshot pelamar tidak ditemukan: " + ", ".join(missing))
    applicant_data["total_quota"] = sum(quota_by_agency[row["instansi"]] for row in applicant_data["rows"])
    for row in applicant_data["rows"]:
        row["quota"] = quota_by_agency[row["instansi"]]
        row["logo"] = LOGOS.get(row["instansi"])
    write_json(data / "applicants.json", applicant_data)
    return len(rows)


def main():
    with closing(connect(readonly=True)) as db:
        count = build(db)
    logos = DEST / "logos"
    logos.mkdir(exist_ok=True)
    for name in set(LOGOS.values()):
        shutil.copyfile(ASSETS / name, logos / name)
    for name in ("atlas.css","atlas.js","static-data.js"):
        shutil.copyfile(ASSETS / name, DEST / name)
    html = (ROOT / "web.html").read_text(encoding="utf-8-sig")
    html = html.replace('<script defer src="./atlas.js">','<script defer src="./static-data.js"></script><script defer src="./atlas.js">')
    (DEST / "index.html").write_text(html, encoding="utf8")
    (DEST / ".nojekyll").touch()
    print(f"{count} formasi diekspor ke {DEST}")


if __name__=="__main__":
    main()
