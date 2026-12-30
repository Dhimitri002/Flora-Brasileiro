/* v1.4: Pessoas, HomeKit, Testes remotos, Aparência, Legal, diagnóstico de voz */

/* ---------- diagnóstico de voz (aba em IA e Voz) ---------- */
async function tabDiag(b){
  b.innerHTML=`<div class="banner"><div><b>Ela não fala ou não escuta direito?</b> Rode o teste: ele checa conversor de áudio, cada voz, o microfone e as chaves de reconhecimento, e diz o que consertar.</div></div>
  <div class="row" style="margin-bottom:14px"><button class="btn pri" id="dg">${ico("play")} Testar voz e escuta</button><button class="btn" id="dm">${ico("mic")} Testar microfone (fale por 2s)</button></div><div id="dgo"></div>`;
  $("#dg",b).onclick=e=>act(e.currentTarget,async()=>{ $("#dgo",b).innerHTML='<div class="empty">testando… (até 40s)</div>'; const r=await api("/api/voice/diagnose","POST");
    const steps=r.steps||r; $("#dgo",b).innerHTML=`<div class="card">${steps.map(s=>`<div class="opt"><div><b>${s.ok?"✅":"⚠️"} ${esc(s.name)}</b><small>${esc(s.detail||"")}</small>${!s.ok&&s.fix?`<small style="color:var(--warn)">Como resolver: ${esc(s.fix)}</small>`:""}</div></div>`).join("")}</div>` });
  $("#dm",b).onclick=e=>act(e.currentTarget,async()=>{ const r=await api("/api/voice/mic_test","POST");
    $("#dgo",b).innerHTML=`<div class="banner ${r.ok?"ok":"err"}"><div>${r.ok?`Volume médio ${r.rms}, pico ${r.peak}. ${esc(r.tip||"")}`:esc(r.error||"falhou")}</div></div>` });
}

/* ---------- Pessoas ---------- */
page("people",{title:"Pessoas",icon:"heart",async render(el){
  const d=await api("/api/people");
  const bd=p=>p.days_to_birthday==null?"":p.days_to_birthday===0?'<span class="tag ok">🎂 hoje!</span>':p.days_to_birthday<=30?`<span class="tag warn">🎂 em ${p.days_to_birthday}d</span>`:"";
  el.innerHTML=`<div class="banner"><div><b>Quem importa para você.</b> Cadastre sua namorada, família e amigos: a Flora aprende como tratar cada um, lembra aniversários e usa isso nas conversas (só quando a pessoa é citada ou está falando no Discord). Fica <b>apenas no seu PC</b>. Ela também aprende pelo chat: “anota que a Ana adora girassol”.</div></div>
  <div class="row sp" style="margin-bottom:12px"><span class="mut sm">${d.people.length} pessoa(s)</span><button class="btn pri" id="padd">${ico("plus")} Adicionar pessoa</button></div>
  <div class="grid g2">${d.people.map(p=>`<div class="card"><div class="person"><div class="pav">${esc(p.name[0]||"?").toUpperCase()}</div><div style="flex:1;min-width:0"><b>${esc(p.name)}</b> ${["namorada","namorado","parceira","parceiro"].includes(p.relation)?"💜":""}<div class="sm mut">${esc(p.relation)}${p.birthday?" · "+esc(p.birthday):""} ${bd(p)}</div></div>
    <button class="btn sm" data-e="${p.id}">${ico("edit")}</button></div>${p.likes?`<div class="sm mut" style="margin-top:10px">Gosta de: ${esc(p.likes)}</div>`:""}${(p.notes||[]).length?`<ul class="sm mut" style="margin:8px 0 0;padding-left:18px">${p.notes.slice(-4).map(n=>`<li>${esc(n)}</li>`).join("")}</ul>`:""}</div>`).join("")||'<div class="empty card">Ninguém ainda. Comece pela pessoa mais importante 💜</div>'}</div>`;
  const form=p=>{ p=p||{relation:"namorada"}; modal(`<h3 style="margin:0 0 12px">${p.id?"Editar":"Nova"} pessoa</h3><div class="col">
    <label class="f">Nome<input id="pn" value="${esc(p.name||"")}"></label>
    <label class="f">Relação<select id="pr">${d.relations.map(r=>`<option ${r===p.relation?"selected":""}>${r}</option>`).join("")}</select></label>
    <label class="f">Apelidos (separe por vírgula)<input id="pa" value="${esc((p.aliases||[]).join(", "))}"></label>
    <div class="row"><label class="f" style="flex:1">Aniversário (dd/mm)<input id="pb" value="${esc(p.birthday||"")}"></label><label class="f" style="flex:1">ID no Discord (opcional)<input id="pd" value="${esc(p.discord_id||"")}"></label></div>
    <label class="f">Do que gosta<input id="pl" value="${esc(p.likes||"")}" placeholder="girassol, sushi, séries…"></label>
    <label class="f">Como a Flora deve tratá-la(o)<input id="pt" value="${esc(p.tone||"")}" placeholder="com muito carinho, sem brincadeira pesada…"></label>
    <label class="f">Notas (uma por linha)<textarea id="pnote">${esc((p.notes||[]).join("\n"))}</textarea></label>
    <div class="row" style="justify-content:space-between">${p.id?'<button class="btn bad" id="pdel">Apagar</button>':"<span></span>"}<div class="row"><button class="btn" id="pc">Cancelar</button><button class="btn pri" id="ps">Salvar</button></div></div></div>`,b=>{
    $("#pc",b).onclick=closeModal;
    $("#ps",b).onclick=()=>act($("#ps",b),async()=>{ await api("/api/people","POST",{id:p.id,name:$("#pn",b).value,relation:$("#pr",b).value,aliases:$("#pa",b).value,birthday:$("#pb",b).value,discord_id:$("#pd",b).value,likes:$("#pl",b).value,tone:$("#pt",b).value,notes:$("#pnote",b).value}); closeModal(); refreshPage() },"Salvo");
    if(p.id)$("#pdel",b).onclick=async()=>{ if(await confirmBox("Apagar "+esc(p.name)+"?","Apagar")){await api("/api/people/"+p.id,"DELETE");refreshPage()} } }) };
  $("#padd",el).onclick=()=>form(); $$("[data-e]",el).forEach(b=>b.onclick=()=>form(d.people.find(x=>x.id===b.dataset.e)));
}});

