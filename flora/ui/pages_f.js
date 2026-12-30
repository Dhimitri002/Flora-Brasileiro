/* Flora UI - login diário, atualização obrigatória, Segurança, Desenvolvedor, canal de atualização */
"use strict";
Object.assign(IC,{
 lock:'<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
 dev:'<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/><path d="M13 4l-2 16"/>',
 help:'<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01"/>'});

/* ---------------- tela de entrada (vidro + montanhas + gato de pontos) ---------------- */
let GATE_ON=false;
function gateCSS(){ if($("#gatecss"))return; const s=document.createElement("style"); s.id="gatecss"; s.textContent=`
#gate{position:fixed;inset:0;z-index:200;display:grid;place-items:center;background:var(--bg);overflow:hidden;animation:gin .5s both}
#gate.out{animation:gout .6s forwards}@keyframes gin{from{opacity:0}}@keyframes gout{to{opacity:0;transform:scale(1.04);filter:blur(8px)}}
#gate canvas.mt{position:absolute;inset:0;width:100%;height:100%}
#gate .gl{position:relative;display:grid;grid-template-columns:1fr 1fr;width:min(880px,94vw);min-height:460px;border-radius:28px;overflow:hidden;
 background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.16);backdrop-filter:blur(26px) saturate(1.3);box-shadow:0 40px 120px rgba(0,0,0,.55),inset 0 1px 0 rgba(255,255,255,.2);animation:gcard .8s cubic-bezier(.2,.9,.3,1.05) both}
@keyframes gcard{from{opacity:0;transform:translateY(34px) scale(.96)}}
#gate .gf{padding:38px 36px;display:flex;flex-direction:column;justify-content:center;gap:12px}
#gate .gf h2{margin:0;font-size:28px;letter-spacing:.3px}#gate .gf p{margin:0 0 6px;color:var(--mut);font-size:14px}
#gate .gf input{width:100%;padding:14px 16px;border-radius:14px;border:1px solid rgba(255,255,255,.18);background:rgba(0,0,0,.28);color:var(--text);font-size:16px;outline:none;transition:.2s}
#gate .gf input:focus{border-color:var(--acc);box-shadow:0 0 0 4px rgba(var(--accrgb),.2)}
#gate .gf .btn.pri{justify-content:center;padding:13px;font-size:15px}
#gate .gerr{color:var(--err);font-size:13px;min-height:18px}#gate .gerr.shake{animation:shk .4s}
@keyframes shk{20%,60%{transform:translateX(-6px)}40%,80%{transform:translateX(6px)}}
#gate .gr{position:relative;background:linear-gradient(160deg,rgba(0,0,0,.25),rgba(var(--accrgb),.08))}
#gate .gr canvas{position:absolute;inset:0;width:100%;height:100%}
#gate .gtag{position:absolute;left:18px;bottom:14px;font-size:11px;color:var(--dim);letter-spacing:1.5px;text-transform:uppercase}
#gate .lk{display:flex;align-items:center;gap:8px;color:var(--mut);font-size:12px;margin-top:4px}
#gate.ok .gl{animation:gok .6s forwards}@keyframes gok{to{transform:scale(1.08);opacity:0}}
@media(max-width:700px){#gate .gl{grid-template-columns:1fr;min-height:0}#gate .gr{display:none}#gate .gf{padding:30px 24px}}`;
 document.head.append(s) }
