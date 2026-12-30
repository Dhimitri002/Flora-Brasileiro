/* Páginas: Início, Conversa, Imagens, Habilidades */
"use strict";

/* ====================== INÍCIO ====================== */
function sparkline(vals,w=300,h=70){
  if(!vals.length)return `<div class="empty sm">Sem dados ainda: converse com a Flora.</div>`;
  const mx=Math.max(...vals,1),st=w/Math.max(vals.length-1,1);
  const pts=vals.map((v,i)=>`${(i*st).toFixed(1)},${(h-6-(v/mx)*(h-14)).toFixed(1)}`).join(" ");
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><defs><linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="#a78bfa"/><stop offset="1" stop-color="#f472b6"/></linearGradient></defs>
  <polyline fill="none" stroke="url(#sg)" stroke-width="2.5" stroke-linejoin="round" points="${pts}"/></svg><div class="sm dim">últimas ${vals.length} respostas · máx ${mx} ms</div>`;
}
function radar(em){
  const keys=Object.keys(em||{}); if(!keys.length)return"";
  const n=keys.length,c=90,R=70;
  const pt=(i,v)=>{const a=-Math.PI/2+i*2*Math.PI/n;return [c+Math.cos(a)*R*v,c+Math.sin(a)*R*v]};
  const poly=keys.map((k,i)=>pt(i,Math.min(1,em[k])).join(",")).join(" ");
  const grid=[.33,.66,1].map(s=>`<polygon fill="none" stroke="rgba(255,255,255,.1)" points="${keys.map((k,i)=>pt(i,s).join(",")).join(" ")}"/>`).join("");
  const labels=keys.map((k,i)=>{const [x,y]=pt(i,1.28);return `<text x="${x}" y="${y}" fill="#9b99b0" font-size="9.5" text-anchor="middle" dominant-baseline="middle">${k}</text>`}).join("");
  return `<svg viewBox="0 0 180 180" style="width:100%;max-width:230px">${grid}<polygon points="${poly}" fill="rgba(167,139,250,.28)" stroke="#a78bfa" stroke-width="2"/>${labels}</svg>`;
}
page("home",{title:"Início",icon:"home",async render(el){
  const d=await api("/api/dashboard"); STATE=await api("/api/state").catch(()=>STATE);
  const ck=d.checklist,done=ck.filter(c=>c.ok).length,pct=Math.round(done/ck.length*100);
  const lat=d.llm_history.map(x=>x[2]);
  const usage={}; d.llm_history.forEach(x=>usage[x[1]]=(usage[x[1]]||0)+1);
  const total=Object.values(usage).reduce((a,b)=>a+b,0)||1;
  const up=d.uptime; const upS=up>3600?Math.floor(up/3600)+" h "+Math.floor(up%3600/60)+" min":Math.floor(up/60)+" min";
  el.innerHTML=`
  <div class="card" style="background:linear-gradient(135deg,rgba(167,139,250,.16),rgba(244,114,182,.09));margin-bottom:14px">
    <div class="row sp"><div><div class="mut sm">${new Date().toLocaleDateString("pt-BR",{weekday:"long",day:"numeric",month:"long"})}</div>
      <div style="font-size:24px;font-weight:700;margin:2px 0">Oi, ${esc(STATE.owner||"")}! ${faceOf(STATE.expression)}</div>
      <div class="mut">${done===ck.length?"Tudo configurado. A Flora está pronta.":"Faltam "+(ck.length-done)+" passos para deixar tudo pronto."}</div></div>
      <div class="row"><button class="btn" id="qa_see">${ico("monitor")} Ver tela</button><button class="btn" id="qa_game">${ico("game")} Modo jogo</button><button class="btn" id="qa_stop">${ico("stop")} Calar</button><button class="btn pri" onclick="go('chat')">${ico("chat")} Conversar</button></div></div>
  </div>
  <div class="grid g2" style="margin-bottom:14px">
    <div class="card"><h3>${ico("check")} Primeiros passos <span class="tag acc" style="margin-left:auto">${pct}%</span></h3><div class="bar" style="margin:8px 0 12px"><i style="width:${pct}%"></i></div>
      ${ck.map(c=>`<div class="row" style="padding:6px 0;cursor:pointer" data-go="${c.page}"><i class="dot ${c.ok?"ok":"warn"}"></i><div style="flex:1"><div>${c.label}</div>${c.ok?"":`<div class="sm dim">${c.hint}</div>`}</div>${c.ok?"":`<span class="tag">abrir</span>`}</div>`).join("")}</div>
    <div class="grid" style="align-content:start">
      <div class="grid g3" style="grid-template-columns:repeat(3,1fr)">
        <div class="card"><div class="mut sm">Ferramentas</div><div class="kpi">${d.tools}</div></div>
        <div class="card"><div class="mut sm">MCP ativos</div><div class="kpi">${d.mcp_ok}</div></div>
        <div class="card"><div class="mut sm">Ligada há</div><div class="kpi" style="font-size:20px;padding-top:5px">${upS}</div></div></div>
      <div class="card"><h3>${ico("bolt")} Velocidade da IA</h3>${sparkline(lat)}</div>
    </div></div>
  <div class="grid g3">
    <div class="card"><h3>${ico("heart")} Emoções agora</h3><div style="display:grid;place-items:center">${radar(d.emotion)}</div></div>
    <div class="card"><h3>${ico("spark")} Quem está respondendo</h3>${Object.keys(usage).length?Object.entries(usage).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<div style="margin:9px 0"><div class="row sp sm"><span>${esc(k)}</span><span class="dim">${v}</span></div><div class="bar"><i style="width:${v/total*100}%"></i></div></div>`).join(""):`<div class="empty sm">Nenhuma resposta ainda.</div>`}
      <div class="sm dim" style="margin-top:8px">Voz: ${esc(d.tts.engine||"—")}${d.tts.error?` · <span style="color:var(--warn)">${esc(d.tts.error.slice(0,80))}</span>`:""}</div></div>
    <div class="card"><h3>${ico("plug")} Conexões</h3>
      ${[["Discord",STATE.discord&&STATE.discord.ready,"discord"],["Google",STATE.google&&STATE.google.connected,"google"],["Microfone",STATE.voice&&STATE.voice.enabled,"ai"],["Celular",CFG.web&&CFG.web.lan_access,"net"]].map(([n,ok,p])=>`<div class="row sp" style="padding:8px 0;cursor:pointer" data-go="${p}"><span>${n}</span><span class="tag ${ok?"ok":""}">${ok?"ligado":"desligado"}</span></div>`).join("")}
    </div></div>`;
  $$("[data-go]",el).forEach(x=>x.onclick=()=>go(x.dataset.go));
  $("#qa_see",el).onclick=e=>act(e.currentTarget,async()=>{const r=await api("/api/see","POST",{});modal(`<h3 style="margin:0 0 8px">${ico("monitor")} O que a Flora viu</h3><p>${esc(r.text)}</p><div class="row" style="justify-content:flex-end"><button class="btn pri" onclick="closeModal()">Fechar</button></div>`)});
  $("#qa_game",el).onclick=()=>saveCfg("engines.game",!CFG.engines.game,CFG.engines.game?"Modo jogo desligado":"Modo jogo ligado");
  $("#qa_stop",el).onclick=()=>api("/api/stop_speaking","POST");
}});

