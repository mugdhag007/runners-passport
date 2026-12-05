"""Turn the Claude-artifact passport (src.html) into the web version (public/index.html).

The design, page turns and stamps stay identical. What changes:
  * saving: Claude's built-in storage  ->  /api/passport (Supabase), no login,
    a private edit token kept in the browser
  * certificate reading: Claude in-page  ->  /api/scan (Claude API on the server)
  * new: Share button + share card, /p/<id> view-only mode, /e/<id>#token edit link
Run:  python3 tools/make_web.py src.html public/index.html
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding='utf-8').read()


def rep(a, b, count=1):
    global s
    n = s.count(a)
    assert n == count, f'expected {count} match(es), found {n}: {a[:70]!r}'
    s = s.replace(a, b)


# ---------- head: link-preview tags (api/share.js swaps these per passport) ----------
rep('<title>Runner&#39;s Passport</title>', '''<title>Runner&#39;s Passport</title>
<!--OG--><meta property="og:title" content="Runner's Passport">
<meta property="og:description" content="Upload your race certificate, get it stamped, keep every race in one little book.">
<meta property="og:image" content="/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="description" content="Upload your race certificate, get it stamped, keep every race in one little book."><!--/OG-->
<link rel="icon" href="/favicon.svg" type="image/svg+xml">''')

# ---------- CSS ----------
rep('@media (prefers-reduced-motion:reduce){.slam', r'''[hidden]{display:none!important}
.cbtn.dark{background:#0f0f10;border-color:#0f0f10;color:#fff}
.cbtn.dark:hover{color:#fff;border-color:#0f0f10;box-shadow:0 8px 18px -10px rgba(0,0,0,.45)}
.share .lnk{display:flex;gap:6px;margin:6px 0 4px}
.share .lnk input{flex:1;height:34px;border:1px solid #ddd3c5;border-radius:9px;background:#fff;padding:0 10px;font:12px 'Space Mono',monospace;color:#3a3630;outline:0}
.share .lnk input:focus{border-color:#f2661d}
.share .row2{display:flex;gap:6px;margin-top:8px}
.share .sbtn{height:34px;padding:0 12px;border-radius:9px;border:1px solid #0f0f10;background:#0f0f10;color:#fff;font:700 10px 'Space Mono',monospace;letter-spacing:1px;text-transform:uppercase;cursor:pointer;white-space:nowrap}
.share .sbtn.ghost{background:#fff;color:#3a3630;border-color:#ddd3c5}
.share .sbtn:active{transform:scale(.96)}
.share hr{border:0;border-top:1px dashed #d6ccbe;margin:14px 0 12px}
.share small{display:block;font-size:11px;line-height:1.5;color:#7a7368}
.share .warn2{color:#b4233c}
.view .slot[data-slot=new]{visibility:hidden}
.view .rm,.view #toNext{display:none!important}
.view .photo{cursor:default}.view .photo input{display:none}.view .phl{visibility:hidden}
.view .bloodf{visibility:hidden}
.view input,.view textarea{cursor:default;caret-color:transparent}
.viewtag{position:fixed;top:max(16px,env(safe-area-inset-top));left:18px;z-index:40;height:34px;display:inline-flex;align-items:center;gap:8px;padding:0 12px;border-radius:99px;background:#f4f0e8;color:#6f685f;font:700 10px 'Space Mono',monospace;letter-spacing:1.2px;text-transform:uppercase}
.viewtag i{width:6px;height:6px;border-radius:50%;background:#f2661d;display:block}
.toast{position:fixed;left:50%;bottom:calc(max(18px,env(safe-area-inset-bottom)) + 34px);transform:translate(-50%,10px);background:#0f0f10;color:#fff;font:700 11px 'Space Mono',monospace;letter-spacing:1px;padding:10px 14px;border-radius:99px;opacity:0;pointer-events:none;transition:opacity .25s,transform .3s cubic-bezier(.3,1.4,.5,1);z-index:70}
.toast.on{opacity:1;transform:translate(-50%,0)}
a.cbtn{text-decoration:none}
@media (max-width:719px){.viewtag{display:none!important}}
@media (prefers-reduced-motion:reduce){.slam''')

# ---------- markup: Share button, view-mode button, share card, toast ----------
rep(''' <button class="cbtn" id="abt" aria-expanded="false" aria-controls="about">About</button>
</div>''', ''' <button class="cbtn" id="abt" aria-expanded="false" aria-controls="about">About</button>
 <button class="cbtn dark" id="shr" aria-expanded="false" aria-controls="share"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V3M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>Share</button>
 <a class="cbtn dark" id="mine" href="/" hidden>Make your own →</a>
</div>
<div class="viewtag" id="viewtag" hidden><i></i><span id="viewname">Viewing a passport</span></div>
<div class="about share" id="share" role="dialog" aria-label="Share your passport">
 <h2>Share your passport</h2>
 <small>Anyone with this link can flip through your passport. They can't change anything, and your blood group stays hidden.</small>
 <div class="lnk"><input id="shareurl" readonly value="Creating your link…" aria-label="Share link"></div>
 <div class="row2"><button class="sbtn" id="sharego">Share</button><button class="sbtn ghost" id="sharecopy">Copy link</button></div>
 <hr>
 <h2 style="color:#3a3630">Your private edit link</h2>
 <small>Open your passport on another phone or laptop with this. <b class="warn2">Keep it to yourself</b>: anyone with it can edit your passport.</small>
 <div class="row2"><button class="sbtn ghost" id="editcopy">Copy edit link</button></div>
</div>
<div class="toast" id="toast" role="status" aria-live="polite"></div>''')

# ---------- JS: storage adapter + mode ----------
rep('let store=null,uid=null;', r'''/* ---------------- web storage: no login ----------------
   A passport is created on the server the first time you save anything.
   The browser keeps { id, token }; the token is the private edit key.
   /p/<id>        view-only (anyone)          /e/<id>#<token>   adopt this passport on this device */
const CRED_KEY='rp_creds_v1',LS_KEY='rp_cache_v1';
const API={
 creds(){try{const c=JSON.parse(localStorage.getItem(CRED_KEY)||'null');return c&&c.id&&c.token?c:null}catch(e){return null}},
 setCreds(c){try{localStorage.setItem(CRED_KEY,JSON.stringify(c))}catch(e){}},
 async req(method,url,body){const c=API.creds();const r=await fetch(url,{method,headers:{'content-type':'application/json',...(c&&!VIEW?{'x-edit-token':c.token}:{})},body:body===undefined?undefined:JSON.stringify(body)});const d=await r.json().catch(()=>null);if(!r.ok){const e=new Error((d&&d.error)||'http');e.status=r.status;throw e}return d},
 _mk:null,
 async ensure(){const c=API.creds();if(c)return c;if(!API._mk)API._mk=API.req('POST','/api/passport').then(d=>{API.setCreds(d);return d}).finally(()=>{API._mk=null});return API._mk},
 url(c,extra){return '/api/passport?id='+encodeURIComponent(c.id)+(extra||'')}
};
let VIEW=null;
{const pe=location.pathname.match(/^\/e\/([a-z0-9]{6,16})\/?$/);
 if(pe&&location.hash.length>2){const old=API.creds();if(!old||old.id!==pe[1]){try{localStorage.removeItem(LS_KEY)}catch(e){}}API.setCreds({id:pe[1],token:decodeURIComponent(location.hash.slice(1))});history.replaceState(null,'','/')}
 const pv=location.pathname.match(/^\/p\/([a-z0-9]{6,16})\/?$/);if(pv)VIEW=pv[1]}
const saveQ={};
function queued(key,fn){const q=(saveQ[key]||Promise.resolve()).then(fn).catch(e=>{if(e&&e.status===403||e&&e.status===404)toast('Couldn’t save. Open your edit link again.');else toast('Couldn’t save right now. Will retry when you edit again.')});saveQ[key]=q;return q}''')

rep("function lsGet(){try{const j=JSON.parse(localStorage.getItem('runpassport4')||'null');",
    "function lsGet(){if(VIEW)return;try{const j=JSON.parse(localStorage.getItem(LS_KEY)||'null');")
rep("function lsSet(){try{localStorage.setItem('runpassport4',JSON.stringify({profile,races}))}catch(e){}}",
    "function lsSet(){if(VIEW)return;try{localStorage.setItem(LS_KEY,JSON.stringify({profile,races:races.map(r=>{const {proof,...x}=r;return x})}))}catch(e){}}")

rep("async function saveRace(r){lsSet();if(store){try{await store.collection('data/users/'+uid).doc('r_'+sid(r.id)).set(r)}catch(e){}}}",
    "async function saveRace(r,withProof){if(VIEW)return;lsSet();const {proof,...data}=r;const body={race:data};if(withProof&&proof)body.proof=proof;return queued('r'+sid(r.id),async()=>{const c=await API.ensure();await API.req('PUT',API.url(c,'&race='+sid(r.id)),body)})}")
rep("async function saveProfile(){lsSet();if(store){try{await store.doc('data/users/'+uid+'/profile').set(profile)}catch(e){}}}",
    "async function saveProfile(){if(VIEW)return;lsSet();return queued('p',async()=>{const c=await API.ensure();await API.req('PATCH',API.url(c),{profile})})}")

# delete stamp
rep("races=races.filter(x=>sid(x.id)!==id);lsSet();build();if(store)store.collection('data/users/'+uid).doc('r_'+id).delete().catch(()=>{})",
    "races=races.filter(x=>sid(x.id)!==id);lsSet();build();const c=API.creds();if(c)queued('r'+id,()=>API.req('DELETE',API.url(c,'&race='+id)))")

# view-mode guards
rep("book.addEventListener('change',async e=>{const el=e.target;if(!el.dataset.photo||!el.files[0])return;",
    "book.addEventListener('change',async e=>{const el=e.target;if(VIEW||!el.dataset.photo||!el.files[0])return;")
rep(" if(e.target.closest('[data-slot=\"new\"]'))openPicker();", " if(!VIEW&&e.target.closest('[data-slot=\"new\"]'))openPicker();")
rep(" races.forEach((r,i)=>{if(r.style==null){r.style=i%3;saveRace(r)}});", " races.forEach((r,i)=>{if(r.style==null){r.style=i%3;if(!VIEW)saveRace(r)}});")
rep(" apply();\n}\nconst N=()=>leaves.length;",
    " if(VIEW)book.querySelectorAll('input,textarea').forEach(i=>{i.readOnly=true;i.tabIndex=-1;if(!i.value&&i.dataset.k&&i.dataset.k.startsWith('p:sign'))i.placeholder=''});\n apply();\n}\nconst N=()=>leaves.length;")
rep('<span style="font-size:10px;letter-spacing:1.5px;color:#9a8b7e;line-height:1.6">ADD YOUR<br>FINISH-LINE<br>PHOTO</span>',
    '<span class="phl" style="font-size:10px;letter-spacing:1.5px;color:#9a8b7e;line-height:1.6">ADD YOUR<br>FINISH-LINE<br>PHOTO</span>')
rep("${ed('city','HOME CITY',20)}${ed('blood','BLOOD GROUP',6)}", "${ed('city','HOME CITY',20)}<div class=\"bloodf\">${ed('blood','BLOOD GROUP',6)}</div>")

# ---------- certificate reading via /api/scan ----------
rep(''' const sample=await (window.claude&&claude.use?claude.use('sample'):null);
 const lim=sample?await sample.limits().catch(()=>null):null;
 if(!sample||!lim||!lim.images){status('Can’t read certificates here','Open the passport in Claude to stamp a race.');return}
 readCtl=new AbortController();''', ''' readCtl=new AbortController();''')
s_start = s.index(" const prompt=`The image should be a running race certificate")
s_end = s.index(" readCtl=null;\n if(!out||typeof out!=='object'")
s = s[:s_start] + ''' let out;
 try{const c=API.creds();const r=await fetch('/api/scan',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({image:img,id:c?c.id:''}),signal:readCtl.signal});
  out=await r.json().catch(()=>null);
  if(r.status===429){readCtl=null;status('That’s enough scanning for today','You can stamp more races tomorrow.');return}
  if(r.status===413){readCtl=null;status('That file is too big','Try a photo of the certificate instead.');return}
  if(!r.ok){readCtl=null;status("Couldn't read it this time",'Something went wrong. Try again, or use a clearer photo.');return}}
 catch(e){readCtl=null;if(e&&e.name==='AbortError')return;status("Couldn't read it this time",'Check your internet and try again.');return}
''' + s[s_end:]

# ---------- free certificate reading (no API): PDF text + in-browser OCR ----------
rep("async function pdfToJpeg(file){const lib=await loadPdf();", "async function pdfToJpeg(file,max){const lib=await loadPdf();")
rep("const sc=Math.min(2.5,1600/Math.max(v0.width,v0.height));", "const sc=Math.min(3,(max||1600)/Math.max(v0.width,v0.height));")
rep("function matchPreset(race,cat,dist){", r"""/* Scanning mode: 'local' = free (PDF text + Tesseract OCR in the browser).
   'claude' = /api/scan with the Claude API (needs ANTHROPIC_API_KEY with credit). */
