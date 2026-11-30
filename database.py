"""Penyimpanan transaksional dan relasi master berdasarkan nilai publik."""
import sqlite3
import zlib
from pathlib import Path
from scraper import DB, canonical, digest
from processor import FILTERS, IT, education, options, subevent

FIELDS = ("event_id nama_event rekrutmen_id instansi jenis_pengadaan jenis_formasi periode "
          "jabatan_kode nama_jabatan group_pendidikan nama_pendidikan lokasi_formasi is_disabilitas "
          "jumlah usia_min usia_max jobdesc penghasilan_min penghasilan_max is_butuh_str").split()
NUMERIC = set("periode jumlah usia_min usia_max penghasilan_min penghasilan_max".split())


def connect(path=DB, readonly=False):
    db = sqlite3.connect(Path(path).as_uri()+"?mode=ro" if readonly else path, uri=readonly, timeout=60)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def schema(db):
    columns = ",".join(k+(" NUMERIC" if k in NUMERIC else "") for k in FIELDS)
    db.executescript(f"""
    CREATE TABLE IF NOT EXISTS raw_responses(sha256 TEXT PRIMARY KEY, body_zlib BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS scrape_runs(run INTEGER PRIMARY KEY,sha256 TEXT REFERENCES raw_responses,
        fetched_at TEXT NOT NULL, metadata TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS formasi(id TEXT PRIMARY KEY NOT NULL,{columns},raw_json TEXT NOT NULL,
        hash TEXT NOT NULL,last_seen INTEGER REFERENCES scrape_runs,active INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS formasi_history(formasi_id TEXT REFERENCES formasi,
        until_run INTEGER REFERENCES scrape_runs,raw_json TEXT,PRIMARY KEY(formasi_id,until_run));
    CREATE TABLE IF NOT EXISTS master_pendidikan(label TEXT PRIMARY KEY,jenjang TEXT,jurusan TEXT,is_it INTEGER);
    CREATE TABLE IF NOT EXISTS formasi_pendidikan(formasi_id TEXT REFERENCES formasi,
        pendidikan TEXT REFERENCES master_pendidikan,PRIMARY KEY(formasi_id,pendidikan));
    CREATE INDEX IF NOT EXISTS fp_label ON formasi_pendidikan(pendidikan,formasi_id);
    CREATE TABLE IF NOT EXISTS formasi_persyaratan(formasi_id TEXT REFERENCES formasi,
        urutan INTEGER,sumber TEXT,source_id TEXT,nama TEXT,raw_json TEXT,PRIMARY KEY(formasi_id,urutan));
    CREATE TABLE IF NOT EXISTS master_filter(kode TEXT PRIMARY KEY,label TEXT);
    CREATE TABLE IF NOT EXISTS master_filter_options(option_id INTEGER PRIMARY KEY,
        kode TEXT REFERENCES master_filter,value TEXT,label TEXT,UNIQUE(kode,value,label));
    CREATE TABLE IF NOT EXISTS filter_relationships(event_option INTEGER REFERENCES master_filter_options,
        subevent_option INTEGER REFERENCES master_filter_options,child_option INTEGER REFERENCES master_filter_options,
        PRIMARY KEY(event_option,subevent_option,child_option));
    CREATE INDEX IF NOT EXISTS formasi_event ON formasi(event_id,instansi,active);
    CREATE INDEX IF NOT EXISTS formasi_jabatan ON formasi(nama_jabatan);
    CREATE INDEX IF NOT EXISTS formasi_lokasi ON formasi(lokasi_formasi);
    CREATE INDEX IF NOT EXISTS pendidikan_jurusan ON master_pendidikan(jenjang,jurusan);
    CREATE VIEW IF NOT EXISTS formasi_detail AS SELECT * FROM formasi WHERE active=1;
    CREATE VIEW IF NOT EXISTS lokasi_hierarki AS
      WITH RECURSIVE bagian(lokasi_formasi,urutan,label,sisa) AS (
        SELECT DISTINCT lokasi_formasi,0,'',lokasi_formasi || '|' FROM formasi_detail
        WHERE lokasi_formasi IS NOT NULL
        UNION ALL
        SELECT lokasi_formasi,urutan+1,trim(substr(sisa,1,instr(sisa,'|')-1)),
               substr(sisa,instr(sisa,'|')+1) FROM bagian WHERE sisa!=''
      ) SELECT lokasi_formasi,urutan,label FROM bagian WHERE urutan>0;
    """)
    for name, fields in {"instansi":"instansi","jabatan":"jabatan_kode,nama_jabatan","pengadaan":"jenis_pengadaan",
                         "jenis_formasi":"jenis_formasi","lokasi":"lokasi_formasi","periode":"event_id,nama_event,periode"}.items():
        db.execute(f"CREATE VIEW IF NOT EXISTS master_{name} AS SELECT DISTINCT {fields} FROM formasi_detail")
    db.execute("CREATE VIEW IF NOT EXISTS master_jenjang AS SELECT DISTINCT jenjang FROM master_pendidikan WHERE jenjang IS NOT NULL")