/* ====================== CONVERSA ====================== */
const CHAT={seen:[],typing:false,rec:null};
function fmtTime(ts){ const d=ts?new Date(ts*1000):new Date(); return d.toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"}) }
function addMsg(role,text,opts={}){
  const box=$("#msgs"); if(!box)return;
  const key=role+"|"+text; if(!opts.force){ if(CHAT.seen.includes(key))return; CHAT.seen.push(key); CHAT.seen=CHAT.seen.slice(-30) }
  const d=document.createElement("div");
  if(role==="system"){d.className="sys";d.textContent=text}
  else{ d.className="m "+(role==="user"?"user":"bot");
    d.innerHTML=`<div class="av">${role==="user"?esc((STATE.owner||"V")[0].toUpperCase()):faceOf(STATE.expression)}</div><div><div class="bub">${esc(text)}</div><div class="meta">${opts.who?esc(opts.who)+" · ":""}${opts.src&&opts.src!=="ui"?esc(opts.src)+" · ":""}${fmtTime(opts.ts)}</div></div>`}
  box.append(d); box.scrollTop=box.scrollHeight; return d;
}
function addImages(urls,prompt){
  const box=$("#msgs"); if(!box)return; const d=document.createElement("div"); d.className="m bot";
  d.innerHTML=`<div class="av">${ico("image")}</div><div style="min-width:0"><div class="bub"><div class="sm mut">${esc(prompt||"imagem")}</div><div class="imgs">${urls.map(u=>`<img src="${withTok(u)}" onclick="window.open(this.src)">`).join("")}</div></div></div>`;
  box.append(d); box.scrollTop=box.scrollHeight;
}
function setTyping(on){
  const box=$("#msgs"); if(!box)return; let t=$("#typing"); CHAT.typing=on;
  if(on&&!t){t=document.createElement("div");t.id="typing";t.className="m bot";t.innerHTML=`<div class="av">${faceOf(STATE.expression)}</div><div class="bub"><span class="typing"><i></i><i></i><i></i></span></div>`;box.append(t);box.scrollTop=box.scrollHeight}
  if(!on&&t)t.remove();
}
function actItem(title,sub){ const a=$("#act"); if(!a)return; const d=document.createElement("div"); d.className="it"; d.innerHTML=`<b>${esc(title)}</b><small>${esc(sub||"")}</small>`; a.prepend(d); while(a.children.length>40)a.lastChild.remove() }

page("chat",{title:"Conversa",icon:"chat",async render(el){
  el.className="chatwrap"; el.style.maxWidth="1280px";
  el.innerHTML=`<div class="chat"><div id="msgs"></div>
    <div class="composer"><button class="btn ico micbtn" id="mic" title="Falar (gravar)">${ico("mic")}</button>
      <textarea id="inp" rows="1" placeholder="Fale com a ${esc(STATE.name||"Flora")}… (Enter envia)"></textarea>
      <label class="row sm mut" style="gap:6px;flex:none" title="A Flora responde falando"><span class="sw"><input type="checkbox" id="speak" ${localStorage.fspeak!=="0"?"checked":""}><span></span></span>voz</label>
      <button class="btn pri" id="send">${ico("send")}</button></div></div>
    <div class="act" id="side2"><div class="card" style="padding:12px"><div class="row sp sm"><b>Microfone do PC</b><span class="tag" id="micst">—</span></div><div class="lvl" style="margin-top:8px"><i id="lvl"></i></div></div>
      <div id="pendbox"></div><div class="sm dim" style="padding:0 4px">Atividade</div><div class="act" id="act"></div></div>`;
  CHAT.seen=[];
  try{ (await api("/api/history")).forEach(m=>addMsg(m.role==="assistant"?"bot":m.role,m.text,{who:m.who,ts:m.ts,force:true,src:m.source})) }catch(e){}
  if(!$("#msgs").children.length)addMsg("system","Diga oi! Você pode digitar, falar pelo microfone ou chamar pelo nome.",{force:true});
  const renderPend=()=>{ const b=$("#pendbox"); if(!b)return; b.innerHTML=PENDING.map(p=>`<div class="card" style="padding:12px;border-color:rgba(251,191,36,.4)"><b class="sm">${ico("shield")} Permitir?</b><div class="mono" style="margin:6px 0;word-break:break-all">${esc(p.tool)}(${esc(JSON.stringify(p.args).slice(0,160))})</div><div class="row"><button class="btn sm pri" onclick="resolvePending('${p.id}',true)">Permitir</button><button class="btn sm" onclick="resolvePending('${p.id}',false)">Negar</button></div></div>`).join("") };
  renderPend();
  const inp=$("#inp"); inp.focus();
  inp.oninput=()=>{inp.style.height="auto";inp.style.height=Math.min(140,inp.scrollHeight)+"px"};
  const send=async()=>{ const t=inp.value.trim(); if(!t)return; inp.value="";inp.style.height="auto"; addMsg("user",t,{}); setTyping(true);
    try{ const r=await api("/api/chat","POST",{text:t,tts:$("#speak").checked}); setTyping(false); addMsg("bot",r.reply,{}); if(r.audio)playUrl(r.audio) }
    catch(e){ setTyping(false); addMsg("system","⚠ "+e.message,{force:true}) } };
  $("#send").onclick=send; inp.onkeydown=e=>{ if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send()} };
  $("#speak").onchange=e=>localStorage.fspeak=e.target.checked?"1":"0";
  /* gravação pelo navegador (celular precisa de HTTPS; no PC usa o microfone do navegador) */
  $("#mic").onclick=async()=>{
    const b=$("#mic"); if(CHAT.rec){CHAT.rec.stop();return}
    if(!navigator.mediaDevices||!window.isSecureContext){toast("O microfone no celular exige HTTPS: ligue em Celular e Rede. No PC, use a escuta automática (IA e Voz).","warn",7000);return}
    try{ const st=await navigator.mediaDevices.getUserMedia({audio:true}); const rec=new MediaRecorder(st),chunks=[]; CHAT.rec=rec; b.classList.add("rec");
      rec.ondataavailable=e=>chunks.push(e.data);
      rec.onstop=async()=>{ st.getTracks().forEach(t=>t.stop()); CHAT.rec=null; b.classList.remove("rec"); setTyping(true);
        try{ const r=await api("/api/voice","POST",new Blob(chunks),true); setTyping(false); if(r.text){addMsg("user",r.text,{});addMsg("bot",r.reply,{});if(r.audio)playUrl(r.audio)}else toast("Não entendi o áudio.","warn") }
        catch(e){setTyping(false);toast(e.message,"error")} };
      rec.start(); setTimeout(()=>{ if(CHAT.rec)CHAT.rec.stop() },20000);
    }catch(e){toast("Sem acesso ao microfone: "+e.message,"error")} };
  const off=onEvent(ev=>{
    if(ev.type==="message"&&$("#msgs")){ if(ev.conv&&ev.conv!=="main")return;
      if(ev.role==="user"){ if(ev.source!=="ui")addMsg("user",ev.text,{who:ev.who,src:ev.source}) }
      else if(ev.role==="assistant")addMsg("bot",ev.text,{src:ev.source});
      else if(ev.role==="system")addMsg("system",ev.text,{force:true}) }
    else if(ev.type==="heard")actItem((ev.accepted===false?"ouviu (ignorou): ":"ouviu: ")+ev.text,ev.accepted===false?"sem a palavra de ativação":"");
    else if(ev.type==="tool")actItem("ferramenta: "+ev.name,JSON.stringify(ev.args||{}).slice(0,100));
    else if(ev.type==="thought")actItem("pensamento",ev.text);
    else if(ev.type==="discord_msg")actItem("Discord: "+ev.author,ev.text);
    else if(ev.type==="image")addImages([ev.url],ev.prompt);
    else if(ev.type==="pending"||ev.type==="pending_done")renderPend();
    else if(ev.type==="mic_level"){const l=$("#lvl");if(l)l.style.width=Math.round(ev.level*100)+"%";const s=$("#micst");if(s){s.textContent=ev.recording?"gravando":"ouvindo";s.className="tag ok"}}
    else if(ev.type==="voice_state"){const s=$("#micst");if(s){s.textContent=ev.enabled?"ligado":"desligado";s.className="tag "+(ev.enabled?"ok":"")}}
  });
  PAGES._cleanup=off;
  const s=$("#micst"); if(s){const on=STATE.voice&&STATE.voice.enabled;s.textContent=on?"ligado":"desligado";s.className="tag "+(on?"ok":"")}
}});

