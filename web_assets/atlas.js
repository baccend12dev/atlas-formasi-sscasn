"use strict";
const $ = id => document.getElementById(id);
const fmt = n => Number(n).toLocaleString("id-ID");
const labels = {event:"Seleksi",sub:"Instansi / jenis pengadaan",nama_jabatan:"Nama jabatan",lokasi_formasi:"Lokasi penempatan",jenis_formasi:"Jenis formasi",nama_pendidikan:"Kualifikasi pendidikan"};
const keys = Object.keys(labels);
const state = {page:1, selected:null, results:0, filters:0, detail:0};
const columns = document.querySelector(".columns");
const query = new URLSearchParams(location.search);
let applicantSnapshot, showAllApplicants = false;
let timer;
function node(tag,text,css) {
  const item = document.createElement(tag);
  if (text != null) item.textContent = text;
  if (css) item.className = css;
  return item;
}
async function api(route, params={}) {
  if (window.atlasStatic) return window.atlasStatic(route, params);
  const response = await fetch("/api/"+route+"?"+new URLSearchParams(params));
  if (!response.ok) throw Error("Permintaan gagal. Muat ulang halaman untuk mencoba kembali.");
  return response.json();
}
function fail(error) { $("error").textContent = error.message; }
function badge(text,css="") { return node("span",text,"tag "+css); }
function decimal(n) { return Number(n).toLocaleString("id-ID",{maximumFractionDigits:2}); }
function logo(record) {
  const box = node("span",null,"logo");
  box.setAttribute("aria-hidden","true");
  if (record.logo) { const img = node("img"); img.alt=""; img.src="./logos/"+encodeURIComponent(record.logo); box.append(img); }
  else box.textContent = record.instansi.slice(0,1);
  return box;
}
function tags(r) {
  const b = node("div",null,"badges");
  b.append(badge(r.nama_event),badge(r.jenis_pengadaan,"rose"));
  return b;
}
let listScroll = 0;
function backToList() {
  columns.classList.remove("reading");
  const active = document.querySelector(".card[aria-pressed=true]");
  if (active) active.focus({preventScroll:true});
  window.scrollTo(0,listScroll);
}
function card(r) {
  const item=node("li"), button=node("button",null,"card");
  button.dataset.id=r.id; button.setAttribute("aria-pressed","false");
  const head=node("div",null,"cardhead"), heading=node("div");
  heading.append(node("strong",r.nama_jabatan),node("p",r.instansi,"agency"));
  head.append(logo(r),heading);
  const place=node("p",r.lokasi_formasi,"location"); place.title=r.lokasi_formasi;
  const foot=node("div",null,"cardfoot");
  foot.append(tags(r),node("span",r.jenis_formasi+" · "+fmt(r.jumlah)+" kebutuhan","minor"));
  button.append(head,place);
  if ($("sort").value==="gaji") {
    const amount=r.penghasilan_max==null?"Tidak tercantum":"Rp "+fmt(r.penghasilan_max);
    button.append(node("p","Estimasi gaji maksimum: "+amount,"agency"));
  }
  button.append(foot); item.append(button);
  button.onclick=()=>select(r.id,true).catch(fail);
  return item;
}
function range(min,max,format,suffix="") {
  if (min==null && max==null) return "Tidak tersedia";
  if (min==null) return "Hingga "+format(max)+suffix;
  if (max==null) return "Mulai "+format(min)+suffix;
  return format(min)+" – "+format(max)+suffix;
}
function section(title,content) {
  const section=node("section");
  section.append(node("h3",title),typeof content==="string"?node("p",content):content);
  return section;
}
function plainText(html) {
  const template=document.createElement("template");
  template.innerHTML=(html||"").replace(/<br\s*\/?>/gi,"\n").replace(/<\/p>/gi,"\n");
  return template.content.textContent.trim();
}
function showDetail(d) {
  const panel=$("detail"), back=node("button","Kembali ke daftar","plain");
  back.id="mobileBack"; back.onclick=backToList;
  const head=node("div",null,"detailhead"), heading=node("div");
  heading.append(node("h2",d.nama_jabatan),node("p",d.instansi,"agency"),tags(d));
  head.append(logo(d),heading);
  const national=/casn nasional/i.test(d.nama_event);
  const link=node("a",national?"Portal pendaftaran":"Lihat di SSCASN","action");
  link.href=national?"https://daftar-sscasn.bkn.go.id/login":"https://sscasn.bkn.go.id/daftar-formasi/";
  link.target="_blank"; link.rel="noopener noreferrer";
  const actions=node("div",null,"detail-actions"), copy=node("button","Salin teks","copy-button");
  copy.type="button";
  copy.setAttribute("aria-live","polite");
  actions.append(copy,link);head.append(actions);
  const facts=node("dl",null,"facts");
  const money=n=>"Rp "+fmt(n);
  const factValues=[
    ["Kebutuhan",fmt(d.jumlah)+" orang"],["Jenis formasi",d.jenis_formasi],
    ["Rentang usia",range(d.usia_min,d.usia_max,fmt," tahun")],
    ["Estimasi gaji",range(d.penghasilan_min,d.penghasilan_max,money)]];
  for(const [name,value] of factValues) {
    const fact=node("div");fact.append(node("dt",name),node("dd",value));facts.append(fact);
  }
  const sections=node("div",null,"sections"), edu=node("div",null,"edu");
  for(const label of d.pendidikan) edu.append(node("span",label));
  const locationText=d.lokasi_formasi||"Tidak tersedia";
  const description=plainText(d.jobdesc)||"Tidak tersedia";
  sections.append(section("Lokasi penempatan",locationText),
    section("Kualifikasi pendidikan",d.pendidikan.length?edu:"Tidak tersedia"),
    section("Deskripsi pekerjaan",description));
  const shareText=[
    "Jabatan: "+d.nama_jabatan, "Instansi: "+d.instansi,
    "Seleksi: "+d.nama_event, "Jenis pengadaan: "+d.jenis_pengadaan, "",
    ...factValues.map(([label,value])=>label+": "+value),
    "Lokasi penempatan: "+locationText, "",
    "Kualifikasi pendidikan:", ...(d.pendidikan.length?d.pendidikan.map(label=>"- "+label):["Tidak tersedia"]),
    "", "Deskripsi pekerjaan:", description
  ].join("\n");
  copy.onclick=async()=>{
    try {
      await navigator.clipboard.writeText(shareText);
      copy.textContent="Tersalin";
    } catch {
      let manual=panel.querySelector(".manual-copy");
      if(!manual) {
        manual=node("textarea",null,"manual-copy");
        manual.readOnly=true;
        manual.setAttribute("aria-label","Teks formasi untuk disalin");
        head.after(manual);
      }
      manual.value=shareText; manual.focus(); manual.select();
      copy.textContent="Salin teks terpilih";
    }
  };
  const docs=node("ol",null,"docs");
  for(const doc of d.persyaratan) {
    const li=node("li",plainText(doc.nama));
    const rule=doc.jenis_formasi_nama?"Wajib bagi pelamar formasi "+doc.jenis_formasi_nama:
      doc.wajib_label || (doc.mandatory===1?"Wajib":"");
    if(rule)li.append(node("small",rule));
    docs.append(li);
  }
  sections.append(section("Persyaratan administrasi · "+docs.children.length+" dokumen",docs.children.length?docs:"Tidak tercantum"),
    section("Informasi seleksi","Periode "+(d.periode??"—")+" · Kode jabatan "+(d.jabatan_kode??"—")+"\nID formasi "+d.id));
  panel.replaceChildren(back,head,facts,sections);panel.scrollTop=0;
}
async function select(id,fromClick) {
  const version=++state.detail; state.selected=id;
  for(const b of document.querySelectorAll(".card")) b.setAttribute("aria-pressed",String(b.dataset.id===id));
  $("detail").replaceChildren(node("p","Memuat detail formasi…","empty"));
  if(fromClick && matchMedia("(max-width:720px)").matches) {
    listScroll=window.scrollY;
    columns.classList.add("reading");$("detail").focus();$("detail").scrollIntoView({block:"start"});
  }
  let d;
  try {
    d=await api("detail",{id});
  } catch(error) {
    if(version===state.detail && columns.classList.contains("reading")) backToList();
    throw error;
  }
  if(version===state.detail)showDetail(d);
}
function params() {
  return Object.fromEntries([...keys,"q","kuotaMin","sort"].map(k=>[k,$(k).value]));
}
async function load() {
  const version=++state.results, p=params();
  const d=await api("results",{...p,kuota:p.kuotaMin,page:state.page});
  if(version!==state.results)return;
  $("error").textContent="";state.page=d.page;
  const url=new URL(location.href);url.search="";
  for(const [k,v] of Object.entries(p))if(v && !(k==="sort" && v==="kuota"))url.searchParams.set(k,v);
  if(d.page>1)url.searchParams.set("page",d.page);
  history.replaceState(null,"",url);
  const active=[...keys,"q","kuotaMin"].filter(k=>p[k]).length;
  $("count").replaceChildren(badge("Total "+fmt(d.group_total)+" formasi"),
    node("span",fmt(d.total)+" hasil · "+fmt(d.quota)+" kebutuhan"),badge(active+" filter aktif","rose"));
  $("page").textContent=d.page+" / "+fmt(d.pages);
  $("prev").disabled=d.page<=1;$("next").disabled=d.page>=d.pages;
  $("list").replaceChildren(...d.rows.map(card));
  if(!d.rows.length) {
    state.detail++;state.selected=null;columns.classList.remove("reading");
    $("list").append(node("li","Tidak ada formasi yang sesuai. Coba ubah filter.","empty"));
    $("detail").replaceChildren(node("p","Tidak ada detail untuk hasil ini.","empty"));return;
  }
  const selected=d.rows.find(r=>r.id===state.selected)||d.rows[0];
  await select(selected.id,false);
}
// The select stores the committed API value. The text box holds a temporary search.
const searchControls = new Map();

