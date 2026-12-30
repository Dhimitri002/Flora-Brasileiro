/* Flora UI - núcleo: API, ícones, roteador, WebSocket, toasts, modal */
"use strict";
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));

/* ---------------- token (celular) ---------------- */
let TOKEN=new URLSearchParams(location.search).get("token")||"";
try{ if(TOKEN){localStorage.setItem("ftoken",TOKEN);history.replaceState({},"",location.pathname+location.hash)} else TOKEN=localStorage.getItem("ftoken")||"" }catch(e){}
const IS_LOCAL=["127.0.0.1","localhost","::1","[::1]"].includes(location.hostname);
const H=()=>TOKEN?{Authorization:"Bearer "+TOKEN}:{};
const withTok=u=>u+(TOKEN&&!IS_LOCAL?(u.includes("?")?"&":"?")+"token="+encodeURIComponent(TOKEN):"");

async function api(path,method="GET",body,raw){
  const o={method,headers:{...H()}};
  if(raw){o.body=body}else if(body!==undefined){o.headers["Content-Type"]="application/json";o.body=JSON.stringify(body)}
  let r; try{ r=await fetch(path,o) }catch(e){ throw new Error("Sem conexão com a Flora. Ela está aberta no PC?") }
  const txt=await r.text(); let j; try{j=JSON.parse(txt)}catch(e){j=txt}
  if(!r.ok){ const m=(j&&j.detail)||(typeof j==="string"?j:"erro "+r.status); throw new Error(typeof m==="string"?m:JSON.stringify(m)) }
  return j;
}
/* executa uma ação com feedback: desabilita o botão, mostra toast de erro/sucesso */
async function act(btn,fn,okMsg){
  if(btn)btn.disabled=true; try{ const r=await fn(); if(okMsg)toast(okMsg,"ok"); return r }catch(e){ toast(e.message,"error") } finally{ if(btn)btn.disabled=false }
}

/* ---------------- ícones ---------------- */
const IC={
 home:'<path d="M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
 chat:'<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
 image:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="1.6"/><path d="M21 16l-5-5-9 9"/>',
 tools:'<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3 17.8V21h3.2l6.3-6.3a4 4 0 0 0 5.2-5.4l-2.6 2.6-2.4-.6-.6-2.4z"/>',
 discord:'<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-7l-5 3v-3H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/><circle cx="9" cy="11" r="1"/><circle cx="15" cy="11" r="1"/>',
 mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
 plug:'<path d="M9 2v6M15 2v6M7 8h10v4a5 5 0 0 1-10 0zM12 17v5"/>',
 spark:'<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
 mic:'<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
 user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
 heart:'<path d="M12 21s-8-5.2-8-11a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 5.8-8 11-8 11z"/>',
 phone:'<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
 down:'<path d="M12 3v12m0 0l-4-4m4 4l4-4M4 21h16"/>',
 cog:'<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
 send:'<path d="M22 2L11 13M22 2l-7 20-4-9-9-4z"/>',
 play:'<path d="M7 4l13 8-13 8z"/>',stop:'<rect x="6" y="6" width="12" height="12" rx="2"/>',
 refresh:'<path d="M20 11a8 8 0 0 0-14.5-4M4 4v4h4M4 13a8 8 0 0 0 14.5 4M20 20v-4h-4"/>',
 trash:'<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',check:'<path d="M5 12l5 5 9-10"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
 up:'<path d="M12 19V5m0 0l-6 6m6-6l6 6"/>',dn:'<path d="M12 5v14m0 0l6-6m-6 6l-6-6"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',bolt:'<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
 camera:'<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',monitor:'<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
 game:'<rect x="2" y="7" width="20" height="11" rx="5"/><path d="M7 10v5M4.5 12.5h5M16 11h.01M18.5 14h.01"/>',
 eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
 link:'<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1-1"/>',
 shield:'<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',vol:'<path d="M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6"/>',
 edit:'<path d="M4 20h4L19 9l-4-4L4 16zM14 6l4 4"/>',more:'<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',
 code:'<path d="M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>',terminal:'<path d="M4 17l6-6-6-6M12 19h8"/>',palette:'<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="7.5" r="1"/><circle cx="16" cy="10" r="1"/><path d="M12 21c-2 0-2-2 0-3 2-1 1-3 3-3h3"/>',flower:'<circle cx="12" cy="12" r="2.5"/><path d="M12 9.5C12 6 12 3 12 3s0 3 0 6.5M14.5 12C18 12 21 12 21 12s-3 0-6.5 0M12 14.5C12 18 12 21 12 21s0-3 0-6.5M9.5 12C6 12 3 12 3 12s3 0 6.5 0"/>'
};
const ico=(n,cls="")=>`<svg class="i ${cls}" viewBox="0 0 24 24">${IC[n]||""}</svg>`;