function accRGB(){ const v=getComputedStyle(document.documentElement).getPropertyValue("--accrgb").trim()||"167,139,250"; return v.split(",").map(n=>+n) }
function mountains(cv){
  const c=cv.getContext("2d"); let w,h,mx=.5,my=.5,t=0,alive=true;
  const rs=()=>{w=cv.width=innerWidth;h=cv.height=innerHeight}; rs(); addEventListener("resize",rs);
  addEventListener("pointermove",e=>{mx=e.clientX/innerWidth;my=e.clientY/innerHeight});
  const layers=[0,1,2,3,4].map(i=>({a:.10+i*.05,y:.46+i*.1,s:.9+i*.5,seed:i*7.3,p:8+i*14}));
  const noise=(x,s)=>Math.sin(x*1.3+s)*.5+Math.sin(x*2.7+s*1.9)*.3+Math.sin(x*5.1+s*.7)*.2;
  (function f(){ if(!alive||!document.body.contains(cv))return; t+=.004; const [r,g,b]=accRGB();
    const gr=c.createLinearGradient(0,0,0,h); gr.addColorStop(0,`rgba(${r},${g},${b},.22)`); gr.addColorStop(1,"rgba(0,0,0,0)"); c.clearRect(0,0,w,h); c.fillStyle=gr; c.fillRect(0,0,w,h);
    layers.forEach((L,i)=>{ const ox=(mx-.5)*L.p*-2, oy=(my-.5)*L.p*-.8; c.beginPath(); c.moveTo(-20,h);
      for(let x=-20;x<=w+20;x+=8){ const y=h*L.y+oy+noise(x/w*3*L.s+t*(.4+i*.1)+ox/w,L.seed)*h*.13*(1-i*.08); c.lineTo(x+ox*.3,y) }
      c.lineTo(w+20,h); c.closePath(); c.fillStyle=`rgba(${r},${g},${b},${L.a})`; c.fill();
      c.strokeStyle=`rgba(255,255,255,${.03+i*.012})`; c.stroke() });
    requestAnimationFrame(f) })();
  return()=>{alive=false}
}
function dotCat(cv){
  const c=cv.getContext("2d"),off=document.createElement("canvas"),o=off.getContext("2d"); let W,H,pts=[],mx=-999,my=-999,t=0;
  const build=()=>{ const r=cv.getBoundingClientRect(); W=cv.width=Math.floor(r.width)||400; H=cv.height=Math.floor(r.height)||460; off.width=W;off.height=H;
    const cx=W/2,cy=H*.54,R=Math.min(W,H)*.27; o.clearRect(0,0,W,H); o.fillStyle="#fff";
    o.beginPath();o.arc(cx,cy,R,0,7);o.fill();
    for(const s of[-1,1]){o.beginPath();o.moveTo(cx+s*R*.95,cy-R*.35);o.lineTo(cx+s*R*.62,cy-R*1.28);o.lineTo(cx+s*R*.18,cy-R*.88);o.closePath();o.fill()}
    o.globalCompositeOperation="destination-out"; for(const s of[-1,1]){o.beginPath();o.ellipse(cx+s*R*.4,cy-R*.1,R*.11,R*.17,0,0,7);o.fill()}
    o.beginPath();o.moveTo(cx,cy+R*.16);o.lineTo(cx-R*.09,cy+R*.06);o.lineTo(cx+R*.09,cy+R*.06);o.fill(); o.globalCompositeOperation="source-over";
    const d=o.getImageData(0,0,W,H).data,g=7; pts=[]; for(let y=0;y<H;y+=g)for(let x=0;x<W;x+=g){ if(d[(y*W+x)*4+3]>128)pts.push({x,y,j:Math.random()*6.28,eye:0}) } };
  build(); addEventListener("resize",build);
  cv.parentElement.addEventListener("pointermove",e=>{const r=cv.getBoundingClientRect();mx=e.clientX-r.left;my=e.clientY-r.top});
  cv.parentElement.addEventListener("pointerleave",()=>{mx=my=-999});
  (function f(){ if(!document.body.contains(cv))return; t+=.03; const [r,g,b]=accRGB(); c.clearRect(0,0,W,H);
    for(const p of pts){ const dx=p.x-mx,dy=p.y-my,d=Math.hypot(dx,dy),push=d<90?(1-d/90)*14:0,a=d<90?.95:.45+Math.sin(t+p.j)*.12,
      x=p.x+(d>0?dx/d*push:0),y=p.y+(d>0?dy/d*push:0)+Math.sin(t*.7+p.j)*.8;
      c.fillStyle=d<90?`rgba(255,255,255,${a})`:`rgba(${r+40>255?255:r+40},${g+40>255?255:g+40},${b+40>255?255:b+40},${a})`; c.beginPath(); c.arc(x,y,d<90?2.6:1.9,0,7); c.fill() }
    requestAnimationFrame(f) })();
}
function closeGate(){ const g=$("#gate"); if(!g)return; g.classList.add("ok"); setTimeout(()=>g.classList.add("out"),250); setTimeout(()=>{g.remove();GATE_ON=false},900) }
function gateShell(inner){
  gateCSS(); GATE_ON=true; $("#gate")?.remove(); const g=document.createElement("div"); g.id="gate";
  g.innerHTML=`<canvas class="mt"></canvas><div class="gl"><div class="gf">${inner}</div><div class="gr"><canvas></canvas><div class="gtag">Loborgy Studios</div></div></div>`;
  document.body.append(g); mountains($("canvas.mt",g)); setTimeout(()=>dotCat($(".gr canvas",g)),60); return g }