const SCAN_MODE='local';
let tessLib=null;
function loadTess(){if(tessLib)return tessLib;tessLib=new Promise((res,rej)=>{const s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js';s.onload=()=>res(window.Tesseract);s.onerror=rej;document.head.appendChild(s)});return tessLib}
async function pdfText(file){const lib=await loadPdf();const doc=await lib.getDocument({data:await file.arrayBuffer()}).promise;const page=await doc.getPage(1);const tc=await page.getTextContent();
 const items=tc.items.filter(i=>i.str&&i.str.trim()).map(i=>({s:i.str,x:i.transform[4],y:Math.round(i.transform[5])})).sort((a,b)=>b.y-a.y||a.x-b.x);
 const rows=[];for(const it of items){const r=rows[rows.length-1];if(r&&Math.abs(r.y-it.y)<=3)r.s+=' '+it.s;else rows.push({y:it.y,s:it.s})}return rows.map(r=>r.s.replace(/\s+/g,' ').trim()).join('\n')}
async function ocrText(img){const T=await loadTess();const r=await T.recognize(img,'eng');return (r&&r.data&&r.data.text)||''}
const KNOWN_RACES=[[t=>/vedan|delhi\s*half|legacy\s*moves\s*forward/i.test(t)||(/running\s*number/i.test(t)&&/half\s*\(?\s*marathon/i.test(t)&&/\b(oct|nov)[a-z]*\b/i.test(t)),'Vedanta Delhi Half Marathon'],[t=>/world\s*10\s*k|tcs\s*world|consultancy/i.test(t)||(/bengaluru|bangalore/i.test(t)&&/open\s*10\s*k|majja/i.test(t)&&/running\s*number/i.test(t)),'TCS World 10K Bengaluru'],[t=>/tata\s*mumbai|mumbai\s*marathon/i.test(t)||(/running\s*number/i.test(t)&&/marathon/i.test(t)&&/\bjan[a-z]*\b/i.test(t)),'Tata Mumbai Marathon'],[t=>/tata\s*steel|world\s*25\s*k/i.test(t)||(/kolkata/i.test(t)&&/25\s*k/i.test(t)),'Tata Steel World 25K Kolkata'],[t=>/wipro|bengaluru\s*marathon|bangalore\s*marathon/i.test(t),'Wipro Bengaluru Marathon'],[t=>/hyderabad\s*marathon/i.test(t),'Hyderabad Marathon'],[t=>/chennai\s*marathon/i.test(t),'Chennai Marathon'],[t=>/pune\s*(international\s*)?marathon/i.test(t),'Pune International Marathon'],[t=>/new\s*delhi\s*marathon/i.test(t),'New Delhi Marathon'],[t=>/ladakh\s*marathon/i.test(t),'Ladakh Marathon'],[t=>/kaveri\s*trail/i.test(t),'Kaveri Trail Marathon'],[t=>/satara/i.test(t),'Satara Hill Half Marathon'],[t=>/vasai|virar/i.test(t),'Vasai-Virar Marathon']];
const MONTHS='jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec';
function parseCert(all,exact,holder){
 const T=String(all||'').replace(/[‘’]/g,"'"),E=String(exact||'');
 const pick=(re)=>re.exec(E)||re.exec(T);
 const linesOf=t=>t.split('\n').map(l=>l.replace(/\s+/g,' ').trim()).filter(Boolean);
 const L=linesOf(E||T),LA=linesOf(T);
 let race='';for(const [ok,n] of KNOWN_RACES)if(ok(T)){race=n;break}
 if(!race){const l=LA.find(l=>/(marathon|\b\d+\s?k\b|half|run\b|race|trail|ultra)/i.test(l)&&!/certif|rank|time|number|distance|name|categor|open|bib|congrat|sponsor|promoter/i.test(l)&&l.length>=8&&l.length<=48&&/^[A-Za-z0-9 '&.\-]+$/.test(l));
  if(l)race=l.replace(/\b20\d\d\b/g,'').trim().toLowerCase().replace(/\b\w/g,c=>c.toUpperCase())}
 const time=((pick(/(?:net|chip)\s*(?:finish\s*)?time\s*[:\-]?\s*(\d{1,2}:\d{2}:\d{2})/i)||pick(/timing\s*[:\-]?\s*(\d{1,2}:\d{2}:\d{2})/i)||pick(/\b(\d{1,2}:\d{2}:\d{2})\b/))||[])[1]||'';
 const bib=(pick(/(?:bib(?:\s*(?:number|no\.?))?|running\s*number)\s*[:\-#]?\s*([A-Z]?\d{2,6})/i)||[])[1]||'';
 let dist=(pick(/distance\s*[:\-(]*\s*:?\s*([\d.]+)\s*k/i)||[])[1]||'';
 let cat='';const cl=L.find(l=>/(full|half)\s*marathon|open\s*10\s*k|\b\d+(\.\d+)?\s?k\b|majja|fun\s*run/i.test(l)&&l.length<34&&!/distance|world|rank|bengaluru|mumbai|delhi|kolkata/i.test(l));
 if(cl)cat=cl.replace(/[()]/g,'').trim();
 if(!dist&&cat){if(/full/i.test(cat))dist='42.195';else if(/half/i.test(cat))dist='21.097';else{const k=/(\d+(\.\d+)?)\s?k/i.exec(cat);if(k)dist=k[1]}}
 if(!cat&&dist){const d=parseFloat(dist);cat=d>40?'Full Marathon':d>20?'Half Marathon':Math.round(d)+'K'}
 const dm=pick(new RegExp('\\b\\d{1,2}(?:st|nd|rd|th)?\\s+(?:'+MONTHS+')[a-z]*,?\\s+(20[2-3]\\d)\\b','i'))||pick(new RegExp('(?:'+MONTHS+')[a-z]*\\s+\\d{1,2},?\\s+(20[2-3]\\d)\\b','i'));
 const year=(dm&&dm[1])||((pick(/\b(20[2-3]\d)\b/)||[])[1])||String(new Date().getFullYear());
 let name='';
 const toks=new Set(normName(T));
 if(holder&&normName(holder).every(t=>toks.has(t)))name=holder;
 if(!name){const nm=pick(/\bname\s*[:\-]\s*([A-Za-z][A-Za-z .]{2,40})/i);if(nm)name=nm[1].trim()}
 if(!name){const i=L.findIndex(l=>/running\s*number|bib/i.test(l));if(i>0&&/^[A-Za-z .]{3,40}$/.test(L[i-1])&&L[i-1].split(' ').length<=4)name=L[i-1]}
 name=name.replace(/\s+/g,' ').trim();if(name===name.toUpperCase())name=name.toLowerCase().replace(/\b\w/g,c=>c.toUpperCase());
 const isCert=/certif|finish|marathon|\b\d+\s?k\b|running\s*number|bib|timing/i.test(T);
 return {is_certificate:isCert,race,category:cat,distance_km:dist||null,name,bib,time,year,problem:E.trim()?'':'Read from a photo, so double-check the details.'};
}
function matchPreset(race,cat,dist){""")
# readCert: local mode
rep(""" let img;
 try{img=/pdf/i.test(file.type)||/\\.pdf$/i.test(file.name)?await pdfToJpeg(file):await shrink(file,1600)}catch(e){status("Couldn't open that file",'Try a clear photo or the original PDF.');return}
 readCtl=new AbortController();
 let out;""", """ let img,exact='';const isPdf=/pdf/i.test(file.type)||/\\.pdf$/i.test(file.name);
 try{if(isPdf){exact=await pdfText(file).catch(()=>'');img=await pdfToJpeg(file,SCAN_MODE==='local'?2800:1600)}else img=await shrink(file,SCAN_MODE==='local'?2800:1600)}catch(e){status("Couldn't open that file",'Try a clear photo or the original PDF.');return}
 readCtl=new AbortController();
 let out;
 if(SCAN_MODE==='local'){const ctl=readCtl;
  let text=exact;
  if(!KNOWN_RACES.some(([ok])=>ok(exact))||!/\\d{1,2}:\\d{2}/.test(exact)){
   status('Reading your certificate…','The first one takes a little longer while the reader loads.',true);
   try{text=exact+'\\n'+await ocrText(img)}catch(e){if(!exact){readCtl=null;status("Couldn't read it this time",'Check your internet and try again.');return}}}
  if(ctl.signal.aborted)return;
  out=parseCert(text,exact,profile.name)}
 else""")
rep(" if(!String(out.race||'').trim()){status('Couldn’t find the race name','Try a clearer photo or the original PDF of the certificate.');return}\n", "")
# confirm card: race locked when read, otherwise pick or type (self-reported)
rep("""<label class="f"><span>Race · from your certificate</span><input value="${esc(draft.race)}" readonly tabindex="-1" class="locked"></label>""",
    """${read.race?`<label class="f"><span>Race · from your certificate</span><input value="${esc(draft.race)}" readonly tabindex="-1" class="locked"></label>`:`<label class="f"><span>Race · we couldn’t read it, pick or type it</span><input data-d="race" list="racelist" maxlength="40" placeholder="e.g. Vedanta Delhi Half Marathon"><datalist id="racelist">${KNOWN_RACES.map(r=>`<option value="${esc(r[1])}">`).join('')}</datalist></label>`}""")

# first save of a new stamp carries the certificate copy; then drop it locally
rep(" if(store){try{await store.collection('data/users/'+uid).doc('r_'+sid(r.id)).set(r)}catch(e){}}\n if(pendingBuild)",
    " try{await saveRace(r,true);delete r.proof;lsSet()}catch(e){}\n if(pendingBuild)")

# ---------- boot ----------
b0 = s.index('/* ---------------- boot ---------------- */')
b1 = s.index('/* ---------------- corner: sound + about ---------------- */')
s = s[:b0] + r'''/* ---------------- boot ---------------- */
let toastT=null;
function toast(msg){const t=$('#toast');t.textContent=msg;t.classList.add('on');clearTimeout(toastT);toastT=setTimeout(()=>t.classList.remove('on'),2200)}
function applyRemote(d){profile={...profile,...(d.profile||{})};races=Array.isArray(d.races)?d.races:[];lsSet();if(stamping){pendingBuild=true;return}if(!$('#veil').classList.contains('on'))build()}
if(VIEW){
 document.body.classList.add('view');
 $('#shr').hidden=true;$('#mine').hidden=false;$('#viewtag').hidden=false;
 const mine=API.creds();if(mine&&mine.id===VIEW){$('#mine').textContent='Edit my passport';$('#viewname').textContent='This is what others see'}
 $('#hint').textContent='drag a page to turn it · view only';
}
lsGet();build();size();
addEventListener('resize',()=>{clearTimeout(window._r);window._r=setTimeout(size,100)});
(async()=>{
 if(VIEW){
  try{const d=await API.req('GET','/api/passport?id='+VIEW);applyRemote(d);
   const nm=String(d.profile&&(d.profile.given||d.profile.name)||'').trim().split(/\s+/)[0];
   const own=API.creds();if(!(own&&own.id===VIEW))$('#viewname').textContent=nm?`Viewing ${nm}'s passport`:'Viewing a passport';
   if(nm)document.title=nm+"'s Runner's Passport"}
  catch(e){$('#viewname').textContent=e.status===404?'This passport doesn’t exist':'Couldn’t load this passport'}
  return}
 const c=API.creds();if(!c)return;
 try{const d=await API.req('GET',API.url(c));
  // keep anything typed in the second before this arrived
  const typing=document.activeElement&&document.activeElement.closest&&document.activeElement.closest('.book');
  if(!typing)applyRemote(d)}
 catch(e){if(e.status===404){try{localStorage.removeItem(CRED_KEY);localStorage.removeItem(LS_KEY)}catch(x){}profile={name:'',city:'',blood:'',emergency:'',why:'',given:'',surname:'',photo:'',sign:''};races=[];build()}}
})();

/* ---------------- share card ---------------- */
{const btn=$('#shr'),card=$('#share'),inp=$('#shareurl');
 const link=c=>location.origin+'/p/'+c.id,edit=c=>location.origin+'/e/'+c.id+'#'+encodeURIComponent(c.token);
 const copy=async t=>{try{await navigator.clipboard.writeText(t);return true}catch(e){inp.value=t;inp.select();try{return document.execCommand('copy')}catch(x){return false}}};
 const show=async on=>{card.classList.toggle('on',on);btn.setAttribute('aria-expanded',String(on));if(on){$('#about').classList.remove('on');
  try{const c=await API.ensure();inp.value=link(c)}catch(e){inp.value='Couldn’t create a link. Try again.'}}};
 btn.addEventListener('click',e=>{e.stopPropagation();show(!card.classList.contains('on'))});
 addEventListener('pointerdown',e=>{if(card.classList.contains('on')&&!e.target.closest('#share,#shr'))show(false)},true);
 addEventListener('keydown',e=>{if(e.key==='Escape')show(false)});
 $('#sharecopy').onclick=async()=>{const c=await API.ensure().catch(()=>null);if(c&&await copy(link(c)))toast('Link copied')};
 $('#editcopy').onclick=async()=>{const c=await API.ensure().catch(()=>null);if(c&&await copy(edit(c)))toast('Edit link copied. Keep it safe.')};
 const go=$('#sharego');
 if(!navigator.share)go.hidden=true;
 go.onclick=async()=>{const c=await API.ensure().catch(()=>null);if(!c)return;const nm=String(profile.given||profile.name||'').trim().split(/\s+/)[0];
  try{await navigator.share({title:(nm?nm+"'s":'My')+" Runner's Passport",text:'My race stamps, all in one little book 🏃',url:link(c)})}catch(e){}};
}

''' + s[b1:]

# About card should close the share card when it opens
rep(" const show=on=>{card.classList.toggle('on',on);ab.setAttribute('aria-expanded',String(on))};",
    " const show=on=>{card.classList.toggle('on',on);ab.setAttribute('aria-expanded',String(on));if(on){const sh=$('#share');sh&&sh.classList.remove('on')}};")

open(dst, 'w', encoding='utf-8').write(s)
print('wrote', dst, len(s), 'bytes')