/* ====================== IMAGENS ====================== */
page("images",{title:"Imagens",icon:"image",short:"Imagens",async render(el){
  const E=await api("/api/image/engines");
  el.innerHTML=`<div class="card" style="margin-bottom:14px"><h3>${ico("image")} Gerador de imagens</h3><p class="sub">Escolha quem gera. “Automático” tenta um por um até algum funcionar. Cada serviço tem as próprias regras de conteúdo; os que pedem chave são grátis (salve em Sistema → Chaves).</p>
    <div class="col"><textarea id="ip" rows="2" placeholder="Descreva a imagem… ex.: gato astronauta flutuando entre flores, estilo anime"></textarea>
    <div class="row" style="flex-wrap:wrap"><label class="row sm mut">Gerador <select id="ie" style="width:230px"><option value="auto">Automático (tenta em ordem)</option>${E.engines.map(x=>`<option value="${x.id}" ${E.current===x.id?"selected":""}>${esc(x.name)} ${x.ready?"":"· falta chave"}</option>`).join("")}</select></label>
      <label class="row sm mut">Quantas <input id="ic" type="number" min="1" max="12" value="1" style="width:70px"></label>
      <label class="row sm mut" title="Só o AI Horde usa: pede aos workers para não filtrar conteúdo adulto"><input type="checkbox" id="in" ${E.nsfw?"checked":""}> Modo sem filtro (AI Horde, +18)</label>
      <label class="row sm mut">Estilo <select id="isty" style="width:120px">${[["geral","Geral"],["realista","Realista"],["anime","Anime"]].map(([v,n])=>`<option value="${v}" ${(CFG.image||{}).style===v?"selected":""}>${n}</option>`).join("")}</select></label>
      <button class="btn pri" id="igo">${ico("spark")} Gerar</button><span id="ist" class="sm dim"></span></div>
    <div class="sm dim" id="ihint"></div></div>
    <details style="margin-top:12px"><summary>Testar cada gerador</summary><div class="col" style="margin-top:8px">${E.engines.map(x=>`<div class="row sp" style="padding:6px 0;border-bottom:1px solid var(--line)"><div><b>${esc(x.name)}</b> <span class="sm dim">${esc(x.desc)}</span><div class="sm" id="tr_${x.id}"></div></div><button class="btn sm" data-te="${x.id}" ${x.ready?"":"disabled title='falta chave'"}>Testar</button></div>`).join("")}</div>
      <label class="f" style="margin-top:10px">Endereço do Stable Diffusion no PC (Automatic1111/Forge com --api)<input id="ilu" value="${esc((CFG.image||{}).local_url||"http://127.0.0.1:7860")}"></label></details></div>
    <div class="row sp" style="margin-bottom:10px"><b>Galeria</b><button class="btn sm" id="irf">${ico("refresh")}</button></div><div class="grid g4" id="gal"></div>`;
  $("#isty").onchange=()=>saveCfg("image.style",$("#isty").value,null);
  $("#ilu").onchange=()=>saveCfg("image.local_url",$("#ilu").value.trim(),"Salvo");
  $$("[data-te]",el).forEach(b=>b.onclick=async()=>{ const id=b.dataset.te, out=$("#tr_"+id); out.className="sm"; out.textContent="Testando… (pode levar até 2 min)"; b.disabled=true;
    try{ const r=await api("/api/image/test/"+id,"POST"); out.innerHTML=r.ok?`<span style="color:var(--ok)">✓ funcionou em ${r.seconds}s</span>`:`<span style="color:var(--bad)">✗ ${esc(r.error)}</span>`; if(r.ok&&window._imgLoad) window._imgLoad() }catch(e){ out.innerHTML=`<span style="color:var(--bad)">✗ ${esc(e.message)}</span>` } b.disabled=false });
  const hint=()=>{ const x=E.engines.find(e=>e.id===$("#ie").value); $("#ihint").textContent=x?`${x.name}: ${x.desc}${x.ready?"":" — faltam as chaves: "+x.missing.join(", ")}`:"Automático: perchance → pollinations → horde → together → cloudflare → huggingface (pula os sem chave)." };
  $("#ie").onchange=()=>{hint(); saveCfg("image.engine",$("#ie").value,null)}; hint();
  const load=async()=>{ const g=await api("/api/images"); $("#gal").innerHTML=g.length?g.map(i=>`<a href="${withTok(i.url)}" target="_blank" class="card" style="padding:6px"><img src="${withTok(i.url)}" loading="lazy" style="width:100%;border-radius:11px;display:block"></a>`).join(""):`<div class="empty" style="grid-column:1/-1">Nenhuma imagem ainda.</div>` };
  window._imgLoad=load; $("#irf").onclick=load; await load();
  $("#igo").onclick=e=>act(e.currentTarget,async()=>{ const p=$("#ip").value.trim(); if(!p){toast("Descreva a imagem primeiro.","warn");return}
    const eng=$("#ie").value; $("#ist").textContent=eng==="horde"?"Na fila do AI Horde… pode levar 1–3 min.":"Gerando… (Perchance: a primeira vez abre o navegador interno)"; try{ await api("/api/image","POST",{prompt:p,count:+$("#ic").value||1,engine:eng==="auto"?null:eng,nsfw:$("#in").checked}) } finally{ $("#ist").textContent="" } await load(); },"Imagens prontas");
}});