/* ---------------- toasts e modal ---------------- */
function toast(msg,level="info",ms){
  const t=document.createElement("div"); t.className="toast "+level; t.textContent=msg; $("#toasts").append(t);
  setTimeout(()=>{t.style.opacity=0;t.style.transition=".3s";setTimeout(()=>t.remove(),300)},ms||(level==="error"?7000:3200));
}
function modal(html,onMount){ const m=$("#modal"); $("#modalbox").innerHTML=html; m.classList.add("on"); if(onMount)onMount($("#modalbox")); }
function closeModal(){ $("#modal").classList.remove("on") }
document.addEventListener("click",e=>{ if(e.target.id==="modal")closeModal() });
document.addEventListener("keydown",e=>{ if(e.key==="Escape")closeModal() });
function confirmBox(msg,yes="Confirmar"){ return new Promise(res=>{ modal(`<p style="margin:0 0 16px">${msg}</p><div class="row" style="justify-content:flex-end"><button class="btn" id="cn">Cancelar</button><button class="btn pri" id="cy">${yes}</button></div>`,
  b=>{$("#cn",b).onclick=()=>{closeModal();res(false)};$("#cy",b).onclick=()=>{closeModal();res(true)}}) }) }

/* ---------------- helpers de formulário ---------------- */
const sw=(id,on)=>`<label class="sw"><input type="checkbox" id="${id}" ${on?"checked":""}><span></span></label>`;
const getp=(o,p)=>p.split(".").reduce((a,k)=>a&&a[k],o);
function patchOf(path,val){ const o={}; let c=o; const ps=path.split("."); ps.slice(0,-1).forEach(k=>c=c[k]={}); c[ps.at(-1)]=val; return o }
async function saveCfg(path,val,msg="Salvo"){ try{ await api("/api/config","PUT",patchOf(path,val)); if(msg)toast(msg,"ok"); CFG=await api("/api/config") }catch(e){toast(e.message,"error")} }
/* opção de configuração: tipo switch/select/number/text ligada a um caminho do config */
function optRow(label,help,path,type,extra){
  const v=getp(CFG,path); const id="o_"+path.replace(/\./g,"_");
  let ctl="";
  if(type==="bool")ctl=sw(id,v);
  else if(type==="select")ctl=`<select id="${id}" style="width:200px">${extra.map(o=>`<option value="${esc(o[0])}" ${String(v)===String(o[0])?"selected":""}>${esc(o[1])}</option>`).join("")}</select>`;
  else if(type==="num")ctl=`<input id="${id}" type="number" step="${extra?.step||1}" min="${extra?.min??""}" max="${extra?.max??""}" value="${esc(v)}" style="width:110px">`;
  else ctl=`<input id="${id}" value="${esc(v??"")}" style="width:240px">`;
  return `<div class="opt"><div><b>${label}</b><small>${help||""}</small></div>${ctl}</div>`;
}
function bindOpts(root,list){ list.forEach(([path,type])=>{ const el=$("#o_"+path.replace(/\./g,"_"),root); if(!el)return;
  el.onchange=()=>{ let v=type==="bool"?el.checked:type==="num"?Number(el.value):el.value; saveCfg(path,v) } }) }

