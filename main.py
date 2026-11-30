"""CLI pengambilan, audit dan ekspor SSCASN."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
import re
import zlib
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from database import connect, ingest, requirements, FIELDS
from processor import audit, mapping, options, subevent, IT, cross_domain, DOMAINS
from scraper import RAW, OUT, API, canonical, digest, fetch, metadata, read_payload, write_json


def validate(db):
    run=db.execute("SELECT * FROM scrape_runs ORDER BY run DESC LIMIT 1").fetchone()
    meta=json.loads(run["metadata"])
    archived=zlib.decompress(db.execute("SELECT body_zlib FROM raw_responses WHERE sha256=?",(run["sha256"],)).fetchone()[0])
    rows=json.loads(archived)["data"]
    schema=audit(rows)
    write_json(OUT/"schema_report.json",dict(snapshot=meta,**schema))
    source=mapping()
    source["event_nulls"]={}
    for event in sorted({r["nama_event"] for r in rows}):
        group=[r for r in rows if r["nama_event"]==event]
        source["event_nulls"][event]={"records":len(group),"nulls":{k:sum(r.get(k) is None for r in group)
                for k in ("nama_pendidikan","group_pendidikan","penghasilan_min","penghasilan_max","jobdesc","lokasi_formasi","persyaratan")}}
    write_json(OUT/"source_mapping.json",source)
    unique={r["id"]:r for r in rows}
    stored={r["id"]:r for r in db.execute("SELECT * FROM formasi_detail")}
    unmatched=set(unique)^set(stored)
    for fid in unique.keys() & stored.keys():
        expected,actual=unique[fid],stored[fid]
        if json.loads(actual["raw_json"])!=expected or any(actual[k]!=expected.get(k) for k in FIELDS):
            unmatched.add(fid)
    edu={(fid,label) for fid,r in unique.items() for label in options(r["nama_pendidikan"])}
    db_edu=set(map(tuple,db.execute("SELECT formasi_id,pendidikan FROM formasi_pendidikan JOIN formasi_detail ON id=formasi_id")))
    wanted_rules={(fid,i,origin,canonical(rule)) for fid,r in unique.items() for i,(origin,rule) in enumerate(requirements(r))}
    actual_rules=set(map(tuple,db.execute("SELECT formasi_id,urutan,sumber,p.raw_json FROM formasi_persyaratan p JOIN formasi_detail ON id=formasi_id")))
    count=lambda sql: db.execute(sql).fetchone()[0]
    quota=count("SELECT sum(jumlah) FROM formasi_detail")
    groups=defaultdict(list)
    for r in rows:
        groups[(r["event_id"],*subevent(r))].append(r)
    comparisons=[]
    for (event,sub,label),group in groups.items():
        field=("instansi" if "casn nasional" in group[0]["nama_event"].lower() else
               "rekrutmen_id" if group[0]["jenis_pengadaan"]=="Sekolah Kedinasan" else "jenis_pengadaan")
        actual=db.execute(f"SELECT count(*) FROM formasi_detail WHERE event_id=? AND {field}=?",(event,sub)).fetchone()[0]
        comparisons.append(dict(event=group[0]["nama_event"],subevent=label,website_logic_total=len(group),sqlite_total=actual))
    expected_options={(e,s,k,v) for r in rows for e,s in [(r["event_id"],subevent(r)[0])]
                      for k in ("nama_jabatan","lokasi_formasi","jenis_formasi","nama_pendidikan")
                      for v in (options(r[k]) if k=="nama_pendidikan" else [r[k]]) if v}
    db_options=set(map(tuple,db.execute("""SELECT e.value,s.value,c.kode,c.value FROM filter_relationships r
        JOIN master_filter_options e ON r.event_option=e.option_id JOIN master_filter_options s ON r.subevent_option=s.option_id
        JOIN master_filter_options c ON r.child_option=c.option_id""")))
    report=dict(snapshot=meta,unique_formasi=len(unique),stored=len(stored),duplicates=len(rows)-len(unique),
                failed=len(unmatched),mismatch_ids=sorted(unmatched),education_links=len(db_edu),
                education_link_difference=len(edu^db_edu),requirement_difference=len(wanted_rules^actual_rules),
                filter_option_difference=len(expected_options^db_options),total_quota=quota,
                source_unique_quota=sum(r["jumlah"] or 0 for r in unique.values()),
                master_counts={k:count("SELECT count(*) FROM master_"+k) for k in ("instansi","jabatan","lokasi","pengadaan","jenis_formasi","periode")},
                active_education_options=len({v for _,v in edu}),
                dropdown_counts=dict(db.execute("SELECT kode,count(*) FROM master_filter_options GROUP BY kode")),
                distributions=schema["distributions"],completeness={k:schema["fields"][k] for k in
                ("nama_pendidikan","penghasilan_min","penghasilan_max")},website_groups=comparisons,
                website_comparison="Total dihitung ulang menggunakan logika komponen resmi. Tidak ada total independen dari server.",
                scope=source["pagination"],foreign_key_check=list(map(tuple,db.execute("PRAGMA foreign_key_check"))),
                integrity_check=count("PRAGMA integrity_check"),archive_hash_matches=digest(archived)==meta["sha256"],
                raw_file_matches=RAW.exists() and digest(RAW.read_bytes())==meta["sha256"])
    report["passed"]=(not unmatched and edu==db_edu and wanted_rules==actual_rules and expected_options==db_options and
                      quota==report["source_unique_quota"] and report["integrity_check"]=="ok" and not report["foreign_key_check"]
                      and report["archive_hash_matches"] and report["raw_file_matches"] and
                      all(g["website_logic_total"]==g["sqlite_total"] for g in comparisons))
    write_json(OUT/"validation_report.json",report)
    if not report["passed"]:
        raise ValueError("Validasi gagal. Periksa output/validation_report.json")
    print(f"Validasi OK: {len(stored)} formasi, {quota} kebutuhan, {len(db_edu)} relasi pendidikan.")


def export(db, level, major):
    wb=Workbook()
    summary=wb.active
    summary.title="Ringkasan"
    target=f"{level} {major}".upper()
    normalize=lambda s:" ".join(s.upper().split())
    wild=f"{level} SEMUA JURUSAN".upper()
    qualifications=defaultdict(list)
    for fid,label,is_it in db.execute("""SELECT p.formasi_id,p.pendidikan,m.is_it FROM formasi_pendidikan p
        JOIN master_pendidikan m ON m.label=p.pendidikan JOIN formasi_detail f ON f.id=p.formasi_id"""):
        qualifications[fid].append((normalize(label),is_it))
    names=["Menerima jurusan","Khusus jurusan","Khusus IT","Lintas rumpun IT","Pranata Komputer","Penata Kelola SPBE","Kuota terbesar","Lintas rumpun pendidikan"]
    sheets=[wb.create_sheet(n) for n in names]
    headers=["ID formasi","Seleksi","Instansi","Jabatan","Lokasi","Jenis formasi","Kuota","Dasar kecocokan","Seluruh pendidikan sesuai sumber"]
    for ws in sheets:
        ws.append(headers)
    maximum=db.execute("SELECT max(jumlah) FROM formasi_detail").fetchone()[0]
    for r in db.execute("SELECT * FROM formasi_detail ORDER BY jumlah DESC,nama_jabatan,id"):
        quals=qualifications[r["id"]]
        labels={q for q,_ in quals}
        match=target in labels or wild in labels
        basis="Eksplisit" if target in labels else "Semua jurusan pada jenjang" if wild in labels else ""
        flags=[match,labels=={target},bool(quals) and all(it for _,it in quals),
               (any(it for _,it in quals) and any(not it for _,it in quals)) or any(q.endswith(" SEMUA JURUSAN") for q in labels),
               normalize(r["nama_jabatan"])=="PRANATA KOMPUTER AHLI PERTAMA",
               normalize(r["nama_jabatan"])=="PENATA KELOLA INFORMATIKA SPBE AHLI PERTAMA",r["jumlah"]==maximum,cross_domain(labels)]
        for ws,flag in zip(sheets,flags):
            if flag:
                ws.append([r[k] for k in ("id","nama_event","instansi","nama_jabatan","lokasi_formasi","jenis_formasi","jumlah")]+[basis,r["nama_pendidikan"]])
    summary.append(["Pengujian offline",target])
    summary.append(["Sumber",API])
    summary.append(["Snapshot UTC",db.execute("SELECT fetched_at FROM scrape_runs ORDER BY run DESC LIMIT 1").fetchone()[0]])
    summary.append(["Aturan IT lokal",IT.pattern])
    summary.append(["Lintas rumpun IT","Opsi IT dan di luar aturan IT, atau ada label SEMUA JURUSAN."])
    summary.append(["Cakupan","Setiap lembar mencakup seluruh seleksi. Formasi dapat masuk lebih dari satu lembar."])
    summary.append(["Pendidikan kosong","Dikeluarkan dari filter berbasis pendidikan."])
    summary.append(["Lintas rumpun pendidikan","Minimal dua rumpun teridentifikasi pada pilihan berbeda, atau SEMUA JURUSAN. Label ambigu dilewati."])
    for name, pattern in DOMAINS.items():
        summary.append(["Pola lokal "+name,pattern.pattern])
    for ws in sheets:
        summary.append([ws.title,ws.max_row-1])
        ws.auto_filter.ref=ws.dimensions
        for i,width in enumerate((40,42,42,54,52,26,12,30,100),1):
            ws.column_dimensions[get_column_letter(i)].width=width
    summary.column_dimensions["A"].width=26
    summary.column_dimensions["B"].width=112
    for ws in wb:
        ws.freeze_panes="A2"
        for cell in ws[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="15536D")
    filename="teknik_informatika" if target=="S-1 TEKNIK INFORMATIKA" else "filter_"+re.sub(r"[^\w-]+","_",target.lower())
    tmp=OUT/(filename+".tmp.xlsx")
    wb.save(tmp)
    tmp.replace(OUT/(filename+".xlsx"))
    print(dict((w.title,w.max_row-1) for w in sheets))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=["all","update","validate","export","resume"],required=True)
    p.add_argument("--jenjang",default="S-1")
    p.add_argument("--jurusan",default="TEKNIK INFORMATIKA")
    args=p.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.mode in {"all","update","resume"}:
        if args.mode=="resume":
            # Resume only from a verified local snapshot and its acquisition receipt.
            data,body=read_payload(RAW)
            meta=json.loads(RAW.with_suffix(".meta.json").read_bytes())
            if digest(data)!=meta["sha256"]:
                raise ValueError("Hash respons tidak sesuai dengan metadata")
        else:
            status=fetch()
            data,body=read_payload(RAW)
            meta=metadata(data,body,status)
            write_json(RAW.with_suffix(".meta.json"),meta)
        with closing(connect()) as db:
            ingest(db,body["data"],data,meta)
    with closing(connect(readonly=True)) as db:
        if args.mode!="export":
            validate(db)
        if args.mode!="validate":
            export(db,args.jenjang.strip(),args.jurusan.strip())


if __name__=="__main__":
    main()
