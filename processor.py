"""Audit seluruh field dan aturan pemisahan label yang digunakan halaman SSCASN."""
from collections import Counter, defaultdict
import re
from scraper import canonical, digest, API, PAGE, COMPONENT

FILTERS = {"event": "Seleksi", "subevent": "Instansi / jenis pengadaan",
           "nama_jabatan": "Nama Jabatan", "lokasi_formasi": "Lokasi Formasi",
           "jenis_formasi": "Jenis Formasi", "nama_pendidikan": "Nama Pendidikan"}
IT = re.compile(r"INFORMATIKA|KOMPUTER|KOMPUTASI|PERANGKAT LUNAK|KEAMANAN SIBER|SAINS DATA|TEKNOLOGI INFORMASI|SISTEM INFORMASI(?! GEOGRAF)|SISTEM SIBER")
LEVEL = re.compile(r"^(S-[123]|D-(?:IV|III|II|I)|SMK|SLTA|SUPM|PROFESI|SMA|SMU)(?:\s+|$)", re.I)


# Indikator lintas rumpun konservatif. Label yang belum terpetakan tidak dihitung.
DOMAINS = {
    "IT": IT,
    "Hukum": re.compile(r"\bHUKUM\b"),
    "Kesehatan": re.compile(r"KEDOKTERAN|KEPERAWATAN|KEBIDANAN|FARMASI|KESEHATAN|KEDOKTERAN GIGI"),
    "Ekonomi dan bisnis": re.compile(r"AKUNTANSI|EKONOMI|PERBANKAN|MANAJEMEN BISNIS"),
    "Pertanian dan kehutanan": re.compile(r"PERTANIAN|PETERNAKAN|KEHUTANAN|AGRONOMI|PERKEBUNAN"),
    "Pendidikan": re.compile(r"^PENDIDIKAN |KEGURUAN"),
    "Teknik": re.compile(r"TEKNIK (SIPIL|MESIN|KIMIA|ELEKTRO|INDUSTRI|LINGKUNGAN)"),
    "Sosial": re.compile(r"SOSIOLOGI|ANTROPOLOGI|ILMU POLITIK|ILMU KOMUNIKASI"),
}


def cross_domain(labels):
    groups = set()
    for label in labels:
        _, major = education(label)
        if major == "SEMUA JURUSAN":
            return True
        matches = [name for name, pattern in DOMAINS.items() if pattern.search(major)]
        if len(matches) == 1:
            groups.add(matches[0])
    return len(groups) >= 2


def options(text):
    depth = start = 0
    result = []
    text = text or ""
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif not depth and ch in "|/":
            result.append(text[start:i].strip())
            start = i + 1
    result.append(text[start:].strip())
    return list(dict.fromkeys(filter(None, result)))


def education(label):
    match = LEVEL.match(label)
    return ((match[1].upper(), label[match.end():]) if match else (None, label))


def subevent(row):
    if "casn nasional" in row["nama_event"].lower():
        return row["instansi"], row["instansi"]
    if row["jenis_pengadaan"] == "Sekolah Kedinasan":
        return row["rekrutmen_id"], row["instansi"]
    return row["jenis_pengadaan"], row["jenis_pengadaan"]


def audit(rows):
    counts, types, values, filled = Counter(), defaultdict(Counter), defaultdict(set), Counter()
    parents = Counter()
    def visit(obj, prefix):
        parents[prefix] += 1
        for key, v in obj.items():
            path = prefix + key
            counts[path] += 1
            kind = {str:"string", list:"array", dict:"object", int:"integer", float:"number",
                    bool:"boolean", type(None):"null"}[type(v)]
            types[path][kind] += 1
            if v is not None:
                values[path].add(digest(canonical(v).encode()))
                filled[path] += int(v != "" and v != [] and v != {})
            if isinstance(v, dict):
                visit(v, path + ".")
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        visit(item, path + "[].")
    for r in rows:
        visit(r, "")
    fields = {}
    for k,n in counts.items():
        parent = k.rpartition(".")[0]
        total = parents[parent+"." if parent else ""]
        fields[k] = dict(types=dict(types[k]), null=types[k]["null"], missing=total-n,
                         parent_count=total, populated=filled[k], unique_non_null=len(values[k]),
                         completeness_pct=round(100*filled[k]/total,3),
                         id_or_code=k.split(".")[-1]=="id" or k.endswith(("_id","_kode")))
    return dict(fields=fields, field_count=len(fields), identity="id",
                unique_ids=len({r["id"] for r in rows}),
                duplicate_payloads=len(rows)-len({digest(canonical(r).encode()) for r in rows}),
                distributions={k:dict(Counter(str(r[k]) for r in rows)) for k in
                               ("periode","nama_event","jenis_pengadaan","jenis_formasi")})


def mapping():
    return dict(page=PAGE, component=COMPONENT, source=API, dropdowns=FILTERS,
                tab_event="event_id → nama_event", tab_subevent="CASN Nasional: instansi. Sekolah Kedinasan: rekrutmen_id → instansi. Lainnya: jenis_pengadaan.",
                dependencies="Opsi unik pada event dan subevent terpilih. Tanpa subevent, gunakan gabungan dalam event. Dropdown pendidikan hanya tampil jika ada pilihan.",
                education="nama_pendidikan dipisah pada | atau / di luar tanda kurung. Pencocokan label atau SEMUA JURUSAN pada jenjang yang sama.",
                salary="penghasilan_min dan penghasilan_max langsung dari respons; jika keduanya kosong halaman menampilkan tanda minus.",
                detail="Detail memilih ID dari daftar yang sudah dimuat. Lokasi, jobdesc, usia, pendidikan, gaji, persyaratan berasal dari objek yang sama.",
                requirements="Komponen menambah syarat STR serta dua syarat disabilitas secara kondisional; lihat formasi_persyaratan dengan kolom sumber.",
                masters="Master lokal diturunkan dari nilai aktual. Jenjang parsed dari awalan yang dikenali; group_pendidikan sumber tetap utuh. Tidak ditemukan dropdown unit kerja, master pendidikan terpisah, atau ID prodi pada halaman ini.",
                pagination="Satu fetch tanpa parameter. Komponen menampilkan hasil lokal per 10. Respons tidak menyediakan total independen atau jaminan arsip nasional.",
                nulls="Null asli respons dipertahankan. Penyebab administratif di sistem hulu tidak dipublikasikan.")