/* ---------------- estado global ---------------- */
let CFG={}, STATE={}, WS=null, WSOK=false, PENDING=[], CURRENT="";
const PAGES={}; const ORDER=[];
function page(id,def){ PAGES[id]={id,...def}; ORDER.push(id) }
const LISTENERS=new Set();
function onEvent(fn){ LISTENERS.add(fn); return ()=>LISTENERS.delete(fn) }

function connectWS(){
  const proto=location.protocol==="https:"?"wss":"ws";
  WS=new WebSocket(`${proto}://${location.host}/ws${TOKEN&&!IS_LOCAL?"?token="+encodeURIComponent(TOKEN):""}`);
  WS.onopen=()=>{WSOK=true;renderTop()};
  WS.onclose=()=>{WSOK=false;renderTop();setTimeout(connectWS,GATE_ON?6000:2500)};
  WS.onmessage=e=>{ let ev; try{ev=JSON.parse(e.data)}catch(x){return}
    if(ev.type==="hello"){STATE=ev.state;renderTop();return}
    handleCore(ev); LISTENERS.forEach(f=>{try{f(ev)}catch(x){console.error(x)}}) };
  setInterval(()=>{ if(WS&&WS.readyState===1)WS.send(JSON.stringify({type:"ping"})) },25000);
}
function handleCore(ev){
  if(ev.type==="pending"){PENDING.push(ev.item);renderSide();toast("A Flora pede permissão: "+ev.item.tool,"warn",6000)}
  else if(ev.type==="pending_done"){PENDING=PENDING.filter(p=>p.id!==ev.id);renderSide()}
  else if(ev.type==="toast"){toast(ev.text,ev.level||"info")}
  else if(ev.type==="speech_start"){STATE.talking=true;renderTop()}
  else if(ev.type==="speech_end"){STATE.talking=false;renderTop()}
  else if(ev.type==="emotion"){STATE.emotion=ev.state||ev.snapshot||STATE.emotion; if(ev.expression)STATE.expression=ev.expression; renderTop()}
  else if(ev.type==="voice_state"){STATE.voice={...(STATE.voice||{}),enabled:ev.enabled};renderTop()}
  else if(ev.type==="log"&&ev.level==="error"){toast(ev.text,"error")}
}


/* ---------------- temas e animações ---------------- */
const THEMES=[["violeta","Violeta-rosa","#a78bfa","#f472b6","#0a0a10"],["oceano","Oceano","#38bdf8","#22d3ee","#060d14"],["floresta","Floresta","#34d399","#a3e635","#07100b"],["por-do-sol","Pôr do sol","#fb923c","#f43f5e","#120a0a"],["rosa","Rosa","#f472b6","#fb7185","#140a12"],["meia-noite","Meia-noite","#818cf8","#6366f1","#05050a"],["mono","Mono","#e5e5e5","#8a8a8a","#0b0b0b"],["claro","Claro","#8b6cf6","#ec5aa6","#f5f4fb"]];
function applyTheme(id,save=true){ const h=document.documentElement; if(id==="violeta")delete h.dataset.theme; else h.dataset.theme=id;
  try{ localStorage.setItem("ftheme",id==="violeta"?"":id) }catch(e){}
  if(save)saveCfg("ui.theme",id,null).catch(()=>{}) }
function applyFx(on){ const h=document.documentElement; h.classList.toggle("noanim",!on); h.classList.toggle("fx",on); try{localStorage.setItem("fnoanim",on?"0":"1")}catch(e){} }
document.addEventListener("pointerdown",e=>{ const b=e.target.closest&&e.target.closest(".btn"); if(!b||document.documentElement.classList.contains("noanim"))return;
  const r=b.getBoundingClientRect(),s=document.createElement("span"); s.className="rip"; s.style.left=(e.clientX-r.left)+"px"; s.style.top=(e.clientY-r.top)+"px"; b.append(s); setTimeout(()=>s.remove(),600) });