function showLogin(info){
  if($("#gate .gf input[type=password]")&&$("#gate").dataset.k==="login")return new Promise(()=>{});
  return new Promise(res=>{
    const g=gateShell(`<div class="logo" style="width:54px;height:54px;border-radius:18px">${ico("flower")}</div><h2>Bem-vindo de volta</h2><p>Digite sua senha para abrir a Flora. Ela só pede <b>uma vez por dia</b>.</p>
      <input type="password" id="gpw" placeholder="Senha" autocomplete="current-password" autofocus><div class="gerr" id="ger"></div>
      <button class="btn pri" id="gbt">${ico("lock")} Entrar</button><div class="lk">Esqueceu? Rode <span class="mono">Flora_esqueci_senha.bat</span> no PC.</div>`);
    g.dataset.k="login"; const pw=$("#gpw",g),er=$("#ger",g),bt=$("#gbt",g);
    const go1=async()=>{ if(!pw.value)return; bt.disabled=true; er.textContent="";
      try{ const r=await fetch("/api/session/login",{method:"POST",headers:{"Content-Type":"application/json",...H()},body:JSON.stringify({password:pw.value})});
        const j=await r.json().catch(()=>({})); if(!r.ok)throw new Error(j.detail||"Erro "+r.status);
        closeGate(); res(j) }catch(e){ er.textContent=e.message; er.classList.remove("shake"); void er.offsetWidth; er.classList.add("shake"); pw.select() } finally{ bt.disabled=false } };
    bt.onclick=go1; pw.onkeydown=e=>{if(e.key==="Enter")go1()}; setTimeout(()=>pw.focus(),400) }) }
function showSetup(){
  return new Promise(res=>{
    const g=gateShell(`<div class="logo" style="width:54px;height:54px;border-radius:18px">${ico("shield")}</div><h2>Proteja sua Flora</h2><p>Crie uma senha: ela será pedida só <b>uma vez por dia</b>, de manhã. Você pode pular e fazer depois em Segurança.</p>
      <input type="password" id="s1" placeholder="Nova senha (mín. 6)" autocomplete="new-password"><input type="password" id="s2" placeholder="Repita a senha" autocomplete="new-password">
      <input type="email" id="s3" placeholder="Seu e-mail (opcional)"><div class="gerr" id="ger"></div>
      <div class="row"><button class="btn pri" id="sok" style="flex:1">Criar senha</button><button class="btn" id="ssk">Agora não</button></div>`);
    const er=$("#ger",g);
    $("#ssk",g).onclick=async()=>{ try{await api("/api/session/skip","POST")}catch(e){} closeGate(); res(false) };
    $("#sok",g).onclick=async e=>{ if($("#s1",g).value!==$("#s2",g).value){er.textContent="As senhas não conferem.";return}
      try{ e.currentTarget.disabled=true; await api("/api/session/setup","POST",{password:$("#s1",g).value,email:$("#s3",g).value}); closeGate(); toast("Senha criada. Só pedirei de novo amanhã.","ok"); res(true) }
      catch(x){ er.textContent=x.message; e.currentTarget.disabled=false } } }) }

