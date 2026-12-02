"use strict";
const $=s=>document.querySelector(s),$$=s=>Array.from(document.querySelectorAll(s));
const E=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const option=(k,t,v)=>`<option value="${E(k)}"${k===v?" selected":""}>${E(t)}</option>`;
const btn=(id,title,cl="",disabled=false)=>`<button type="button" id="${id}" class="btn ${cl}"${disabled?" disabled":""}>${E(title)}</button>`;
const pretty=x=>String(x??"").replaceAll("_"," ").replaceAll("-"," ").replace(/^./,s=>s.toUpperCase());
const stamp=(s,cl)=>`<span class="badge ${cl||""}">${E(s)}</span>`;
const S={data:null,token:"",tab:"proof",open:false,focus:"",traceKey:"",status:"all",search:"",page:0,published:"",busy:false};

// Compare recorded contract and landing values, not URL spelling. A missing or
// unverified page must never become a successful check merely by matching text.
function journeyTrace(c) {
  const expected=pageInfo(c.to), previous=pageInfo(c.old.landed_page), current=pageInfo(c.new.landed_page);
  const segment=(p,field,fragment) => !p ? null : field==="fragment" ? (fragment||"") : p[field];
  const display=(field,value) => value==null ? "Not reached" : field==="fragment" ? value ? "#"+value : "No fragment" : String(value);
  const fields=[["edition","edition","Edition"],["language","lang","Language"],["topic","topic","Article"],["section","fragment","Section"]];
  const lines=fields.map(([name,field,label])=>{
    const a=segment(expected,field,c.fragment), b=segment(previous,field,c.old.fragment), n=segment(current,field,c.new.fragment);
    let state="match", verdict="Matches";
    if(n==null){state="unreached";verdict="Not reached"}
    else if(c.new.status==="landing_identity"){state="unreached";verdict="Identity unverified"}
    else if(field==="fragment" && ["missing_fragment","ambiguous_fragment"].includes(c.new.status)){
      state="mismatch";verdict=c.new.status==="ambiguous_fragment"?"Ambiguous anchor":"Anchor not found";
    } else if(a!==n) {
      state=c.new.status==="permitted_fallback"?"permitted":"mismatch";
      verdict=state==="permitted"?"Allowed fallback":"Differs";
    }
    return '<tr class="trace-step" data-segment="'+name+'" data-state="'+state+'"><th scope="row">'+label+'</th><td data-label="Contract">'+E(display(field,a))+'</td><td data-label="Baseline">'+E(display(field,b))+'</td><td data-label="Release">'+E(display(field,n))+'</td><td data-label="Finding"><b>'+verdict+'</b></td></tr>';
  });
  return '<details class="fold trace" id="journey-trace"'+(S.traceKey===c.id?' open':'')+'><summary id="trace-toggle">Trace destination segments</summary><div class="trace-body"><div class="trace-intro"><p>Follow the current landing from edition to section. Each row compares the recorded values; the full route verdict remains above.</p>'+btn("replay-trace","Replay comparison")+'</div><table class="trace-table"><caption>Destination comparison</caption><thead><tr><th scope="col">Segment</th><th scope="col">Contract</th><th scope="col">Baseline</th><th scope="col">Release</th><th scope="col">Finding</th></tr></thead><tbody>'+lines.join("")+'</tbody></table><p class="trace-result"><b>Route verdict:</b> '+E(pretty(c.new.status))+' · '+E(c.new.reason)+'</p></div></details>';
}
function wireTrace(){
  const trace=$("#journey-trace");
  if(!trace)return;
  const id=S.focus, replay=$("#replay-trace");
  const play=()=>{
    trace.classList.remove("trace-playing");
    if(!matchMedia("(prefers-reduced-motion: no-preference)").matches)return;
    void trace.offsetWidth;
    trace.classList.add("trace-playing");
  };
  replay.onclick=()=>{
    play();
    if(!trace.getAnimations?.({subtree:true})?.length){
      const result=trace.querySelector(".trace-result");
      result.tabIndex=-1;
      result.focus({preventScroll:false});
    }
  };
  trace.ontoggle=()=>{
    if(!trace.isConnected)return;
    if(trace.open){if(S.traceKey!==id){S.traceKey=id;play()}}
    else if(S.traceKey===id)S.traceKey="";
  };
}
// Elements under #desk are replaced after API commits. Restore the logical
// control rather than a positional sibling, even if the user tabbed meanwhile.
function focusMark(){
  const e=document.activeElement;
  if(!e||!e.closest("#desk"))return null;
  if(e.matches(".check,.pick-edit"))return {type:e.matches(".check")?".check":".pick-edit",key:e.dataset.id};
  if(e.id)return {id:e.id,check:e.id==="toggle-edit"?S.focus:null};
  return null;
}
function restoreFocus(mark){
  if(!mark)return;
  let e=mark.id?document.getElementById(mark.id):$$(mark.type).find(n=>n.dataset.id===mark.key);
  if(mark.check&&mark.check!==S.focus)e=null;
  if(!e||e.disabled)e=$$(".check").find(n=>n.dataset.id===S.focus)||$("#status")||$("#export-name")||$("#zip-old");
  if(e&&e!==document.activeElement)e.focus({preventScroll:true});
}
let t;
function notice(x,bad=false){clearTimeout(t);const e=$("#toast");e.hidden=false;e.classList.toggle("bad",bad);e.textContent=x;t=setTimeout(()=>e.hidden=true,bad?10000:3800)}
function showError(err){const msg=err.message||"Could not complete this local operation.";let p=$("#problem");if(p){p.textContent=msg;p.hidden=false}notice(msg,true)}
async function op(fn,el){if(S.busy)return;S.busy=true;const button=el?.tagName==="BUTTON"?el:null;if(button){button.setAttribute("aria-busy","true");button.setAttribute("aria-disabled","true")}try{await fn()}catch(e){showError(e)}finally{S.busy=false;if(button?.isConnected){button.removeAttribute("aria-busy");button.removeAttribute("aria-disabled")}}}
const hook=(id,fn)=>{const e=document.getElementById(id);if(e)e.onclick=evt=>op(fn,evt.currentTarget)};
const problem=()=>'<div class="error" id="problem" role="alert" hidden></div>';
function accept(d){if(d.audit_id!==S.data?.audit_id){S.focus=S.traceKey=S.published="";S.search="";S.status="all";S.page=0}S.data=d}
async function load(){const x=await fetch("/api/state",{cache:"no-store"}),d=await x.json();if(!x.ok)throw Error(d.error?.message||"Unable to open the local audit.");S.token=d.token;accept(d)}
async function api(path,b,blob=false){const r=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json","X-Proof-Token":S.token},body:JSON.stringify(b)});if(!r.ok){const x=await r.json();throw Error(x.error?.message||x.error?.code||"Local request failed.")}return blob?r.blob():r.json()}
function go(tab){S.tab=tab;S.open=false;if(location.hash!=="#"+tab)history.replaceState(null,"","#"+tab);draw();window.scrollTo(0,0)}
function lead(title,desc){let d=S.data;return `<div class="opener"><div><h1>${E(title)}</h1><p>${E(desc)}</p></div>${d.initialized?`<div class="right"><label>Audit <select id="audit-select">${d.sessions.map(m=>option(m.audit_id,`${m.audit_id.slice(0,9)} / ${m.created_at.slice(0,10)}`,d.audit_id)).join("")}</select></label>${btn("new-audit","Compare archives")}</div>`:""}</div>`}
function intake(){return `<div class="opener"><div><h1>Open a reader proof</h1><p>Compare the journeys readers can take in two editions of a static documentation site.</p></div></div><section class="box"><h2>Choose publication material</h2><p class="subtle">Both archives are inspected as data. Uploaded HTML and scripts are never served or run.</p><div class="intake">${[["zip-old","Baseline ZIP","The previously accepted edition.","",".zip"],["zip-new","Release ZIP","The edition you want to proof.","new",".zip"],["contract-file","Reader contract","Expected edition, language, topic and section.","contract",".json"]].map(([id,title,desc,cl,ext])=>`<label class="file ${cl}"><b>${title}</b><small>${desc}</small><input type="file" id="${id}" accept="${ext}"></label>`).join("")}</div><p class="subtle">Up to 32 MiB per ZIP and 256 KiB per UTF-8 contract. Inputs stay in a local, immutable snapshot. A corrected archive opens a separate audit.</p><div class="actions mt">${btn("open-files","Proof reader journeys","primary")}${S.data.initialized?btn("cancel","Cancel"):""}</div>${problem()}</section>`}
async function file(id,limit){let f=$(id).files[0];if(!f)throw Error("Choose the two site ZIPs and a reader contract.");if(!f.size||f.size>limit)throw Error("A file is empty or exceeds the input limit.");const raw=new Uint8Array(await f.arrayBuffer()),parts=[];for(let i=0;i<raw.length;i+=16384)parts.push(String.fromCharCode(...raw.subarray(i,i+16384)));return btoa(parts.join(""))}
function wireIntake(){hook("cancel",()=>{S.open=false;draw();$("#new-audit").focus()});hook("open-files",async()=>{const [old,n,contract]=await Promise.all([file("#zip-old",32<<20),file("#zip-new",32<<20),file("#contract-file",256<<10)]);accept(await api("create",{old,new:n,contract}));go("proof");$("#status").focus();notice("Reader journeys audited. Source ZIPs unchanged.")})}
const rows=()=>S.data.report.checks;
const editFor=id=>S.data.report.edits.find(v=>v.id===id);
function listing(){let q=S.search.toLowerCase();return rows().filter(c=>{const n=c.new,ok=S.status==="all"||(S.status==="errors"?!n.ok:S.status==="repairable"?Boolean(editFor(c.id)):S.status==="selected"?S.data.selected.includes(c.id):n.status===S.status);return ok&&(!q||[c.id,c.from,c.to,c.subject_id,c.kind,n.status,n.landed_page].join(" ").toLowerCase().includes(q))})}
function pageInfo(id){if(id===null||id===undefined)return null;return typeof id==="object"?id:S.data.report.contract.pages.find(v=>v.id===id)}
function pid(x){return typeof x==="object"&&x!==null?x.id:x}
function pageTitle(v){const p=pageInfo(v);return p?`${p.topic} / ${p.lang} / ${p.edition}`:pid(v)??"No page reached"}
function metrics(){const d=S.data,r=d.report,c=r.counts;const values=[[c.checks,"Contract checks",""],[c.remaining,"Failed in release",""],[c.repairable,"Proposed href edits","good"],[d.selected.length,"Selected for candidate","good"]];return `<div class="stats">${values.map(([n,s,cl])=>`<div class="stat ${cl}"><b>${E(n)}</b><small>${s}</small></div>`).join("")}</div>`}
function ensure(){const list=listing();if(S.page<0||S.page*100>=list.length)S.page=0;const slice=list.slice(S.page*100,S.page*100+100);if(!slice.some(x=>x.id===S.focus))S.focus=slice[0]?.id||"";return {list,slice}}
function listHTML(slice){return slice.length?slice.map(c=>`<button type="button" class="check" data-id="${E(c.id)}" data-status="${E(c.new.status)}" data-kind="${E(c.kind)}" aria-pressed="${c.id===S.focus}"><b>${E(pretty(c.id))}</b><small>${E(pretty(c.new.status))}${S.data.selected.includes(c.id)?' · <span class="marked">Edit selected</span>':""}</small></button>`).join(""):'<p class="empty">No matching checks. Try another filter.</p>'}
function side(c,side){const e=c[side],p=pageInfo(e.landed_page),archive=side==="old"?"Baseline":"Current release";return `<section class="proofcol" id="${side}-proof"><div class="colhead"><h3>${archive}</h3>${stamp(pretty(e.status),e.ok?"ok":"warn")}</div><dl class="meta"><div><dt>Actual landing</dt><dd>${E(pageTitle(e.landed_page))}</dd></div><div><dt>Page ID / fragment</dt><dd><code>${E(pid(e.landed_page)??"—")}${e.fragment?"#"+E(e.fragment):""}</code></dd></div><div><dt>Source href</dt><dd><code>${e.href===null||e.href===undefined?"No href found":E(e.href)||"(empty)"}</code></dd></div></dl><p class="proofnote">${E(e.reason)}</p></section>`}
function detail(){const d=S.data,r=d.report,c=rows().find(x=>x.id===S.focus);if(!c)return '<p class="empty">Choose a journey or alternate link to inspect its proof.</p>';const edit=editFor(c.id),contract=[...(r.contract.journeys||[]),...(r.contract.alternates||[])].find(v=>v.id===c.id),fallback=contract?.fallback;return `<div class="paperhead"><div class="strap">${stamp(c.kind==="alternate"?"Alternate link":"Reader journey","alt")}${stamp(pretty(c.change),c.change==="regression"?"warn":"")}</div><h2 class="name">${E(pretty(c.id))}</h2><p class="locator">From ${E(c.from)} · ${c.kind==="alternate"?"hreflang":"anchor"}: ${E(c.subject_id||"—")}</p></div><div class="expect"><strong>Contract destination</strong><span>${E(pageTitle(c.to))}</span><code>${E(c.to)}${c.fragment?"#"+E(c.fragment):""}</code>${fallback?`<span>Fallback: ${E(fallback.to)} only if the target member is absent.</span>`:""}</div><div class="spread">${side(c,"old")}${side(c,"new")}</div>${journeyTrace(c)}<div class="selection">${edit?`<label><input type="checkbox" id="toggle-edit"${d.selected.includes(c.id)?" checked":""}> Select this href edit for the candidate</label><div class="edit"><span>Before</span><code>${E(edit.expected_old)}</code><span>Replace</span><code class="replacement">${E(edit.new)}</code></div><p class="subtle mt">Only the selected href attribute changes. The source ZIP remains untouched.</p>`:`<p class="subtle"><b>${c.new.ok?"No edit needed.":"No safe href edit proposed."}</b> ${c.new.ok?"The current journey satisfies its contract.":"Correct the source documentation and import a newly built archive."}</p>`}</div><details class="fold"><summary>Resolution trail &amp; source member</summary><p>Baseline: <code>${E(c.old.chain?.join(" → ")||"No route")}</code></p><p>Current: <code>${E(c.new.chain?.join(" → ")||"No route")}</code></p>${edit?`<p>Member: <code>${E(edit.member)}</code><br>Member SHA-256: <code>${E(edit.member_sha256)}</code></p>`:""}</details>${problem()}`}
function proof(){const d=S.data,{list,slice}=ensure();return lead("Reader journey proofs","Check where an edition or language switch actually lands—not just whether its href exists.")+metrics()+`<div class="layout"><aside class="rail"><div class="railhead"><h2>Proof index</h2><p>Journeys and alternate links</p><div class="tools"><label class="field">Show<select id="status">${[["all","All checks"],["errors","Failed checks"],["repairable","Proposed edits"],["selected","Selected edits"],["permitted_fallback","Permitted home fallback"],["exact","Exact matches"]].map(([v,t])=>option(v,t,S.status)).join("")}</select></label><label class="field">Find<input id="search" type="search" placeholder="Journey, page ID or outcome" value="${E(S.search)}"></label></div></div><div id="checklist" class="checklist">${listHTML(slice)}</div>${list.length>100?`<div class="pager">${btn("prev","Previous","small",!S.page)} ${btn("next","Next","small",(S.page+1)*100>=list.length)}</div>`:""}</aside><article class="paper" id="check-proof">${detail()}</article></div>`}
async function choose(id,checked){const selected=new Set(S.data.selected);checked?selected.add(id):selected.delete(id);accept(await api("select",{audit_id:S.data.audit_id,ids:[...selected],revision:S.data.revision}));draw();notice(checked?"Href selected for the candidate.":"Href removed from the plan.")}
function bindRows(){wireTrace();for(const e of $$(".check"))e.onclick=evt=>{if(S.busy)return;if(S.focus!==e.dataset.id)S.traceKey="";S.focus=e.dataset.id;refreshPanels(true);if(evt.detail>0&&innerWidth<=635)$("#check-proof").scrollIntoView({block:"start",behavior:"instant"})};const ck=$("#toggle-edit");if(ck)ck.onchange=()=>op(async()=>{try{await choose(S.focus,ck.checked)}catch(e){ck.checked=S.data.selected.includes(S.focus);throw e}})}
function refreshPanels(keep){const mark=focusMark();let rail=$("#checklist"),y=keep?rail.scrollTop:0;const {slice}=ensure();rail.innerHTML=listHTML(slice);rail.scrollTop=y;$("#check-proof").innerHTML=detail();bindRows();restoreFocus(mark)}
function wireProof(){bindRows();$("#status").onchange=e=>{S.status=e.target.value;S.page=0;draw()};$("#search").oninput=e=>{S.search=e.target.value;S.page=0;refreshPanels(false)};hook("prev",()=>{S.page--;draw()});hook("next",()=>{S.page++;draw()})}
function nextName(){let i=1;while(S.data.exports.some(x=>x.name===`proof-${String(i).padStart(2,"0")}`))i++;return `proof-${String(i).padStart(2,"0")}`}
function release(){const d=S.data,ed=d.report.edits,x=d.exports.find(e=>e.name===S.published)||d.exports[0];return lead("Candidate edition","Choose the exact href edits to typeset, then re-run the complete reader contract against the resulting ZIP.")+
`<div class="hand-layout"><section class="box"><h2>Correction plan</h2><p class="subtle">Revision ${E(d.revision)} · ${E(d.selected.length)} of ${ed.length} proposed edits selected</p>${ed.length?ed.map(e=>`<label class="planrow"><input class="pick-edit" type="checkbox" data-id="${E(e.id)}" ${d.selected.includes(e.id)?"checked":""}><span><b>${E(pretty(e.id))}</b><small>${E(e.expected_old)} → ${E(e.new)}</small></span></label>`).join(""):"<p class='empty'>There are no safe href edits to select.</p>"}</section><section class="box"><h2>Build a new copy</h2><p class="subtle">A named export contains the candidate ZIP and its audit report. Unselected or unrepairable journeys remain in the recheck.</p><div class="row"><label class="field">Edition name<input type="text" id="export-name" maxlength="64" value="${E(nextName())}"></label>${btn("export","Build candidate ZIP","primary")}</div><p class="subtle mt">No selections produces an unchanged copy. Existing names are never overwritten.</p>${problem()}</section></div>`+
`<section class="box archive" id="post-checks"><div class="between"><div><h2 id="recheck-heading" tabindex="-1">Candidate recheck</h2><p class="subtle">The saved report describes the exported bytes, not the edit plan.</p></div>${x?`<label class="field">Saved edition<select id="edition-select">${d.exports.map(e=>option(e.name,`${e.name} / revision ${e.revision}`,x.name)).join("")}</select></label>`:""}</div>${x?`<div class="${x.remaining?"call":"pass"}"><b>${x.remaining?"Needs work":"Contract passed"}.</b> ${E(x.before_remaining)} failed before · ${E(x.remaining)} still failed · ${E(x.selected.length)} href edit(s) selected.</div>${x.remaining?`<h3>Remaining checks</h3><ul class="remaining">${x.remaining_checks.map(c=>`<li><b>${E(c.id)}</b> · ${E(pretty(c.status))}<br><span class="subtle">${E(c.reason)}</span></li>`).join("")}</ul>`:`<p class="subtle">All obligations in this contract passed, including any explicitly permitted fallback.</p>`}<div class="actions mt">${btn("download-zip","Download candidate ZIP","tealbtn")}${btn("download-report","Download audit report")}</div><details class="fold mt"><summary>Archive and report fingerprints</summary><div class="digest mt">${Object.entries(x.hashes).map(([k,v])=>`<span>${E(k)} <code>${E(v)}</code></span>`).join("")}</div></details>`:"<p class='empty'>Build an edition to see its real recheck results here.</p>"}</section><details class="box fold"><summary>Interrupted work and recovery</summary><p>Published editions and committed plans remain intact. Recovery only clears abandoned local staging.</p>${btn("recover","Clean interrupted staging")}</details>`}
async function download(kind){const blob=await api("download",{audit_id:S.data.audit_id,name:$("#edition-select").value,kind},true),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=kind==="zip"?"candidate.zip":"report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function wireRelease(){for(const e of $$(".pick-edit"))e.onchange=()=>op(async()=>{try{await choose(e.dataset.id,e.checked)}catch(x){e.checked=S.data.selected.includes(e.dataset.id);throw x}});hook("export",async()=>{let name=$("#export-name").value;const m=await api("export",{audit_id:S.data.audit_id,name,revision:S.data.revision});S.published=m.name;accept(await api("activate",{audit_id:S.data.audit_id}));draw();$("#recheck-heading").focus({preventScroll:true});$("#post-checks").scrollIntoView({block:"start",behavior:"instant"});notice(`Candidate saved; ${m.remaining} failed check(s) remain.`)});if($("#edition-select"))$("#edition-select").onchange=e=>{S.published=e.target.value;draw()};hook("download-zip",()=>download("zip"));hook("download-report",()=>download("report"));hook("recover",async()=>{const x=await api("recover",{});notice(`${x.removed} abandoned transaction(s) removed.`)})}
function draw(){const mark=focusMark(),d=S.data;if(!d)return;for(const a of $$("nav a"))a.removeAttribute("aria-current");$("#tab-"+S.tab).setAttribute("aria-current","page");let root=$("#desk");if(!d.initialized||S.open){root.innerHTML=intake();wireIntake();restoreFocus(mark);return}root.innerHTML=S.tab==="release"?release():proof();if(S.tab==="release")wireRelease();else wireProof();restoreFocus(mark);hook("new-audit",()=>{S.open=true;draw();$("#zip-old").focus()});$("#audit-select").onchange=e=>op(async()=>{accept(await api("activate",{audit_id:e.target.value}));draw()})}
for(const e of $$("#home,nav a"))e.onclick=evt=>{evt.preventDefault();op(async()=>{await load();go(e.hash.slice(1))})};
(async()=>{try{await load();go(location.hash==="#release"?"release":"proof")}catch(e){$("#desk").innerHTML=`<section class="box"><h1>Audit unavailable</h1><p class="error">${E(e.message)}</p><p>Restore trusted archive snapshots before reusing a saved plan.</p></section>`}})()