function stagger(root){ let i=0; $$(".page>.card,.page .grid>.card,.page>.banner,.page>.grid>*",root||document).forEach(el=>el.style.setProperty("--i",Math.min(i++,14))) }
function hideSplash(){ const s=$("#splash"); if(!s)return; setTimeout(()=>{s.classList.add("out");setTimeout(()=>s.remove(),700)},650) }

/* ---------------- layout ---------------- */
const GROUPS=[["Principal",["home","chat","images"]],["Flora",["persona","vtuber","stage","people","mind","skills"]],["Conexões",["discord","google","casa","homekit","mcp"]],["Sistema",["ai","net","console","remote","look","security","updates","settings","legal"]]];
function renderSide(){
  $("#side").innerHTML=`<div class="brand"><div class="logo">${ico("flower")}</div><div><b>${esc(STATE.name||"Flora")}</b><small>v${esc(STATE.version||"")}</small></div></div>`+
    GROUPS.map(([g,ids])=>`<div class="grp">${g}</div>`+ids.map(id=>{const p=PAGES[id];if(!p)return"";
      const extra=id==="chat"&&PENDING.length?`<span class="badge">${PENDING.length}</span>`:"";
      return `<div class="nav ${CURRENT===id?"on":""}" data-p="${id}">${ico(p.icon)}<span>${p.title}</span>${extra}</div>`}).join("")).join("");
  $("#side").insertAdjacentHTML("beforeend",`<a class="nav" href="/ajuda" target="_blank" rel="noopener">${ico("help")||""}<span>Central de ajuda</span></a>`+(window.SESSION&&SESSION.login?`<div class="nav" id="lgout">${ico("lock")}<span>Sair</span></div>`:""));
  const lo=$("#lgout"); if(lo)lo.onclick=async()=>{await api("/api/session/logout","POST");location.reload()};
  $$("#side .nav[data-p]").forEach(n=>n.onclick=()=>go(n.dataset.p));
  const tabs=["home","chat","images","ai","more"];
  $("#tabbar").innerHTML=tabs.map(id=>id==="more"?`<div data-p="more">${ico("more")}<span>Mais</span></div>`:`<div class="${CURRENT===id?"on":""}" data-p="${id}">${ico(PAGES[id].icon)}<span>${PAGES[id].short||PAGES[id].title}</span></div>`).join("");
  $$("#tabbar div").forEach(n=>n.onclick=()=>n.dataset.p==="more"?moreMenu():go(n.dataset.p));
}
function moreMenu(){
  modal(`<h3 style="margin:0 0 12px">Mais</h3><div class="grid g4" style="grid-template-columns:repeat(2,1fr)">${ORDER.filter(i=>!["home","chat","images","ai"].includes(i)).map(i=>`<div class="btn" data-p="${i}" style="flex-direction:column;padding:14px">${ico(PAGES[i].icon)}${PAGES[i].title}</div>`).join("")}</div>`,
    b=>$$("[data-p]",b).forEach(x=>x.onclick=()=>{closeModal();go(x.dataset.p)}));
}
function renderTop(){
  const p=PAGES[CURRENT]||{title:""};
  $("#top").innerHTML=`<div class="face ${STATE.talking?"talk":""}">${faceOf(STATE.expression)}</div><h1>${p.title||""}</h1><div class="sp"></div>
   ${STATE.voice&&STATE.voice.enabled?`<span class="pill" title="Escutando">${ico("mic")} escutando</span>`:""}
   ${STATE.talking?`<button class="btn sm" onclick="api('/api/stop_speaking','POST')">${ico("stop")} calar</button>`:""}
   <span class="pill"><i class="dot ${WSOK?"ok":"err"}"></i>${WSOK?"online":"reconectando…"}</span>`;
}
const FACES={happy:"😊",excited:"🤩",sad:"😢",angry:"😠",sleepy:"😴",shy:"😳",surprised:"😮",neutral:"🙂"};
const faceOf=x=>FACES[x]||"🙂";