def requirements(r):
    for item in r["persyaratan"] or []:
        yield "api",item
    if str(r["is_butuh_str"])=="1":
        yield "halaman", dict(id="hardcode-str",nama="Surat Tanda Register (STR) Tenaga Kesehatan",mandatory=1,
                              wajib_label="Wajib Sesuai SE Dirjen SDM Kesehatan Nomor HK.02.02/F/4023/2026")
    if r["jenis_formasi"]=="PENYANDANG DISABILITAS":
        for key,label in [("penyandang-disabilitas","Surat Keterangan Disabilitas dari Unit Kesehatan Pemerintah + Surat Disabilitas"),
                          ("video-disabilitas","Link Video Disabilitas")]:
            yield "halaman", dict(id="hardcode-"+key,nama=label,mandatory=1,jenis_formasi_id="penyandang-disabilitas",
                                  jenis_formasi_nama="PENYANDANG DISABILITAS")


def ingest(db, rows, payload, meta):
    schema(db)
    if not rows:
        raise ValueError("Respons kosong; snapshot sebelumnya dipertahankan di database")
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO raw_responses VALUES(?,?)",(meta["sha256"],zlib.compress(payload)))
        run = db.execute("INSERT INTO scrape_runs(sha256,fetched_at,metadata) VALUES(?,?,?)",
                         (meta["sha256"],meta["fetched_at"],canonical(meta))).lastrowid
        db.executemany("INSERT OR IGNORE INTO master_filter VALUES(?,?)",FILTERS.items())
        db.execute("DELETE FROM filter_relationships")
        db.execute("DELETE FROM master_filter_options")
        cache, links, seen = {},set(),{}
        def option(kind,value,label):
            key=(kind,value,label)
            if key not in cache:
                cache[key]=db.execute("INSERT INTO master_filter_options(kode,value,label) VALUES(?,?,?)",key).lastrowid
            return cache[key]
        cols=["id",*FIELDS,"raw_json","hash","last_seen","active"]
        sql=("INSERT INTO formasi("+",".join(cols)+") VALUES("+",".join("?" for _ in cols)+") "
             "ON CONFLICT(id) DO UPDATE SET "+",".join(k+"=excluded."+k for k in cols[1:]))
        for r in rows:
            fid,raw=r["id"],canonical(r)
            h=digest(raw.encode())
            if not fid or (fid in seen and seen[fid]!=h):
                raise ValueError(f"ID kosong atau konflik: {fid}")
            if fid in seen:
                continue
            seen[fid]=h
            old=db.execute("SELECT hash,raw_json FROM formasi WHERE id=?",(fid,)).fetchone()
            labels=options(r["nama_pendidikan"])
            if not old or old["hash"]!=h:
                if old:
                    db.execute("INSERT INTO formasi_history VALUES(?,?,?)",(fid,run,old["raw_json"]))
                db.execute(sql,[fid,*[r.get(k) for k in FIELDS],raw,h,run,1])
                db.execute("DELETE FROM formasi_pendidikan WHERE formasi_id=?",(fid,))
                db.execute("DELETE FROM formasi_persyaratan WHERE formasi_id=?",(fid,))
                for label in labels:
                    level,major=education(label)
                    db.execute("INSERT OR IGNORE INTO master_pendidikan VALUES(?,?,?,?)",
                               (label,level,major,int(bool(IT.search(major.upper())))))
                    db.execute("INSERT INTO formasi_pendidikan VALUES(?,?)",(fid,label))
                db.executemany("INSERT INTO formasi_persyaratan VALUES(?,?,?,?,?,?)",
                               ((fid,i,src,a.get("id"),a.get("nama"),canonical(a))
                                for i,(src,a) in enumerate(requirements(r))))
            else:
                db.execute("UPDATE formasi SET last_seen=?,active=1 WHERE id=?",(run,fid))
            event=option("event",r["event_id"],r["nama_event"])
            sub=option("subevent",*subevent(r))
            for key in ("nama_jabatan","lokasi_formasi","jenis_formasi","nama_pendidikan"):
                for val in labels if key=="nama_pendidikan" else [r[key]]:
                    if val:
                        links.add((event,sub,option(key,val,val)))
        db.executemany("INSERT INTO filter_relationships VALUES(?,?,?)",sorted(links))
        db.execute("UPDATE formasi SET active=0 WHERE last_seen<>?",(run,))