/* ---------- HomeKit ---------- */
page("homekit",{title:"HomeKit (iPhone)",icon:"phone",async render(el){
  const h=await api("/api/homekit");
  const draw=h=>{ el.innerHTML=`<div class="banner"><div><b>Como funciona:</b> a Flora vira uma <b>ponte HomeKit</b>. No app <b>Casa</b> do iPhone aparecem interruptores (${h.switches.map(s=>esc(s.label)).join(", ")}) que você liga por toque, Siri ou automações (ex.: “Ei Siri, ativar modo jogo”). Para a Flora controlar os <i>seus aparelhos</i> do HomeKit, use o Home Assistant (página Casa inteligente). iPhone e PC precisam estar na mesma rede Wi-Fi.</div></div>
   ${!h.available?`<div class="banner err"><div>Falta o pacote <span class="mono">HAP-python</span>. Rode <span class="mono">pip install HAP-python segno base36 PyQRCode</span> (ou reinstale pelo instalador) e reinicie a Flora.</div></div>`:""}
   <div class="grid g2"><div class="card"><h3>Ponte ${h.running?'<span class="tag ok">ligada</span>':'<span class="tag">desligada</span>'} ${h.paired?'<span class="tag acc">pareada</span>':""}</h3>
     <p class="sub">${h.running?"No iPhone: app Casa → <b>+</b> → Adicionar acessório → escaneie o QR (ou digite o código).":"Ligue para gerar o código de pareamento."}</p>
     ${h.error?`<div class="banner warn"><div>${esc(h.error)}</div></div>`:""}
     <div class="row"><button class="btn pri" id="hks">${h.running?"Desligar":"Ligar ponte"}</button><button class="btn" id="hkf" title="Se o iPhone não encontrar a Flora, o firewall do Windows pode estar bloqueando">Liberar no firewall</button><button class="btn" id="hkr">Refazer pareamento</button></div></div>
    <div class="card"><h3>Código de pareamento</h3>${h.running&&!h.paired?`<div class="row" style="gap:18px;align-items:center"><div class="qr">${h.qr_svg}</div><div><div class="kpi mono">${esc(h.pincode)}</div><div class="sm dim">Se o iPhone avisar “acessório não certificado”, toque em <b>Adicionar mesmo assim</b>: é normal para projetos caseiros.</div></div></div>`:h.paired?'<div class="empty sm">Já pareada com um iPhone 💜</div>':'<div class="empty sm">Ligue a ponte para ver o QR.</div>'}</div></div>
   <div class="card" style="margin-top:14px"><h3>Acessórios no app Casa <span class="sm dim">(${h.switches.length} ativos)</span></h3>
     <p class="sub">Escolha o que aparece no iPhone. <b>Botão</b> liga, executa e desliga sozinho; <b>Interruptor</b> mantém o estado; <b>Lâmpada</b> usa o brilho como volume. Depois de mudar, desligue e ligue a ponte.</p>
     <div class="row" style="flex-wrap:wrap;gap:8px 16px">${h.catalog.map(c=>`<label class="sm"><input type="checkbox" data-hk="${c.key}" ${h.switches.some(s=>s.key===c.key)?"checked":""}> ${esc(c.label)} <span class="dim">(${{state:"interruptor",pulse:"botão",dimmer:"lâmpada"}[c.kind]})</span></label>`).join("")}</div>
     <div class="row" style="margin-top:10px"><button class="btn" id="hksv">Salvar seleção</button></div></div>`;
    $("#hksv").onclick=e=>act(e.currentTarget,async()=>{ const ks=[...el.querySelectorAll("[data-hk]")].filter(i=>i.checked).map(i=>i.dataset.hk); await api("/api/config","PUT",{homekit:{switches:ks}}); toast("Salvo. Desligue e ligue a ponte para aplicar.","ok",5000) });
    $("#hks").onclick=e=>act(e.currentTarget,async()=>{ draw(await api("/api/homekit/"+(h.running?"stop":"start"),"POST")) });
    $("#hkf").onclick=e=>act(e.currentTarget,async()=>{ const r=await api("/api/homekit/firewall","POST"); toast(r.result,"ok",6000) });
    $("#hkr").onclick=async()=>{ if(await confirmBox("Isso apaga o pareamento atual. Depois remova a Flora do app Casa e pareie de novo.","Refazer")) draw(await api("/api/homekit/reset","POST")) } };
  draw(h);
}});