function searchableFilter(select, title) {
  const field = node("div", null, "filter-combo");
  const label = node("label", title);
  const input = node("input");
  input.id = select.id + "-search";
  label.htmlFor = input.id;
  input.type = "text";
  input.placeholder = "Semua ? ketik untuk mencari";
  input.autocomplete = "off";
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");

  const list = node("ul", null, "filter-options");
  list.id = select.id + "-options";
  list.hidden = true;
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", title);
  input.setAttribute("aria-controls", list.id);
  select.hidden = true;
  field.append(label, input, list, select);

  let active = -1;
  let matches = [];
  function close() {
    list.hidden = true;
    list.replaceChildren();
    active = -1;
    input.removeAttribute("aria-activedescendant");
    input.setAttribute("aria-expanded", "false");
    input.value = select.value ? select.selectedOptions[0].text : "";
  }
  function highlight(index) {
    list.children[active]?.classList.remove("highlight");
    active = index;
    const row = list.children[active];
    if (!row || !matches.length) {
      input.removeAttribute("aria-activedescendant");
      return;
    }
    row.classList.add("highlight");
    input.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({block:"nearest"});
  }
  function show(term) {
    const words = term.toLocaleLowerCase("id").trim().split(/\s+/);
    matches = Array.from(select.options).filter(option => {
      const text = option.text.toLocaleLowerCase("id");
      return words.every(word => text.includes(word));
    });
    const items = document.createDocumentFragment();
    matches.forEach((option, i) => {
      const row = node("li", option.text);
      row.id = list.id + "-" + i;
      row.dataset.index = String(i);
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", String(option.selected));
      items.append(row);
    });
    if (!matches.length) items.append(node("li", "Pilihan tidak ditemukan", "no-match"));
    list.replaceChildren(items);
    list.hidden = false;
    list.scrollTop = 0;
    input.setAttribute("aria-expanded", "true");
    active = -1;
    highlight(term.trim() && matches.length ? 0 : -1);
  }
  function commit(index) {
    const option = matches[index];
    if (!option) return;
    const changed = select.value !== option.value;
    select.value = option.value;
    close();
    if (changed) select.dispatchEvent(new Event("change"));
  }
  input.onfocus = () => { input.select(); show(""); };
  input.onclick = () => { if (list.hidden) { input.select(); show(""); } };
  input.oninput = () => show(input.value);
  input.onblur = close;
  input.onkeydown = event => {
    if (event.isComposing) return;
    if (event.key === "Escape") { close(); input.select(); return; }
    if (event.key === "Enter" && !list.hidden) {
      event.preventDefault();
      if (active >= 0) commit(active);
      return;
    }
    if (!["ArrowDown","ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    if (list.hidden) show("");
    if (matches.length) highlight(event.key === "ArrowDown"
      ? Math.min(active + 1, matches.length - 1)
      : active < 0 ? matches.length - 1 : Math.max(active - 1, 0));
  };
  list.onmousedown = event => event.preventDefault();
  list.onclick = event => {
    const row = event.target.closest("[data-index]");
    if (row) commit(Number(row.dataset.index));
  };
  searchControls.set(select.id, close);
  return field;
}

function showEventChoices(events, selected) {
  const group=$("eventChoices");
  const choices=[["","Semua seleksi"], ...events];
  const value=choices.some(([id])=>id===selected) ? selected : "";
  $("event").value=value;
  choices.forEach(([id,title],index)=>{
    let label=group.children[index];
    if (!label) {
      label=node("label");
      const radio=node("input");
      radio.type="radio";
      radio.name="seleksi";
      radio.onchange=()=>{
        $("event").value=radio.value;
        $("event").dispatchEvent(new Event("change"));
      };
      label.append(radio,node("span"));
      group.append(label);
    }
    const [radio,caption]=label.children;
    radio.value=id;
    radio.checked=id===value;
    caption.textContent=title;
  });
  while(group.children.length>choices.length) group.lastElementChild.remove();
}

async function refreshFilters(initial=false) {
  const version=++state.filters;
  const data=await api("filters",{event:initial?query.get("event")||"":$("event").value,sub:initial?query.get("sub")||"":$("sub").value});
  if(version!==state.filters)return;
  showEventChoices(data.event,initial?query.get("event"):$("event").value);
  for(const k of keys.slice(1)) {
    const input=$(k), selectValue=initial?query.get(k):input.value;
    input.replaceChildren(new Option("Semua",""));
    const choices=document.createDocumentFragment();
    for(const opt of data[k]) {const [v,l]=Array.isArray(opt)?opt:[opt,opt];choices.append(new Option(l,v));}
    input.append(choices);input.value=selectValue||"";if(input.selectedIndex<0)input.selectedIndex=0;
    searchControls.get(k)();
  }
  await load();
}
$("mobileFilter").onclick=()=>{
  const expanded=$("controls").classList.toggle("expanded");
  $("mobileFilter").setAttribute("aria-expanded",String(expanded));
  $("mobileFilter").textContent=expanded?"Tutup filter":"Filter";
};
function restart() {state.page=1;state.results++;state.detail++;columns.classList.remove("reading");}
for(const [key,title] of Object.entries({...labels,kuotaMin:"Kuota minimum"})) {
  if(key==="event")continue;
  const label=node("label",title), input=node(key==="kuotaMin"?"input":"select");input.id=key;
  if(key==="kuotaMin"){input.type="number";input.min="0";input.placeholder="0";}
  if(key==="kuotaMin") { label.append(input); $("controls").append(label); }
  else $("controls").append(searchableFilter(input,title));
}
for(const k of keys)$(k).onchange=()=>{
  restart();
  if(k==="event"||k==="sub") {
    if(k==="event")$("sub").value="";
    for(const key of keys.slice(2))$(key).value="";
    refreshFilters().catch(fail);
  } else load().catch(fail);
};
for(const k of ["q","kuotaMin"])$(k).oninput=()=>{
  restart();clearTimeout(timer);timer=setTimeout(()=>load().catch(fail),180);
};
$("sort").onchange=()=>{restart();load().catch(fail)};
for(const [id,step] of [["prev",-1],["next",1]])$(id).onclick=()=>{
  state.page+=step;load().then(()=>$("count").scrollIntoView({block:"start"})).catch(fail);
};
$("reset").onclick=()=>{
  restart();clearTimeout(timer);
  for(const k of [...keys,"q","kuotaMin"])$(k).value="";
  $("sort").value="kuota";refreshFilters().catch(fail);
};
function competition(ratio) {
  if (ratio>=20) return ["Sangat ketat","very-tight"];
  if (ratio>=5) return ["Ketat","tight"];
  if (ratio>=1) return ["Sedang","medium"];
  return ["Longgar","relaxed"];
}
function applicantLink(row) {
  const link=node("a",row.instansi);
  link.href="?sub="+encodeURIComponent(row.instansi);
  link.title="Lihat formasi "+row.instansi;
  return link;
}
function renderHighlights() {
  const byRatio=[...applicantSnapshot.rows].sort((a,b)=>b.applicants/b.quota-a.applicants/a.quota);
  const fill=(id,rows)=>{
    const items=rows.map(row=>{
      const item=node("li"), value=node("strong",decimal(row.applicants/row.quota)+" : 1");
      item.append(applicantLink(row),value);return item;
    });
    $(id).replaceChildren(...items);
  };
  fill("tightestAgencies",byRatio.slice(0,3));
  fill("loosestAgencies",byRatio.slice(-3).reverse());
}
function applicantMetric(label,value) {
  const item=node("div");
  item.append(node("span",label),node("strong",value));
  return item;
}
function renderApplicants() {
  if (!applicantSnapshot) return;
  const rows = [...applicantSnapshot.rows];
  const order = $("applicantSort").value;
  rows.sort((a,b) => {
    if (order==="competition") return b.applicants/b.quota-a.applicants/a.quota;
    if (order==="relaxed") return a.applicants/a.quota-b.applicants/b.quota;
    if (order==="submitRate") return b.submitted/b.applicants-a.submitted/a.applicants;
    return b.applicants-a.applicants;
  });
  const visible = showAllApplicants ? rows : rows.slice(0,8);
  const maximum=Math.max(...applicantSnapshot.rows.map(row=>row.applicants));
  const items=visible.map((row,index)=>{
    const ratio=row.applicants/row.quota, submitRate=row.submitted/row.applicants;
    const [status,statusClass]=competition(ratio);
    const item=node("li",null,"applicant-row");
    const rank=node("span",String(index+1),"applicant-rank");
    const content=node("div",null,"applicant-row-content");
    const heading=node("div",null,"applicant-row-head");
    heading.append(applicantLink(row),badge(status,"competition-badge "+statusClass));
    const track=node("div",null,"applicant-track"), applicants=node("div",null,"applicant-bar");
    const submitted=node("div",null,"submitted-bar");
    applicants.style.width=(100*row.applicants/maximum).toFixed(2)+"%";
    submitted.style.width=(100*submitRate).toFixed(2)+"%";
    applicants.append(submitted);track.append(applicants);
    const metrics=node("div",null,"applicant-metrics");
    metrics.append(applicantMetric("Pelamar",fmt(row.applicants)),
      applicantMetric("Submit",fmt(row.submitted)+" ("+decimal(100*submitRate)+"%)"),
      applicantMetric("Kebutuhan",fmt(row.quota)),applicantMetric("Persaingan",decimal(ratio)+" : 1"));
    content.append(heading,track,metrics);
    item.append(rank,logo(row),content);return item;
  });
  $("applicantRows").replaceChildren(...items);
  $("applicantMore").hidden=rows.length<=8;
  $("applicantMore").textContent=showAllApplicants?"Tampilkan ringkas":"Tampilkan semua "+rows.length+" instansi";
}
async function loadApplicants() {
  applicantSnapshot=await api("applicants");
  $("applicantTotal").textContent=fmt(applicantSnapshot.total_applicants);
  $("submittedTotal").textContent=fmt(applicantSnapshot.total_submitted);
  $("applicantQuota").textContent=fmt(applicantSnapshot.total_quota);
  $("submitRate").textContent=decimal(100*applicantSnapshot.total_submitted/applicantSnapshot.total_applicants)+"% dari pelamar";
  $("averageCompetition").textContent=decimal(applicantSnapshot.total_applicants/applicantSnapshot.total_quota)+" : 1";
  const date=new Intl.DateTimeFormat("id-ID",{dateStyle:"long",timeStyle:"short",timeZone:"Asia/Jakarta"})
    .format(new Date(applicantSnapshot.as_of));
  $("applicantDate").textContent="Data BKN per "+date+" WIB · diperbarui saat BKN merilis snapshot baru";
  $("applicantSource").href=applicantSnapshot.source_url;
  $("applicantSource").textContent="Sumber: "+applicantSnapshot.source_label;
  renderHighlights();
  renderApplicants();
}
$("applicantSort").onchange=renderApplicants;
$("applicantMore").onclick=()=>{showAllApplicants=!showAllApplicants;renderApplicants();};
function setApplicantExpanded(expanded) {
  $("applicantPanel").hidden=!expanded;
  $("applicantToggle").setAttribute("aria-expanded",String(expanded));
  $("applicantToggle").querySelector("b").textContent=expanded?"Tutup statistik":"Lihat jumlah pendaftar";
  if (expanded) $("applicantPanel").scrollIntoView({block:"start",behavior:"smooth"});
}
$("applicantToggle").onclick=()=>setApplicantExpanded($("applicantPanel").hidden);
$("applicantMinimize").onclick=()=>{
  setApplicantExpanded(false);
  $("applicantToggle").scrollIntoView({block:"center",behavior:"smooth"});
};
async function start() {
  const s=await api("summary");
  for(const k of ["total","kuota","instansi"])$(k).textContent=fmt(s[k]);
  $("date").textContent="Snapshot lokal · "+new Intl.DateTimeFormat("id-ID",{dateStyle:"long",timeZone:"Asia/Jakarta"}).format(new Date(s.snapshot));
  for(const k of ["q","kuotaMin","sort"])if(query.has(k))$(k).value=query.get(k);
  state.page=Math.max(1,parseInt(query.get("page"),10)||1);
  await Promise.all([refreshFilters(true),loadApplicants()]);
}
start().catch(fail);
