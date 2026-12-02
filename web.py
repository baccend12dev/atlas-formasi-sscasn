"""Penjelajah lokal untuk snapshot aktif SSCASN. Jalankan dengan python web.py."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from database import connect
from processor import options

ROOT = Path(__file__).resolve().parent
SUB = """CASE WHEN nama_event LIKE '%casn nasional%' THEN instansi
         WHEN jenis_pengadaan='Sekolah Kedinasan' THEN rekrutmen_id ELSE jenis_pengadaan END"""
FIELDS = ["nama_jabatan", "lokasi_formasi", "jenis_formasi", "nama_pendidikan"]
PAGE_SIZE = 20
ASSETS = ROOT / "web_assets"
APPLICANT_SNAPSHOT = ROOT / "data" / "applicant_snapshot.json"
LOGOS = json.loads((ASSETS / "logos.json").read_text("utf-8-sig"))
STATIC = {"/atlas.css": ("atlas.css", "text/css"), "/atlas.js": ("atlas.js", "text/javascript")}
STATIC.update({"/logos/" + name: (name, "image/webp") for name in LOGOS.values()})


def filters(db, params):
    groups = db.execute("""SELECT DISTINCT e.value,e.label,s.value,s.label
        FROM filter_relationships r JOIN master_filter_options e ON e.option_id=r.event_option
        JOIN master_filter_options s ON s.option_id=r.subevent_option ORDER BY e.label,s.label""").fetchall()
    event, sub = params.get("event",""), params.get("sub","")
    data = {"event":list(dict((r[0], r[1]) for r in groups).items()),
            "sub":list(dict((r[2],r[3]) for r in groups if not event or r[0]==event).items())}
    data.update({f:[] for f in FIELDS})
    for kind,value in db.execute("""SELECT DISTINCT c.kode,c.value FROM filter_relationships r
        JOIN master_filter_options e ON e.option_id=r.event_option
        JOIN master_filter_options s ON s.option_id=r.subevent_option
        JOIN master_filter_options c ON c.option_id=r.child_option
        WHERE (?='' OR e.value=?) AND (?='' OR s.value=?) ORDER BY c.value""",(event,event,sub,sub)):
        data[kind].append(value)
    return data


def results(db,p):
    conditions, values = [], []
    for key,column in [("event","event_id"),("sub",SUB)]+[(k,k) for k in FIELDS[:3]]:
        if p.get(key):
            conditions.append(column+"=?")
            values.append(p[key])
    if label:=p.get("nama_pendidikan"):
        level,_,major=label.upper().partition(" ")
        if major=="SEMUA JURUSAN":
            conditions.append("EXISTS(SELECT 1 FROM formasi_pendidikan WHERE formasi_id=f.id AND upper(pendidikan) LIKE ?)")
            values.append(level+" %")
        else:
            conditions.append("EXISTS(SELECT 1 FROM formasi_pendidikan WHERE formasi_id=f.id AND pendidikan IN (?,?))")
            values.extend([label,level+" SEMUA JURUSAN"])
    if query:=p.get("q","").strip():
        conditions.append("(instr(lower(nama_jabatan),lower(?)) OR instr(lower(instansi),lower(?)) OR instr(lower(lokasi_formasi),lower(?)))")
        values.extend([query]*3)
    if quota:=p.get("kuota"):
        conditions.append("jumlah>=?")
        values.append(max(0,int(quota)))
    scope=" FROM formasi_detail f"+(" WHERE "+" AND ".join(conditions) if conditions else "")
    total,quota=db.execute("SELECT count(*),coalesce(sum(jumlah),0)"+scope,values).fetchone()
    pages=max(1,math.ceil(total/PAGE_SIZE))
    page=min(pages,max(1,int(p.get("page",1))))
    orders = {"nama": "nama_jabatan COLLATE NOCASE,instansi,id",
              "gaji": "penghasilan_max DESC,jumlah DESC,nama_jabatan,id"}
    order = orders.get(p.get("sort"), "jumlah DESC,nama_jabatan,id")
    rows=db.execute("SELECT id,nama_jabatan,instansi,nama_event,jenis_formasi,jenis_pengadaan,lokasi_formasi,jumlah,penghasilan_max"+scope+
                    " ORDER BY "+order+" LIMIT ? OFFSET ?",[*values,PAGE_SIZE,(page-1)*PAGE_SIZE])
    cards = [dict(row, logo=LOGOS.get(row["instansi"])) for row in rows]
    group_total = db.execute("SELECT count(*) FROM formasi_detail WHERE (?='' OR event_id=?) AND (?='' OR "+SUB+"=?)",
                             (p.get("event",""),p.get("event",""),p.get("sub",""),p.get("sub",""))).fetchone()[0]
    return dict(rows=cards,total=total,quota=quota,page=page,pages=pages,group_total=group_total)


def applicants(db):
    data = json.loads(APPLICANT_SNAPSHOT.read_text(encoding="utf8"))
    quotas = dict(db.execute("""SELECT instansi,sum(jumlah) FROM formasi_detail
        WHERE lower(nama_event) LIKE '%casn nasional%' GROUP BY instansi"""))
    data["total_quota"] = sum(quotas[row["instansi"]] for row in data["rows"])
    for row in data["rows"]:
        row["quota"] = quotas[row["instansi"]]
        row["logo"] = LOGOS.get(row["instansi"])
    return data


class Handler(BaseHTTPRequestHandler):
    def respond(self,code,body,kind="application/json"):
        if kind=="application/json":
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url=urlsplit(self.path)
        if url.path=="/":
            return self.respond(200,(ROOT/"web.html").read_bytes(),"text/html")
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            return self.respond(200, (ASSETS / name).read_bytes(), kind)
        p=dict(parse_qsl(url.query))
        try:
            with closing(connect(readonly=True)) as db:
                db.execute("BEGIN")
                if url.path=="/api/filters":
                    result=filters(db,p)
                elif url.path=="/api/applicants":
                    result=applicants(db)
                elif url.path=="/api/results":
                    result=results(db,p)
                elif url.path=="/api/summary":
                    row=db.execute("SELECT count(*) AS total,sum(jumlah) AS kuota,count(DISTINCT instansi) AS instansi FROM formasi_detail").fetchone()
                    result=dict(row,snapshot=db.execute("SELECT fetched_at FROM scrape_runs ORDER BY run DESC LIMIT 1").fetchone()[0])
                elif url.path=="/api/detail":
                    row=db.execute("SELECT raw_json FROM formasi_detail WHERE id=?",(p.get("id"),)).fetchone()
                    if not row:
                        return self.respond(404,{"error":"Formasi tidak ditemukan"})
                    result=json.loads(row[0])
                    result["logo"]=LOGOS.get(result["instansi"])
                    result["pendidikan"]=options(result["nama_pendidikan"])
                    result["persyaratan"]=[json.loads(r[0]) for r in db.execute("SELECT raw_json FROM formasi_persyaratan WHERE formasi_id=? ORDER BY urutan",(p["id"],))]
                else:
                    return self.respond(404,{"error":"Halaman tidak ditemukan"})
            self.respond(200,result)
        except ValueError:
            self.respond(400,{"error":"Parameter tidak valid"})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    port=parser.parse_args().port
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        print(f"Buka http://127.0.0.1:{port}/  |  Ctrl+C untuk berhenti",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