/* ---------- Testes remotos (Cloudflare) ---------- */
page("remote",{title:"Testes remotos",icon:"link",async render(el){
  const d=await api("/api/telemetry"); const c=d.client, k=d.collector;
  el.innerHTML=`<div class="banner"><div><b>Para quê?</b> Para você dar a Flora a um amigo testar e <b>receber o diagnóstico de como ela se comporta na máquina dele</b>. É só diagnóstico (versão, sistema, avisos e erros já sem senhas/e-mails/nome de usuário). <b>Não</b> é acesso remoto ao PC dele e <b>não</b> envia conversas, voz nem tela. Só liga se ele aceitar.</div></div>
  <div class="tabs"><button class="${REM_TAB==="host"?"on":""}" data-t="host">Eu recebo (meu PC)</button><button class="${REM_TAB==="guest"?"on":""}" data-t="guest">Eu estou testando (PC do amigo)</button></div><div id="remb"></div>`;
  $$(".tabs button",el).forEach(b=>b.onclick=()=>{REM_TAB=b.dataset.t;refreshPage()});
  const b=$("#remb",el);
  if(REM_TAB==="host"){
    b.innerHTML=`<div class="grid g2"><div class="card"><h3>1. Receber diagnósticos ${k.collector?'<span class="tag ok">coletor ligado</span>':'<span class="tag">desligado</span>'} ${k.tunnel?'<span class="tag ok">túnel ativo</span>':""}</h3>
      <p class="sub">Liga um coletor mínimo e um túnel Cloudflare só para ele. A Flora principal <b>não</b> fica exposta na internet.</p>
      ${!k.cloudflared?`<div class="banner warn"><div>O <span class="mono">cloudflared</span> não está instalado. <button class="btn sm pri" id="rdl">Baixar agora</button> <button class="btn sm" id="rinst">Instalar (winget)</button><div class="sm dim">Sem ele, a Flora tenta o plano B (localhost.run via ssh) se o ssh existir.</div></div></div>`:""}
      ${k.tunnel?`<div class="sm" style="margin-top:8px"><span class="tag ok">${esc(k.provider||"túnel")}</span> no ar há ${Math.floor((k.uptime_s||0)/60)} min · reaberto ${k.restarts||0}x pelo vigia automático</div>`:""}
      ${k.last_error&&!k.tunnel?`<div class="banner err" style="margin-top:8px"><div class="sm">Último erro: ${esc(k.last_error)}</div></div>`:""}
      <div class="row"><button class="btn pri" id="rgo">${k.tunnel?"Desligar tudo":"Ligar coletor + túnel"}</button></div>
      <div id="rinv" style="margin-top:12px">${k.url?`<div class="sm mut">Túnel: <span class="mono">${esc(k.url)}</span></div>`:""}</div></div>
     <div class="card"><h3>2. Convite para o amigo</h3><p class="sub">Ao ligar, aparece um código <span class="mono">FLORA-…</span>. Mande por mensagem. O endereço muda toda vez que o túnel reinicia, então gere um novo se precisar.</p><div id="rcode" class="${d.invite?"":"empty sm"}">${d.invite?`<div class="col"><textarea readonly id="rc" rows="3" class="mono">${esc(d.invite)}</textarea><button class="btn" id="rcp">${ico("copy")} Copiar convite</button><a class="btn" href="/api/telemetry/invite-file" download>Baixar default_invite.txt</a><div class="sm dim">Coloque esse arquivo na pasta raiz do Flora.zip (ao lado do README) antes de entregar: a Flora do amigo conecta sozinha na primeira abertura. O túnel liga sozinho sempre que você abre a Flora.</div></div>`:"ligue o coletor para gerar"}</div></div></div>
     <div class="card" style="margin-top:14px"><div class="row sp"><h3 style="margin:0">Máquinas que reportaram</h3><button class="btn sm" id="rref">${ico("refresh")} atualizar</button></div><div id="rm" style="margin-top:12px">${d.machines.map(m=>`<details class="card" style="margin-bottom:8px;padding:12px"><summary><b>${esc(m.name||m.machine)}</b> · v${esc(m.version)} · ${esc(m.os)} · ${m.reports} relatório(s) · visto ${m.last_seen?new Date(m.last_seen*1000).toLocaleString():"—"}</summary><div class="sm mut" style="margin:6px 0">Python ${esc(m.python)} · ${Object.entries(m.features||{}).map(([a,v])=>a+":"+(v?"✓":"–")).join(" ")}</div><pre class="log">${esc((m.logs||[]).map(l=>new Date(l.ts*1000).toLocaleTimeString()+" ["+l.level+"] "+l.text).join("\n")||"sem avisos/erros 🎉")}</pre></details>`).join("")||'<div class="empty sm">Nenhum relatório ainda.</div>'}</div></div>`;
    $("#rref",b).onclick=refreshPage;
    const rcp0=$("#rcp",b); if(rcp0) rcp0.onclick=()=>{navigator.clipboard.writeText($("#rc",b).value);toast("Copiado","ok")};
    const rdl=$("#rdl",b); if(rdl)rdl.onclick=e=>act(e.currentTarget,async()=>{await api("/api/telemetry/host/download","POST"); toast("cloudflared baixado","ok"); refreshPage()});
    const ri=$("#rinst",b); if(ri)ri.onclick=e=>act(e.currentTarget,async()=>{const r=await api("/api/telemetry/host/install","POST"); toast("Terminou. Se instalou, reinicie a Flora.","ok"); refreshPage()});
    $("#rgo",b).onclick=e=>act(e.currentTarget,async()=>{ if(k.tunnel){await api("/api/telemetry/host/stop","POST");refreshPage();return}
      const r=await api("/api/telemetry/host/start","POST"); $("#rcode",b).innerHTML=`<div class="col"><textarea readonly id="rc" rows="3" class="mono">${esc(r.invite)}</textarea><button class="btn" id="rcp">${ico("copy")} Copiar convite</button></div>`;
      $("#rcp",b).onclick=()=>{navigator.clipboard.writeText(r.invite);toast("Copiado","ok")}; $("#rinv",b).innerHTML=`<div class="sm mut">Túnel: <span class="mono">${esc(r.url)}</span></div>` });
  } else {
    b.innerHTML=`<div class="card" style="max-width:640px"><h3>Compartilhar diagnósticos com quem me convidou ${c.on?'<span class="tag ok">ligado</span>':'<span class="tag">desligado</span>'}</h3>
     ${c.on?`<p class="sub">Enviado ${c.sent}x${c.last_ok?" · último "+new Date(c.last_ok*1000).toLocaleTimeString():""}${c.last_error?` · <span style="color:var(--warn)">${esc(c.last_error)}</span>`:""}. Fila: ${c.queued}.</p><div class="row"><button class="btn" id="rpv">Ver o que é enviado</button><button class="btn bad" id="roff">Desligar agora</button></div>`:
     `<p class="sub">Cole o convite que recebeu. Antes de aceitar, veja exatamente o que seria enviado.</p><div class="col"><label class="f">Convite<input id="rcd" placeholder="FLORA-…"></label><label class="f">Seu nome (opcional)<input id="rnm" placeholder="para saberem quem é"></label>
     <button class="btn" id="rpv">Ver o que seria enviado</button>
     <label class="row sm"><input type="checkbox" id="rok"> Entendi e aceito enviar esses diagnósticos. Posso desligar quando quiser.</label><button class="btn pri" id="rjoin">Aceitar e ligar</button></div>`}
     <pre class="log" id="rpre" style="display:none;margin-top:12px"></pre></div>`;
    $("#rpv",b).onclick=async()=>{ const r=await api("/api/telemetry/preview"); const p=$("#rpre",b); p.style.display="block"; p.textContent=r.preview };
    const j=$("#rjoin",b); if(j)j.onclick=e=>act(e.currentTarget,async()=>{ if(!$("#rok",b).checked){toast("Marque que você aceita.","warn");return}
      const r=await api("/api/telemetry/join","POST",{code:$("#rcd",b).value,name:$("#rnm",b).value,consent:true}); toast(r.result==="ok"?"Ligado e enviado ✓":"Ligado, mas: "+r.result,r.result==="ok"?"ok":"warn"); refreshPage() });
    const o=$("#roff",b); if(o)o.onclick=e=>act(e.currentTarget,async()=>{await api("/api/telemetry/leave","POST");refreshPage()},"Desligado");
  }
}});
let REM_TAB="host";