/* ---------------- atualização obrigatória ---------------- */
let FORCE_ON=false;
function forceUpdate(ver){
  if(FORCE_ON)return; FORCE_ON=true; gateCSS();
  const g=document.createElement("div"); g.id="gate"; g.innerHTML=`<canvas class="mt"></canvas><div class="gl" style="grid-template-columns:1fr;width:min(520px,94vw);min-height:0"><div class="gf" style="text-align:center;align-items:center">
   <div class="logo" style="width:60px;height:60px;border-radius:20px">${ico("down")}</div><h2>Atualização obrigatória</h2>
   <p>A versão <b>${esc(ver||"nova")}</b> precisa ser instalada para continuar usando a Flora. Leva poucos segundos e seus dados não mudam.</p>
   <div class="gerr" id="fer"></div><button class="btn pri" id="fgo" style="min-width:220px">${ico("down")} Atualizar agora</button></div></div>`;
  document.body.append(g); mountains($("canvas.mt",g));
  const run=async()=>{ const b=$("#fgo",g); b.disabled=true; b.textContent="Baixando e conferindo a assinatura…"; $("#fer",g).textContent="";
    try{ const r=await fetch("/api/release/apply",{method:"POST",headers:H()}); const j=await r.json().catch(()=>({})); if(!r.ok)throw new Error(j.detail||"erro "+r.status);
      if(j.status==="error")throw new Error(j.error||"Falha ao atualizar");
      b.textContent="Reiniciando…"; try{await fetch("/api/restart",{method:"POST",headers:H()})}catch(e){}
      for(let i=0;i<80;i++){ await sleep(1500); try{ const p=await fetch("/api/ping"); if(p.ok&&i>2){location.reload();return} }catch(e){} }
    }catch(e){ $("#fer",g).textContent=e.message; b.disabled=false; b.innerHTML=ico("down")+" Tentar de novo" } };
  $("#fgo",g).onclick=run; setTimeout(run,900);
}
/* intercepta 401/426 em todas as chamadas */
const _api0=api;
api=async function(path,method,body,raw){
  try{ return await _api0(path,method,body,raw) }
  catch(e){ if(e.message==="login_required"){ if(!GATE_ON){ await showLogin(); location.reload() } return new Promise(()=>{}) }
    if(e.message==="update_required"){ let v=""; try{v=(await _api0("/api/release")).state.latest?.version}catch(x){} forceUpdate(v); return new Promise(()=>{}) }
    throw e } };
async function gate(){
  let s; try{ const r=await fetch("/api/session",{headers:H()}); s=await r.json() }catch(e){ return null }
  window.SESSION=s;
  if(s.login&&!s.authed){ await showLogin(); try{ SESSION=await (await fetch("/api/session",{headers:H()})).json() }catch(e){} }
  else if(!s.login&&!s.prompted&&s.local){ await showSetup(); try{ SESSION=await (await fetch("/api/session",{headers:H()})).json() }catch(e){} }
  return SESSION }