/* ====================== HABILIDADES ====================== */
page("skills",{title:"Habilidades",icon:"tools",async render(el){
  const tools=await api("/api/tools"); const groups=[...new Set(tools.map(t=>t.group))].sort();
  let q="",grp="";
  el.innerHTML=`<div class="row" style="margin-bottom:12px"><input id="sq" type="search" placeholder="Buscar entre ${tools.length} habilidades…" style="max-width:340px"><select id="sg" style="width:190px"><option value="">Todos os grupos</option>${groups.map(g=>`<option>${esc(g)}</option>`).join("")}</select>
    <span class="sm dim">Permitir = a Flora usa sozinha · Perguntar = ela pede sua aprovação · Bloquear = desligada</span></div><div class="grid g2" id="sl"></div>`;
  const draw=()=>{ const l=tools.filter(t=>(!grp||t.group===grp)&&(!q||(t.name+t.description).toLowerCase().includes(q)));
    $("#sl").innerHTML=l.map(t=>`<div class="card" style="padding:14px"><div class="row sp"><b class="mono">${esc(t.name)}</b><span class="tag ${t.source==="mcp"?"acc":""}">${esc(t.group)}</span></div>
      <div class="sm mut" style="margin:5px 0 10px">${esc(t.description)}</div>
      <div class="row sp"><div class="seg" data-t="${esc(t.name)}">${[["allow","Permitir"],["ask","Perguntar"],["deny","Bloquear"]].map(([k,n])=>`<button class="${k} ${t.permission===k?"on":""}" data-k="${k}">${n}</button>`).join("")}</div>
      <button class="btn sm" data-run="${esc(t.name)}">${ico("play")} Testar</button></div></div>`).join("")||`<div class="empty">Nada encontrado.</div>`;
    $$(".seg button",el).forEach(b=>b.onclick=async()=>{ const n=b.parentElement.dataset.t; try{ await api("/api/tools/permission","PUT",{name:n,permission:b.dataset.k}); tools.find(t=>t.name===n).permission=b.dataset.k; $$("button",b.parentElement).forEach(x=>x.classList.toggle("on",x===b)) }catch(e){toast(e.message,"error")} });
    $$("[data-run]",el).forEach(b=>b.onclick=()=>runTool(tools.find(t=>t.name===b.dataset.run)));
  };
  $("#sq").oninput=e=>{q=e.target.value.toLowerCase();draw()}; $("#sg").onchange=e=>{grp=e.target.value;draw()}; draw();
}});
function runTool(t){
  const ps=Object.entries(t.params||{});
  modal(`<h3 style="margin:0 0 4px" class="mono">${esc(t.name)}</h3><p class="sub mut sm">${esc(t.description)}</p>
    <div class="col">${ps.map(([k,v])=>`<label class="f">${esc(k)}<input data-a="${esc(k)}" placeholder="${esc(v)}"></label>`).join("")||'<div class="mut sm">Sem parâmetros.</div>'}</div>
    <pre class="log" id="rr" style="display:none;margin-top:12px"></pre>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" onclick="closeModal()">Fechar</button><button class="btn pri" id="rgo">${ico("play")} Executar</button></div>`,
    b=>$("#rgo",b).onclick=e=>act(e.currentTarget,async()=>{ const args={}; $$("[data-a]",b).forEach(i=>{ if(i.value!=="")args[i.dataset.a]=i.value });
      const r=await api("/api/tools/run","POST",{name:t.name,args}); const o=$("#rr",b); o.style.display="block"; o.textContent=r.result }));
}