/* ---------- Aparência ---------- */
page("look",{title:"Aparência",icon:"palette",async render(el){
  const cur=(CFG.ui&&CFG.ui.theme)||localStorage.getItem("ftheme")||"violeta"; const anim=!document.documentElement.classList.contains("noanim");
  el.innerHTML=`<div class="card"><h3>${ico("palette")} Tema de cores</h3><p class="sub">Muda o app inteiro na hora e fica salvo.</p>
   <div class="grid g4">${THEMES.map(([id,n,a,b,bg])=>`<div><div class="swatch ${id===cur?"on":""}" data-th="${id}" style="background:linear-gradient(135deg,${bg} 40%,${a}55)"><i style="background:linear-gradient(135deg,${a},${b})"></i></div><div class="sm" style="margin-top:6px;text-align:center">${n}</div></div>`).join("")}</div></div>
  <div class="card" style="margin-top:14px"><h3>Animações</h3><div class="opt"><div><b>Animações e transições</b><small>Entrada do app, ondas nos botões, balões do chat, fundo em movimento. Desligue em PCs fracos ou se incomodar.</small></div>${sw("fxon",anim)}</div></div>`;
  $$("[data-th]",el).forEach(s=>s.onclick=()=>{applyTheme(s.dataset.th);$$(".swatch",el).forEach(x=>x.classList.toggle("on",x===s));toast("Tema aplicado","ok",1500)});
  $("#fxon",el).onchange=e=>{applyFx(e.target.checked);saveCfg("ui.anim",e.target.checked,null)};
}});