/* ---------------- Segurança ---------------- */
page("security",{title:"Segurança",icon:"lock",async render(el){
  if(!IS_LOCAL){ el.innerHTML=`<div class="banner"><div>As opções de segurança só ficam disponíveis no PC.</div></div>`; return }
  const s=await api("/api/session"); SESSION=s;
  el.innerHTML=`<div class="banner ${s.login?"ok":""}"><div>${s.login?`Login ativo: a senha é pedida <b>uma vez por dia</b> (a sessão vale até as <b>${String(s.reset_hour).padStart(2,"0")}:00</b>).`:"Sem senha: qualquer pessoa na sua rede com acesso ao app abre a Flora. Crie uma senha abaixo."}</div></div>
  <div class="card" style="margin-bottom:14px" id="fsec"><h3>${ico("shield")} Arquivos da Flora</h3><div class="sm mut">verificando…</div></div>
  <div class="grid g2"><div class="card"><h3>${ico("lock")} ${s.login?"Trocar ou remover a senha":"Criar senha"}</h3>
    ${s.login?`<label class="sm mut">Senha atual</label><input type="password" id="pold" autocomplete="current-password">`:""}
    <label class="sm mut">${s.login?"Nova senha":"Senha (mín. 6)"}</label><input type="password" id="pnew" autocomplete="new-password">
    <label class="sm mut">Repita</label><input type="password" id="pnew2" autocomplete="new-password">
    <div class="row" style="margin-top:12px"><button class="btn pri" id="psave">${s.login?"Trocar senha":"Criar senha"}</button>${s.login?`<button class="btn" id="prem">Remover senha</button><button class="btn" id="plog">Sair agora</button>`:""}</div>
    <p class="sm dim" style="margin-top:10px">Trocar a senha encerra as sessões antigas (celular incluso). Esqueceu? Feche a Flora e rode <span class="mono">Flora_esqueci_senha.bat</span>.</p></div>
   <div class="card"><h3>${ico("user")} Conta e sessão</h3>
    <label class="sm mut">Seu e-mail</label><input type="text" id="aemail" value="${esc(s.email||"")}" placeholder="voce@exemplo.com">
    <label class="sm mut" style="margin-top:8px">A sessão vence todo dia às (hora)</label><input type="number" id="ahour" min="0" max="23" value="${s.reset_hour}" style="width:100px">
    <div class="row" style="margin-top:12px"><button class="btn pri" id="asave">Salvar</button></div>
    <p class="sm dim" style="margin-top:10px">${s.dev?`${ico("check")} Opções de desenvolvedor liberadas neste e-mail.`:"O e-mail é só um atalho de interface; a segurança real das atualizações é a assinatura digital."}</p></div></div>`;
  const drawFsec=async(re)=>{ const f=await api(re?"/api/security/files/recheck":"/api/security/files",re?"POST":"GET"); const bad=(f.changed||[]).length;
    $("#fsec").innerHTML=`<h3>${ico("shield")} Arquivos da Flora</h3><div class="row sp"><div><div class="sm"><span class="tag ${(f.perms||"").startsWith("ok")?"ok":"warn"}">Permissões</span> ${esc(f.perms||"ainda não aplicadas")}</div><div class="sm" style="margin-top:6px"><span class="tag ${bad?"err":"ok"}">Integridade</span> ${esc(f.integrity||"")} ${f.checked?`(${f.checked} arquivos)`:""}</div></div><button class="btn sm" id="fre">Verificar agora</button></div>${bad?`<div class="banner err" style="margin-top:8px"><div class="sm">Diferentes do instalado: ${f.changed.slice(0,8).map(esc).join(", ")}. Se não foi você nem uma atualização, reinstale pelo pacote oficial.</div></div>`:""}<p class="sm dim" style="margin-top:8px">A pasta <b>data</b> e o <b>.env</b> (chaves) ficam acessíveis só ao seu usuário do Windows. O código é conferido a cada abertura.</p>`;
    $("#fre").onclick=e=>act(e.currentTarget,()=>drawFsec(true)) };
  drawFsec();
  $("#psave",el).onclick=e=>act(e.currentTarget,async()=>{ if($("#pnew",el).value!==$("#pnew2",el).value)throw new Error("As senhas não conferem.");
    await api(s.login?"/api/session/password":"/api/session/setup","POST",s.login?{old:$("#pold",el).value,new:$("#pnew",el).value}:{password:$("#pnew",el).value}); refreshPage() },"Senha salva.");
  if(s.login){ $("#prem",el).onclick=async e=>{ if(await confirmBox("Remover a senha? A Flora abrirá sem login.","Remover"))act(e.currentTarget,async()=>{ await api("/api/session/password","POST",{old:$("#pold",el).value,remove:true}); refreshPage() },"Senha removida.") };
    $("#plog",el).onclick=async()=>{ await api("/api/session/logout","POST"); location.reload() } }
  $("#asave",el).onclick=e=>act(e.currentTarget,async()=>{ await api("/api/account","POST",{email:$("#aemail",el).value,reset_hour:+$("#ahour",el).value}); await refreshSession() },"Salvo.");
}});
async function refreshSession(){ try{ SESSION=await api("/api/session"); syncDevNav() }catch(e){} }
function syncDevNav(){ const g=GROUPS.find(x=>x[0]==="Sistema"); if(!g)return; const has=g[1].includes("dev");
  if(SESSION&&SESSION.dev&&IS_LOCAL&&!has)g[1].splice(g[1].indexOf("updates")+1,0,"dev"); if((!SESSION||!SESSION.dev)&&has)g[1].splice(g[1].indexOf("dev"),1); if(typeof renderSide==="function"&&CURRENT)renderSide() }