function go(id){
  if(!PAGES[id])id="home"; CURRENT=id; location.hash=id;
  if(PAGES._cleanup){PAGES._cleanup();PAGES._cleanup=null}
  const v=$("#view"); window.scrollTo(0,0); v.innerHTML=`<div class="page" id="pg"></div>`;
  renderSide(); renderTop();
  Promise.resolve(PAGES[id].render($("#pg"))).then(()=>stagger($("#pg"))).catch(e=>{ $("#pg").innerHTML=`<div class="banner err">Erro ao abrir esta página: ${esc(e.message)}</div>`; console.error(e) });
}
function refreshPage(){ if(PAGES[CURRENT])Promise.resolve(PAGES[CURRENT].render($("#pg"))) }

async function legalGate(){ try{ const l=await api("/api/legal"); if(l.accepted||!IS_LOCAL)return;
  modal(`<h3 style="margin:0 0 6px">Bem-vindo à Flora</h3><p class="mut sm" style="margin:0 0 10px">Um produto <b>Loborgy Studios</b>. Antes de começar, leia e aceite:</p>
  <div class="row" style="margin-bottom:12px"><button class="btn sm" id="lt">Termos de Uso</button><button class="btn sm" id="lp">Política de Privacidade</button></div>
  <p class="sm mut">Resumo: a Flora roda no seu PC, suas chaves ficam só nele, ações de risco pedem confirmação, e nada é enviado para nós a menos que você ative o diagnóstico remoto.</p>
  <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn pri" id="la">Li e aceito</button></div>`,b=>{
    const show=k=>modal(`<pre class="log" style="max-height:60vh">${esc(l.docs[k])}</pre><div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn" id="lb">Voltar</button></div>`,x=>$("#lb",x).onclick=()=>{closeModal();legalGate()});
    $("#lt",b).onclick=()=>show("termos"); $("#lp",b).onclick=()=>show("privacidade");
    $("#la",b).onclick=async()=>{await api("/api/legal/accept","POST");closeModal();toast("Obrigado! Bom uso 💜","ok")} }) }catch(e){} }
async function boot(){
  if(typeof gate==="function"){ await gate(); try{syncDevNav()}catch(e){} }
  try{ CFG=await api("/api/config"); STATE=await api("/api/state") }catch(e){
    $("#view").innerHTML=`<div class="page"><div class="banner err"><div><b>Não consegui falar com a Flora.</b><br>${esc(e.message)}<br><span class="mut sm">No celular: abra o endereço do QR code (Celular e Rede, no PC). Se acabou de reiniciar, aguarde alguns segundos e atualize.</span></div></div></div>`; setTimeout(boot,4000); return }
  try{ PENDING=await api("/api/pending") }catch(e){}
  connectWS();
  try{ const t=CFG.ui&&CFG.ui.theme; if(t&&t!==(localStorage.getItem('ftheme')||'violeta'))applyTheme(t,false) }catch(e){}
  const first=(location.hash||"").slice(1);
  go(PAGES[first]?first:"home");
  hideSplash(); legalGate();
  window.onhashchange=()=>{const h=location.hash.slice(1); if(PAGES[h]&&h!==CURRENT)go(h)};
}
/* aprovar/negar pedidos pendentes (usado no chat e no início) */
async function resolvePending(id,ok){ try{ await api("/api/pending/"+id,"POST",{approve:ok}); PENDING=PENDING.filter(p=>p.id!==id); renderSide(); if(CURRENT==="chat"||CURRENT==="home")refreshPage() }catch(e){toast(e.message,"error")} }
/* áudio no celular: desbloqueia na 1ª interação para poder tocar respostas */
let _actx=null; document.addEventListener("pointerdown",()=>{ try{ if(!_actx){_actx=new (window.AudioContext||window.webkitAudioContext)()} _actx.resume() }catch(e){} },{once:false});
let _curAudio=null;
function playUrl(u){ try{ if(_curAudio){_curAudio.pause()} _curAudio=new Audio(withTok(u)); _curAudio.play().catch(()=>toast("Toque na tela e peça de novo: o navegador bloqueou o som.","warn")) }catch(e){} }
