"use strict";
window.atlasStatic = (() => {
  let catalog, lastDetail;
  const fields = ["nama_jabatan", "lokasi_formasi", "jenis_formasi", "nama_pendidikan"];
  const compare = (a,b) => a<b ? -1 : a>b ? 1 : 0;
  async function read(path) {
    const res = await fetch("./data/"+path);
    if (!res.ok) throw Error("Data formasi gagal dimuat. Coba muat ulang halaman.");
    return res.json();
  }
  async function init() {
    const data = await read("index.json");
    const qualifications = data.combinations.map(group => group.map(i => data.education[i]));
    const rows = data.rows.map(([id,jumlah,bucket,group,...indexes]) => {
      const r = {id,jumlah,bucket,pendidikan:qualifications[group]};
      data.columns.forEach((k,i) => {r[k]=data.values[k][indexes[i]];});
      r.logo=data.logos[r.instansi];
      return r;
    });
    return {rows, summary:data.summary, pageSize:data.pageSize};
  }
  function pairs(rows,id,label) {
    return [...new Map(rows.map(r=>[r[id],r[label]]))].sort((a,b)=>compare(a[1],b[1]));
  }
  function matchesEducation(choices,label) {
    if (!label) return true;
    const level = label.split(" ")[0];
    const wildcard = level+" SEMUA JURUSAN";
    if (label===wildcard) return choices.some(name=>name.startsWith(level+" "));
    return choices.includes(label) || choices.includes(wildcard);
  }
  async function request(route,p={}) {
    if (route==="applicants") return read("applicants.json");
    if (!catalog) catalog=init().catch(error=>{catalog=null;throw error;});
    const {rows,summary,pageSize}=await catalog;
    if (route==="summary") return summary;
    if (route==="detail") {
      const r=rows.find(row=>row.id===p.id);
      if (!r) throw Error("Formasi tidak ditemukan.");
      if (lastDetail?.bucket!==r.bucket) {
        lastDetail={bucket:r.bucket, data:read("detail/"+r.bucket+".json")};
      }
      const pending=lastDetail;
      let chunk;
      try {chunk=await pending.data;} catch(error) {if(lastDetail===pending)lastDetail=null;throw error;}
      const d=chunk.records[r.id];
      return {...r,...d,persyaratan:d.documents.map(i=>chunk.documents[i])};
    }
    const eventRows=p.event?rows.filter(r=>r.event_id===p.event):rows;
    const group=p.sub?eventRows.filter(r=>r.sub===p.sub):eventRows;
    if (route==="filters") {
      const options={event:pairs(rows,"event_id","nama_event"),sub:pairs(eventRows,"sub","sub_label")};
      for(const k of fields) {
        const unique=new Set();
        for(const r of group) {
          if(k==="nama_pendidikan") for(const label of r.pendidikan) unique.add(label);
          else if(r[k]) unique.add(r[k]);
        }
        options[k]=[...unique].sort(compare);
      }
      return options;
    }
    const q=(p.q||"").trim().toLowerCase();
    const hits=group.filter(r=>fields.slice(0,3).every(k=>!p[k]||r[k]===p[k])
      && matchesEducation(r.pendidikan,p.nama_pendidikan)
      && r.jumlah>=Number(p.kuota||0)
      && (!q||[r.nama_jabatan,r.instansi,r.lokasi_formasi].some(v=>(v||"").toLowerCase().includes(q))));
    hits.sort((a,b) => {
      if (p.sort==="nama") return compare(a.nama_jabatan.toLowerCase(),b.nama_jabatan.toLowerCase())
        || compare(a.instansi,b.instansi) || compare(a.id,b.id);
      if (p.sort==="gaji") {
        const salaryOrder=compare(b.penghasilan_max ?? -Infinity, a.penghasilan_max ?? -Infinity);
        if (salaryOrder) return salaryOrder;
      }
      return b.jumlah-a.jumlah || compare(a.nama_jabatan,b.nama_jabatan) || compare(a.id,b.id);
    });
    const pages=Math.max(1,Math.ceil(hits.length/pageSize));
    const page=Math.max(1,Math.min(Number(p.page)||1,pages));
    return {rows:hits.slice((page-1)*pageSize,page*pageSize),total:hits.length,
      quota:hits.reduce((sum,r)=>sum+r.jumlah,0),group_total:group.length,page,pages};
  }
  return request;
})();