/* ---------------- Desenvolvedor ---------------- */
page("dev",{title:"Desenvolvedor",icon:"dev",async render(el){
  const r=await api("/api/release"); if(!r.dev){ el.innerHTML=`<div class="banner err"><div>Opções de desenvolvedor bloqueadas. Informe o e-mail do desenvolvedor em Segurança.</div></div>`; return }
  const fmt=t=>t?new Date(t*1000).toLocaleString("pt-BR"):"—";
  el.innerHTML=`<div class="banner"><div>Você publica pacotes <b>assinados</b>; a Flora dos seus amigos só instala o que foi assinado pela sua chave (guardada só neste PC em <span class="mono">data/dev</span>). Versão atual: <b>${esc(r.current)}</b>.</div></div>
  <div class="grid g2"><div class="card"><h3>${ico("shield")} Chave de assinatura</h3>
    ${r.has_key?`<div class="sm mut">Chave pública (vai nos convites):</div><div class="mono sm" style="word-break:break-all;margin:6px 0">${esc(r.pubkey)}</div>`:`<p class="sub">Ainda não existe uma chave. Gere uma agora (uma vez só).</p>`}
    <div class="row"><button class="btn ${r.has_key?"":"pri"}" id="kg">${r.has_key?"Chave criada ✓":"Gerar chave"}</button></div>
    <p class="sm dim" style="margin-top:8px">Faça backup da pasta data/dev. Quem perder a chave precisa reconvidar os amigos.</p></div>
  <div class="card"><h3>${ico("down")} Compartilhar atualização</h3>
    <div class="row"><div style="flex:1"><label class="sm mut">Versão</label><input id="dv" placeholder="ex.: 1.5.1"></div><div style="flex:2"><label class="sm mut">Nome</label><input id="dn" placeholder="Melhorias de voz"></div></div>
    <label class="sm mut">Novidades (uma por linha)</label><textarea id="dnotes" rows="3"></textarea>
    <label class="sm mut">Bibliotecas Python novas (opcional, separadas por vírgula)</label><input id="dpip" placeholder="edge-tts>=7.2">
    <div class="row" style="margin-top:8px"><label class="row" style="gap:8px"><input type="checkbox" id="dreq" style="width:auto"> <span>Obrigatória (travar o uso até atualizar)</span></label></div>
    <label class="sm mut" style="margin-top:6px">Versão mínima que pode receber (opcional)</label><input id="dmin" placeholder="1.3.0" style="width:140px">
    <div class="row" style="margin-top:12px"><button class="btn pri" id="dpub" ${r.has_key?"":"disabled"}>${ico("down")} Montar e publicar</button></div>
    <p class="sm dim" style="margin-top:8px">Monta o pacote do código atual, assina e publica no canal. Quem estiver ligado pelo convite recebe em até 20 min (obrigatória: ao abrir).</p></div></div>
  <div class="card"><h3>Pacotes publicados</h3>${(r.releases||[]).length?(r.releases||[]).map(x=>`<div class="row sp" style="padding:8px 0;border-bottom:1px solid var(--line)"><div><b>${esc(x.version)}</b> ${x.required?'<span class="tag warn">obrigatória</span>':""} <span class="sm dim">${esc(x.name||"")} · ${fmt(x.published)}</span></div><button class="btn sm" data-un="${esc(x.version)}">Retirar</button></div>`).join(""):'<div class="empty sm">Nada publicado ainda.</div>'}</div>`;
  $("#kg",el).onclick=e=>{ if(r.has_key)return; act(e.currentTarget,async()=>{await api("/api/release/dev/keygen","POST");refreshPage()},"Chave criada.") };
  $("#dpub",el).onclick=e=>act(e.currentTarget,async()=>{ const x=await api("/api/release/dev/publish","POST",{version:$("#dv",el).value,name:$("#dn",el).value,notes:$("#dnotes",el).value,pip:$("#dpip",el).value,required:$("#dreq",el).checked,min_version:$("#dmin",el).value}); refreshPage(); return x },"Publicado no canal.");
  $$("[data-un]",el).forEach(b=>b.onclick=async()=>{ if(await confirmBox("Retirar a versão "+b.dataset.un+" do canal?","Retirar"))act(b,async()=>{await api("/api/release/dev/"+encodeURIComponent(b.dataset.un),"DELETE");refreshPage()},"Retirada.") });
}});