/* ---------- Sobre e Legal ---------- */
page("legal",{title:"Sobre e Legal",icon:"shield",async render(el){
  const l=await api("/api/legal");
  el.innerHTML=`<div class="card"><div class="row" style="gap:16px"><div class="logo" style="width:56px;height:56px;border-radius:18px">${ico("flower")}</div><div><h3 style="font-size:20px;margin:0">Flora <span class="tag acc">v${esc(STATE.version||"")}</span></h3><div class="mut">Um produto <b>Loborgy Studios</b> · © 2026 · todos os direitos reservados</div></div></div>
   <p class="sm mut" style="margin-top:12px">${l.accepted?"Termos aceitos neste computador.":"Termos ainda não aceitos."} Os textos abaixo são <b>rascunhos</b> e precisam de revisão de um advogado antes de a Flora ser distribuída a outras pessoas.</p></div>
  <div class="tabs" style="margin-top:14px">${[["termos","Termos de Uso"],["privacidade","Privacidade"],["registros","Registros e empresa"]].map(([k,n],i)=>`<button data-k="${k}" class="${i?"":"on"}">${n}</button>`).join("")}</div><pre class="log" id="ldoc" style="max-height:none"></pre>`;
  const show=k=>{$("#ldoc",el).textContent=l.docs[k];$$(".tabs button",el).forEach(b=>b.classList.toggle("on",b.dataset.k===k))};
  $$(".tabs button",el).forEach(b=>b.onclick=()=>show(b.dataset.k)); show("termos");
}});