/* ---------------- canal de atualização na página Atualizações ---------------- */
const _updRender=PAGES.updates.render;
PAGES.updates.render=async function(el){
  if(!IS_LOCAL)return _updRender(el);
  let r={paired:false,state:{},dev:false,current:""}; try{ r=await api("/api/release") }catch(e){}
  await _updRender(el);
  const st=r.state||{}, latest=st.latest, newer=latest&&latest.version&&latest.version!==r.current;
  if(r.paired){
    const drop=$("#udrop",el); if(drop&&!r.dev){ const c=drop.closest(".card"); if(c)c.innerHTML=`<h3>${ico("down")} Atualização segura</h3><p class="sub">Esta Flora recebe atualizações <b>assinadas</b> direto do desenvolvedor. Instalar arquivos .zip na mão está desativado por segurança.</p>`+(c.querySelector(".log")?"":"") }
    const box=document.createElement("div"); box.className="banner "+(newer?"warn":"ok"); box.id="chan";
    box.innerHTML=`<div>${newer?`Nova versão <b>${esc(latest.version)}</b> disponível${latest.required?" (obrigatória)":""}.`:"Você está na versão mais recente do canal."} <span class="sm dim">${st.checked?"Última checagem: "+new Date(st.checked*1000).toLocaleTimeString("pt-BR"):""}${st.error?" · "+esc(st.error):""}</span></div>
      <div class="row">${newer?`<button class="btn pri sm" id="chgo">Atualizar agora</button>`:""}<button class="btn sm" id="chck">Verificar</button></div>`;
    el.prepend(box);
    $("#chck",box).onclick=e=>act(e.currentTarget,async()=>{await api("/api/release/check","POST");refreshPage()},"Verificado.");
    const go1=$("#chgo",box); if(go1)go1.onclick=e=>act(e.currentTarget,async()=>{ const j=await api("/api/release/apply","POST"); if(j.status==="error")throw new Error(j.error); await api("/api/restart","POST"); waitRestart() });
  }
};