/* ---------- Console (terminal + varredura) ---------- */
page("console",{title:"Console",icon:"terminal",async render(el){
  const info=await api("/api/console/reports"); let hist=[],hi=0,lastReport=info.files[0]||null;
  el.innerHTML=`<div class="banner"><div><b>Terminal da Flora.</b> Digite <span class="mono">ajuda</span>. O comando <span class="mono">varredura</span> procura problemas (pacotes, chaves, voz, MCP, portas, rede, logs) e gera um <b>relatório sem senhas</b> que você pode baixar e me enviar. Comandos do PC: comece com <span class="mono">!</span> (ex.: <span class="mono">!ipconfig</span>).</div></div>
  <div class="row" style="margin-bottom:10px;flex-wrap:wrap"><button class="btn pri" id="cscan">${ico("search")} Rodar varredura</button><button class="btn" id="cscan2">Varredura + testar IA</button><button class="btn" id="cdl" ${lastReport?"":"disabled"}>${ico("download")} Baixar relatório</button><button class="btn" id="ccp">${ico("copy")} Copiar saída</button>
   <label class="row sm mut" style="margin-left:auto" title="Libera comandos do Windows com ! — só funciona neste PC, nunca pelo celular/túnel"><input type="checkbox" id="csh" ${info.shell?"checked":""}> Permitir shell do PC</label></div>
  <div class="term" id="term"><div id="tout"></div><div class="tin"><span class="mono">flora ❯</span><input id="tcmd" autocomplete="off" spellcheck="false" placeholder="ajuda"></div></div>`;
  const out=$("#tout",el), inp=$("#tcmd",el);
  const put=(t,cls)=>{ const d=document.createElement("pre"); d.className="tl "+(cls||""); d.textContent=t; out.append(d); const tm=$("#term",el); tm.scrollTop=tm.scrollHeight };
  put("Flora Console. Digite 'ajuda' para ver os comandos.","dim");
  const run=async line=>{ put("❯ "+line,"cmd"); try{ const r=await api("/api/console","POST",{cmd:line}); if(r.clear)out.innerHTML=""; if(r.out)put(r.out); if(r.report){lastReport=r.report;$("#cdl",el).disabled=false} }catch(e){ put("Erro: "+(e.message||e),"err") } };
  inp.onkeydown=e=>{ if(e.key==="Enter"&&inp.value.trim()){ const v=inp.value; hist.push(v); hi=hist.length; inp.value=""; run(v) } else if(e.key==="ArrowUp"){ if(hi>0){hi--;inp.value=hist[hi]||""} e.preventDefault() } else if(e.key==="ArrowDown"){ hi=Math.min(hist.length,hi+1); inp.value=hist[hi]||"" } };
  $("#term",el).onclick=()=>inp.focus(); inp.focus();
  $("#cscan",el).onclick=()=>run("varredura"); $("#cscan2",el).onclick=()=>run("varredura --llm");
  $("#cdl",el).onclick=()=>{ if(lastReport) location.href=withTok("/api/console/report/"+lastReport) };
  $("#ccp",el).onclick=()=>{ navigator.clipboard.writeText(out.innerText); toast("Saída copiada","ok",1500) };
  $("#csh",el).onchange=async e=>{ await saveCfg("console.shell",e.target.checked,e.target.checked?"Shell liberado neste PC":"Shell desligado") };
}});
