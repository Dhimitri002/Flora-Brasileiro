/* Páginas: Discord, Google, MCP, Persona, Mente */
"use strict";
async function keyField(name,label,help,url){
  const ks=window._KEYS||(window._KEYS=await api("/api/keys").catch(()=>({}))); const k=ks[name]||{count:0,preview:""};
  return `<label class="f"><span class="row sp"><span>${label}</span>${k.count?`<span class="tag ok">salva ${esc(k.preview)}</span>`:`<span class="tag warn">vazia</span>`}</span>
    <div class="row" style="flex-wrap:nowrap"><input type="password" data-key="${name}" placeholder="${k.count?"•••• (cole outra para trocar)":"cole aqui"}" autocomplete="off"><button class="btn" data-savekey="${name}">Salvar</button></div>
    <span class="help">${help||""} ${url?`<a href="${url}" target="_blank">onde conseguir</a>`:""}</span></label>`;
}
function bindKeys(root,after){
  $$("[data-savekey]",root).forEach(b=>b.onclick=()=>act(b,async()=>{ const n=b.dataset.savekey,i=$(`[data-key="${n}"]`,root); if(!i.value.trim()){toast("Cole o valor primeiro.","warn");return}
    window._KEYS=await api("/api/keys","PUT",{[n]:i.value.trim()}); i.value=""; toast("Chave salva no .env","ok"); if(after)after() }));
}

/* ====================== DISCORD ====================== */
page("discord",{title:"Discord",icon:"discord",async render(el){
  const d=await api("/api/discord"); let ch=[]; try{ch=await api("/api/discord/channels")}catch(e){}
  const D=CFG.discord||{};
  const st=d.ready?`<span class="tag ok">conectada como ${esc(d.user)}</span>`:d.error?`<span class="tag err">${esc(d.error)}</span>`:`<span class="tag">desligada</span>`;
  el.innerHTML=`<div class="grid g2">
   <div class="card"><h3>${ico("discord")} Conexão ${st}</h3><p class="sub">Crie o bot em discord.com/developers, ative "Message Content" e "Server Members" e cole o token.</p>
     <div class="col">${await keyField("DISCORD_BOT_TOKEN","Token do bot","Fica só no seu PC (.env).","https://discord.com/developers/applications")}${await keyField("DISCORD_CLIENT_ID","Client ID","Só para gerar o link de convite.")}
     <div class="row"><button class="btn pri" id="dstart">${ico("play")} ${d.ready?"Reconectar":"Ligar"}</button>${d.ready?`<button class="btn" id="dstop">${ico("stop")} Desligar</button>`:""}${d.invite?`<a class="btn" href="${d.invite}" target="_blank">${ico("link")} Convidar bot</a>`:""}</div>
     ${d.ready?`<div class="sm dim">${d.guilds.length} servidor(es): ${esc(d.guilds.join(", "))}${d.latency_ms!=null?` · ${d.latency_ms} ms`:""}</div>`:""}</div></div>
   <div class="card"><h3>${ico("shield")} Quem é o dono?</h3><p class="sub">Só o dono pode mandar a Flora mexer no PC. Os outros só conversam.</p>
     <div class="banner ok" style="margin:0 0 12px"><div>Para se cadastrar: mande uma <b>mensagem privada</b> ao bot com <span class="mono" style="font-size:15px;color:var(--ok)">!dono ${esc(d.pair_code||"")}</span></div></div>
     <label class="f">IDs de donos (separados por vírgula)<input id="owners" value="${esc((d.owner_ids||[]).join(", "))}"></label>
     <div class="row" style="margin-top:8px"><button class="btn" id="saveowners">Salvar donos</button></div></div>
  </div>
  <div class="card" style="margin:14px 0"><h3>${ico("cog")} Comportamento</h3>
    ${optRow("Responder quando me marcam","@Flora numa mensagem","discord.reply_to_mentions","bool")}
    ${optRow("Responder quando dizem meu nome","Escrever 'flora' no texto (aceita Lora, Laura…)","discord.reply_to_name","bool")}
    ${optRow("Responder DMs do dono","Conversa privada","discord.reply_in_dm","bool")}
    ${optRow("Responder DMs de desconhecidos","Só conversa, sem ferramentas","discord.dm_strangers","bool")}
    ${optRow("Ouvir em chamadas de voz","Precisa do pacote discord-ext-voice-recv","discord.voice_listen","bool")}
    ${optRow("Exigir o nome na chamada","Só responde quando alguém a chama","discord.voice_wake_required","bool")}
    ${optRow("Entrar sozinha na call do dono","Quando você entra num canal de voz","discord.auto_join_voice","bool")}
    ${optRow("Limite por pessoa","Respostas por minuto (anti-spam)","discord.max_per_minute","num",{min:1,max:30})}
    ${optRow("Status do bot","Texto 'jogando…' no Discord","discord.status_text","text")}
    <div class="sm" style="margin-top:8px;color:var(--warn)">Ferramentas para desconhecidos ficam sempre desligadas por segurança.</div></div>
  <div class="card" style="margin:14px 0" id="botcard"><h3>${ico("game")} Bot de comandos (estilo Loritta, Mudae, Carl-bot, Dyno)</h3>
    <p class="sub">Além de conversar, a Flora responde a comandos com <b>${esc(CFG.bot?.prefix||"!")}</b> ou barra <b>/</b>: economia, XP, jogos, gifs, colecionáveis, música/lofi, moderação, sorteios, tickets e mais. Digite <span class="mono">/ajuda</span> no Discord.</p>
    <div id="botstat" class="sm mut" style="margin-bottom:10px">carregando…</div>
    ${optRow("Ligar o bot de comandos","Desligue para ela só conversar","bot.enabled","bool")}
    ${optRow("Prefixo","Para quem prefere !comando (reinicie o Discord depois)","bot.prefix","text")}
    ${optRow("Comandos de barra (/)","Aparecem ao digitar /","bot.slash","bool")}
    ${optRow("Economia e XP","Moeda, daily, loja, níveis","bot.economy","bool")}
    ${optRow("Jogos","Velha, forca, quiz, blackjack, slots…","bot.games","bool")}
    ${optRow("Gifs e reações","Abraço, tapa, memes, busca de gifs","bot.gifs","bool")}
    ${optRow("Colecionáveis (Mudae)","Sorteia personagens para reivindicar","bot.gacha","bool")}
    ${optRow("Música e rádio lofi","Precisa de yt-dlp, ffmpeg e PyNaCl","bot.music","bool")}
    ${optRow("Moderação","Ban, mute, avisos, automod","bot.moderation","bool")}
    ${optRow("Ganhar XP por mensagem","Sobe de nível conversando","bot.xp","bool")}
    ${optRow("Moeda","Emoji/nome da moeda","bot.currency","text")}
    <div class="col" style="margin-top:12px">${await keyField("GIPHY_API_KEY","Giphy (opcional)","Melhora a busca de gifs. Grátis em developers.giphy.com.","https://developers.giphy.com/")}${await keyField("TENOR_API_KEY","Tenor (opcional)","Outra fonte de gifs. Grátis no Google Cloud (Tenor API).","https://developers.google.com/tenor")}</div>
    <details style="margin-top:10px"><summary>Ver todos os comandos</summary><div id="botcmds" class="sm" style="margin-top:8px"></div></details></div>
  <div class="grid g2">
   <div class="card"><h3>${ico("mic")} Chamada de voz</h3>${d.voice?`<div class="banner ok" style="margin:0 0 10px"><div>Na chamada <b>${esc(d.voice)}</b>${(d.members_in_voice||[]).length?" com "+esc(d.members_in_voice.join(", ")):""}</div></div><button class="btn bad" id="dleave">Sair da chamada</button>`:
     `<p class="sub">Escolha um canal de voz para entrar (ou fique no canal e peça: "Flora, entra na call").</p>`}
     <div class="col">${ch.flatMap(g=>g.voice.map(v=>`<div class="row sp"><span>${esc(g.guild)} · 🔊 ${esc(v.name)} <span class="dim sm">(${v.members})</span></span><button class="btn sm" data-join="${v.id}">Entrar</button></div>`)).join("")||'<div class="empty sm">Nenhum canal de voz (conecte o bot).</div>'}</div></div>
   <div class="card"><h3>${ico("send")} Enviar mensagem</h3><div class="col"><select id="dch">${ch.flatMap(g=>g.text.map(c=>`<option value="${c.id}">${esc(g.guild)} · #${esc(c.name)}</option>`)).join("")||"<option value=''>(sem canais)</option>"}</select>
     <textarea id="dtxt" rows="2" placeholder="Mensagem…"></textarea><button class="btn pri" id="dsend">${ico("send")} Enviar</button></div></div></div>
  <div class="card" style="margin-top:14px"><h3>${ico("chat")} Últimas vezes que me chamaram</h3>${(d.mentions||[]).length?(d.mentions||[]).slice().reverse().map(m=>`<div class="row" style="padding:6px 0;border-bottom:1px solid var(--line)"><span class="tag">${esc(m.guild)}</span><b>${esc(m.author)}</b><span class="mut" style="flex:1">${esc(m.text)}</span></div>`).join(""):'<div class="empty sm">Ninguém chamou ainda.</div>'}</div>`;
  bindKeys(el,refreshPage);
  bindOpts(el,[["discord.reply_to_mentions","bool"],["discord.reply_to_name","bool"],["discord.reply_in_dm","bool"],["discord.dm_strangers","bool"],["discord.voice_listen","bool"],["discord.voice_wake_required","bool"],["discord.auto_join_voice","bool"],["discord.max_per_minute","num"],["discord.status_text","text"],["bot.enabled","bool"],["bot.prefix","text"],["bot.slash","bool"],["bot.economy","bool"],["bot.games","bool"],["bot.gifs","bool"],["bot.gacha","bool"],["bot.music","bool"],["bot.moderation","bool"],["bot.xp","bool"],["bot.currency","text"]]);
  api("/api/bot").then(b=>{const n={economy:"💰 Economia",games:"🎮 Jogos",gifs:"🎞️ Gifs",gacha:"💞 Colecionáveis",music:"🎵 Música",moderation:"🛡️ Moderação",community:"🏘️ Comunidade",utility:"🧰 Utilidades e IA"};$("#botstat",el).innerHTML=b.running?`<span class="tag ok">no ar</span> ${b.commands} comandos · ${b.slash} de barra`+(b.errors?.length?` <span class="tag err">${esc(b.errors.join("; "))}</span>`:""):`<span class="tag">ligue o Discord para ver os comandos</span>`;$("#botcmds",el).innerHTML=Object.entries(b.by_cat||{}).map(([k,v])=>`<p><b>${n[k]||k}</b><br><span class="mono">${v.map(esc).join("  ")}</span></p>`).join("")}).catch(()=>{});
  $("#dstart",el).onclick=e=>act(e.currentTarget,async()=>{await api("/api/discord/restart","POST");refreshPage()},"Discord ligando…");
  const ds=$("#dstop",el); if(ds)ds.onclick=e=>act(e.currentTarget,async()=>{await api("/api/discord/stop","POST");refreshPage()});
  $("#saveowners",el).onclick=e=>act(e.currentTarget,()=>saveCfg("discord.owner_ids",$("#owners").value.split(/[,\s]+/).filter(Boolean),"Donos salvos"));
  $$("[data-join]",el).forEach(b=>b.onclick=()=>act(b,async()=>{const r=await api("/api/discord/join","POST",{channel:b.dataset.join});toast(r.result,"ok");refreshPage()}));
  const dl=$("#dleave",el); if(dl)dl.onclick=()=>act(dl,async()=>{await api("/api/discord/leave","POST");refreshPage()});
  $("#dsend",el).onclick=e=>act(e.currentTarget,async()=>{const r=await api("/api/discord/send","POST",{channel:$("#dch").value,text:$("#dtxt").value});toast(r.result,"ok");$("#dtxt").value=""});
  const off=onEvent(ev=>{ if(ev.type==="discord")refreshPage() }); PAGES._cleanup=off;
}});

/* ====================== GOOGLE ====================== */
page("google",{title:"Google",icon:"mail",async render(el){
  const g=await api("/api/google"); const step=!g.credentials_file?1:!g.connected?2:3;
  const num=(n,t)=>`<div class="row" style="margin-bottom:6px"><span class="stepn ${step>n?"done":""}">${step>n?"✓":n}</span><b>${t}</b></div>`;
  el.innerHTML=`<div class="banner"><div>Gmail, Agenda e Tarefas pela sua própria conta, <b>grátis</b>. Siga os 3 passos; cada erro mostra o que fazer.</div></div>
  <div class="grid g3">
   <div class="card">${num(1,"Criar a credencial (uma vez)")}<ol class="sm mut" style="padding-left:18px;margin:6px 0 10px">
     <li>Abra o <a href="https://console.cloud.google.com/projectcreate" target="_blank">Google Cloud</a> e crie um projeto.</li>
     <li><a href="https://console.cloud.google.com/apis/library" target="_blank">Ative</a> as APIs: <b>Gmail</b>, <b>Google Calendar</b> e <b>Google Tasks</b>.</li>
     <li>Em <a href="https://console.cloud.google.com/auth/overview" target="_blank">Tela de consentimento</a>: tipo Externo; em <b>Usuários de teste</b> adicione o seu Gmail.</li>
     <li>Em <a href="https://console.cloud.google.com/apis/credentials" target="_blank">Credenciais</a>: Criar &gt; ID do cliente OAuth &gt; <b>App para computador</b>. Baixe o JSON.</li></ol></div>
   <div class="card">${num(2,"Enviar o credentials.json")}<div class="drop" id="gdrop">${g.credentials_file?"✓ Arquivo já enviado. Solte outro para trocar.":"Solte o arquivo aqui ou clique"}<input type="file" id="gfile" accept=".json" hidden></div></div>
   <div class="card">${num(3,"Conectar")}<p class="sub sm">Abre o navegador para você autorizar. Marque todas as caixas.</p>
     <div class="col"><button class="btn pri" id="glogin" ${g.credentials_file?"":"disabled"}>${ico("link")} ${g.connected?"Reconectar":"Conectar Google"}</button>
     ${g.connected?`<button class="btn" id="gtest">${ico("check")} Testar serviços</button><button class="btn bad" id="glogout">Desconectar</button>`:""}</div></div></div>
  ${g.missing_scopes&&g.missing_scopes.length?`<div class="banner warn" style="margin-top:14px"><div>Faltam permissões (${esc(g.missing_scopes.join(", "))}). Clique em Reconectar e marque tudo.</div></div>`:""}
  <div class="card" style="margin-top:14px;display:none" id="gres"><h3>Resultado do teste</h3><div id="gout"></div></div>`;
  const up=async f=>{ if(!f)return; const txt=await f.text(); try{ await api("/api/google/credentials","POST",txt,true); toast("Credencial salva","ok"); refreshPage() }catch(e){ toast(e.message,"error",9000) } };
  const dz=$("#gdrop",el),gf=$("#gfile",el); dz.onclick=()=>gf.click(); gf.onchange=()=>up(gf.files[0]);
  dz.ondragover=e=>{e.preventDefault();dz.classList.add("hot")}; dz.ondragleave=()=>dz.classList.remove("hot"); dz.ondrop=e=>{e.preventDefault();dz.classList.remove("hot");up(e.dataTransfer.files[0])};
  $("#glogin",el).onclick=e=>act(e.currentTarget,async()=>{ toast("Abrindo o navegador… autorize lá.","info",6000); const r=await api("/api/google/login","POST"); toast(r.result,"ok"); refreshPage() });
  const gt=$("#gtest",el); if(gt)gt.onclick=e=>act(e.currentTarget,async()=>{ const r=await api("/api/google/test","POST"); $("#gres").style.display="block";
    $("#gout").innerHTML=Object.entries(r).map(([k,v])=>`<div class="row" style="padding:7px 0"><i class="dot ${v.ok?"ok":"err"}"></i><b style="width:90px">${k}</b>${v.ok?`<span class="mut">${esc(v.info||"ok")}</span>`:`<span style="color:var(--err)">${esc(v.error)}</span>`}</div>`).join("") });
  const lo=$("#glogout",el); if(lo)lo.onclick=()=>act(lo,async()=>{await api("/api/google/logout","POST");refreshPage()});
}});

/* ====================== MCP ====================== */
page("mcp",{title:"MCP",icon:"plug",async render(el){
  const d=await api("/api/mcp"); const S=d.servers||{}, ST=d.status||{}, P=d.prereq||{};
  const cats=[...new Set(Object.values(d.catalog).map(c=>c.cat))];
  const stTag=s=>({ok:'<span class="tag ok">funcionando</span>',starting:'<span class="tag warn">iniciando…</span>',error:'<span class="tag err">erro</span>',off:'<span class="tag">desligado</span>'}[s]||'<span class="tag">?</span>');
  el.innerHTML=`${!P.node?`<div class="banner warn"><div style="flex:1"><b>Node.js não encontrado.</b> A maioria dos MCPs usa o npx. <span class="mut">${esc((d.node_task||{}).msg||"")}</span></div><button class="btn" id="inode">Instalar Node.js</button></div>`:""}
   ${!P.uvx?`<div class="banner warn"><div>O <b>uvx</b> não foi encontrado. Rode o instalador de novo (marque Núcleo) ou: <span class="mono">pip install uv</span>.</div></div>`:""}
   ${!P.mcp_package?`<div class="banner err"><div>O pacote <b>mcp</b> não está instalado: <span class="mono">pip install mcp</span></div></div>`:""}
   <div class="row sp" style="margin-bottom:10px"><h3 style="margin:0">Meus servidores <span class="dim">(${Object.keys(S).length})</span></h3><button class="btn" id="mnew">${ico("plus")} Servidor personalizado</button></div>
   <div class="grid g2" style="margin-bottom:22px">${Object.keys(S).map(n=>{const s=ST[n]||{},sv=S[n];return `<div class="card"><div class="row sp"><b>${esc(n)}</b>${stTag(s.state)}</div>
      <div class="mono dim" style="margin:6px 0;word-break:break-all">${esc(sv.command)} ${esc((sv.args||[]).join(" "))}</div>
      ${s.error?`<div class="sm" style="color:var(--err);margin-bottom:8px">${esc(s.error)}</div>`:""}
      ${(s.tools||[]).length?`<details><summary>${s.tools.length} ferramenta(s)</summary><div class="sm mono dim">${s.tools.map(esc).join("<br>")}</div></details>`:""}
      <div class="row" style="margin-top:8px"><button class="btn sm" data-r="${esc(n)}">${ico("refresh")} Reiniciar</button><button class="btn sm" data-e="${esc(n)}">${ico("edit")} Editar</button>
       <label class="row sm mut" style="gap:6px;margin-left:auto">Ligado ${sw("t_"+n,sv.enabled!==false)}</label><button class="btn sm bad ico" data-d="${esc(n)}">${ico("trash")}</button></div></div>`}).join("")||`<div class="empty" style="grid-column:1/-1">Nenhum ainda. Escolha um abaixo, é só um clique.</div>`}</div>
   ${cats.map(c=>`<h3 style="margin:16px 0 10px">${c}</h3><div class="grid g3">${Object.entries(d.catalog).filter(([k,v])=>v.cat===c).map(([k,v])=>`<div class="card" style="padding:14px"><div class="row sp"><b>${k}</b>${S[k]?`<span class="tag ok">adicionado</span>`:""}</div><div class="sm mut" style="margin:5px 0 10px;min-height:36px">${esc(v.desc)}</div>
      <div class="row sp"><span class="tag">${v.command}</span>${S[k]?"":`<button class="btn sm pri" data-add="${k}">${ico("plus")} Adicionar</button>`}</div></div>`).join("")}</div>`).join("")}`;
  const ni=$("#inode",el); if(ni)ni.onclick=e=>act(e.currentTarget,async()=>{const r=await api("/api/mcp_install_node","POST");toast(r.msg,"info",8000)});
  const form=(name,sv,cat)=>{ const needs=(cat&&cat.needs)||{}; const env=sv.env||{};
    modal(`<h3 style="margin:0 0 12px">${name?esc(name):"Novo servidor MCP"}</h3><div class="col">
     <label class="f">Nome<input id="fn" value="${esc(name||"")}" ${name&&S[name]?"disabled":""} placeholder="ex. meu-servidor"></label>
     <label class="f">Comando<input id="fc" value="${esc(sv.command||"npx")}"><span class="help">npx (Node), uvx (Python) ou o caminho de um programa</span></label>
     <label class="f">Argumentos (um por linha)<textarea id="fa" rows="4">${esc((sv.args||[]).join("\n"))}</textarea>${cat&&cat.args_help?`<span class="help">${esc(cat.args_help)}</span>`:""}</label>
     <label class="f">Variáveis de ambiente (NOME=valor, uma por linha)<textarea id="fe" rows="3">${esc(Object.entries(env).map(([k,v])=>k+"="+v).join("\n"))}</textarea>${Object.keys(needs).length?`<span class="help" style="color:var(--warn)">${Object.entries(needs).map(([k,v])=>k+": "+v).join(" · ")}</span>`:""}</label>
     <label class="f">Confiança<select id="ft"><option value="ask" ${sv.trust!=="allow"?"selected":""}>Perguntar antes de cada uso (seguro)</option><option value="allow" ${sv.trust==="allow"?"selected":""}>Liberar (a Flora usa sozinha)</option></select></label></div>
     <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" onclick="closeModal()">Cancelar</button><button class="btn pri" id="fsave">Salvar e iniciar</button></div>`,
     b=>$("#fsave",b).onclick=e=>act(e.currentTarget,async()=>{ const n=$("#fn",b).value.trim(); if(!n)throw new Error("Dê um nome ao servidor.");
       const envo={}; $("#fe",b).value.split("\n").forEach(l=>{const i=l.indexOf("=");if(i>0)envo[l.slice(0,i).trim()]=l.slice(i+1).trim()});
       await api("/api/mcp/"+encodeURIComponent(n),"POST",{command:$("#fc",b).value.trim(),args:$("#fa",b).value.split("\n").map(x=>x.trim()).filter(Boolean),env:envo,trust:$("#ft",b).value,enabled:sv.enabled!==false}); closeModal(); toast("Iniciando o servidor… na 1ª vez pode demorar (baixa o pacote).","info",6000); refreshPage(); setTimeout(refreshPage,6000);setTimeout(refreshPage,16000) })) };
  $("#mnew",el).onclick=()=>form("",{command:"npx",args:["-y",""]});
  $$("[data-add]",el).forEach(b=>b.onclick=()=>{ const c=d.catalog[b.dataset.add]; const needs=c.needs||{};
    if(Object.keys(needs).length||c.args_help)form(b.dataset.add,{command:c.command,args:c.args,env:c.env,trust:c.trust},c);
    else act(b,async()=>{ await api("/api/mcp/"+b.dataset.add,"POST",{command:c.command,args:c.args,env:c.env||{},trust:c.trust||"ask"}); toast("Iniciando… na 1ª vez baixa o pacote.","info",6000); refreshPage(); setTimeout(refreshPage,7000);setTimeout(refreshPage,18000) }) });
  $$("[data-e]",el).forEach(b=>b.onclick=()=>form(b.dataset.e,S[b.dataset.e],d.catalog[b.dataset.e]));
  $$("[data-r]",el).forEach(b=>b.onclick=()=>act(b,async()=>{await api("/api/mcp/"+b.dataset.r+"/restart","POST");toast("Reiniciando…","info");setTimeout(refreshPage,5000)}));
  $$("[data-d]",el).forEach(b=>b.onclick=async()=>{ if(await confirmBox("Remover o servidor <b>"+esc(b.dataset.d)+"</b>?","Remover")){ await api("/api/mcp/"+b.dataset.d,"DELETE"); refreshPage() } });
  Object.keys(S).forEach(n=>{ const i=$("#t_"+n,el); if(i)i.onchange=()=>act(null,async()=>{await api("/api/mcp/"+n,"POST",{...S[n],enabled:i.checked});setTimeout(refreshPage,2500)}) });
  const off=onEvent(ev=>{ if(ev.type==="mcp")refreshPage() }); PAGES._cleanup=off;
}});

/* ====================== PERSONA ====================== */
page("persona",{title:"Persona",icon:"user",async render(el){
  const p=await api("/api/persona");
  el.innerHTML=`<div class="card" style="margin-bottom:14px"><h3>${ico("flower")} Estilo pronto</h3><p class="sub">Troque o jeito dela com um clique. O nome e as pessoas que ela conhece são mantidos.</p>
    <div class="grid g4">${p._presets.map(x=>`<div class="card" style="padding:12px;cursor:pointer;${p.preset===x.id?"border-color:var(--acc)":""}" data-pre="${x.id}"><b>${esc(x.label)}</b><div class="sm mut" style="margin-top:4px">${esc(x.role)}</div></div>`).join("")}</div></div>
   <div class="card" style="margin-bottom:14px"><h3>${ico("heart")} Minhas personalidades</h3><p class="sub">Crie o jeito dela abaixo em <b>Personalizar</b> e guarde com um nome. Depois é só trocar com um clique (o nome dela e as pessoas cadastradas ficam como estão).</p>
    <div class="row"><input id="cpn" placeholder="Nome da personalidade (ex.: Tsundere fofa)" style="flex:1"><button class="btn pri" id="cps">Salvar a atual como…</button></div>
    <div id="cpl" style="margin-top:10px"></div>
    <details style="margin-top:8px"><summary>Importar personalidade (JSON)</summary><textarea id="cpi" rows="4" class="mono" placeholder="Cole aqui o JSON exportado"></textarea><button class="btn sm" id="cpii" style="margin-top:6px">Importar</button></details></div>
   <div class="card"><h3>${ico("edit")} Personalizar</h3><div class="col">
    <div class="grid g2"><label class="f">Nome dela<input id="pn" value="${esc(p.name)}"></label><label class="f">Como ela chama você<input id="po" value="${esc(CFG.owner_name||"")}"></label></div>
    <label class="f">Papel<textarea id="pr" rows="2">${esc(p.role)}</textarea></label>
    <label class="f">Traços de personalidade (1 por linha)<textarea id="pt" rows="5">${esc(p.traits.join("\n"))}</textarea></label>
    <label class="f">Regras de fala (1 por linha)<textarea id="ps" rows="6">${esc(p.speech_rules.join("\n"))}</textarea><span class="help">Dica: regras como "não invente fatos" reduzem respostas estranhas.</span></label>
    <label class="f">Motivação<textarea id="pc" rows="2">${esc(p.core)}</textarea></label>
    <details><summary>Avançado: vocabulário e relações (JSON)</summary><div class="grid g2"><textarea id="pv" rows="6" class="mono">${esc(JSON.stringify(p.vocabulary||{},null,1))}</textarea><textarea id="prl" rows="6" class="mono">${esc(JSON.stringify(p.relationships||{},null,1))}</textarea></div></details>
    <div class="row"><button class="btn pri" id="psave">Salvar persona</button></div></div></div>`;
  const drawCP=async()=>{ const r=await api("/api/persona/custom"); $("#cpl",el).innerHTML=r.items.length?r.items.map(x=>`<div class="row sp" style="padding:8px 0;border-bottom:1px solid var(--line)"><div><b>${esc(x.label)}</b> ${r.current==="custom:"+x.id?'<span class="tag ok">em uso</span>':""}<div class="sm mut">${esc((x.role||"").slice(0,90))}</div></div><div class="row"><button class="btn sm pri" data-ca="${x.id}">Usar</button><button class="btn sm" data-ce="${x.id}">Exportar</button><button class="btn sm ico bad" data-cd="${x.id}">${ico("trash")}</button></div></div>`).join(""):'<div class="empty sm">Nenhuma salva ainda.</div>';
    $$("[data-ca]",el).forEach(b=>b.onclick=async()=>{ await api("/api/persona/custom/"+b.dataset.ca+"/apply","POST"); toast("Personalidade aplicada","ok"); refreshPage() });
    $$("[data-cd]",el).forEach(b=>b.onclick=async()=>{ if(await confirmBox("Excluir essa personalidade salva?","Excluir")){ await api("/api/persona/custom/"+b.dataset.cd,"DELETE"); drawCP() } });
    $$("[data-ce]",el).forEach(b=>b.onclick=async()=>{ const o=await api("/api/persona/custom/"+b.dataset.ce); $("#cpi",el).value=JSON.stringify(o,null,1); $("#cpi",el).closest("details").open=true; try{await navigator.clipboard.writeText($("#cpi",el).value);toast("Copiado","ok")}catch(e){} }) };
  drawCP();
  $("#cps",el).onclick=e=>act(e.currentTarget,async()=>{ const l=$("#cpn").value.trim(); if(!l) throw new Error("Dê um nome para a personalidade."); await api("/api/persona","PUT",{...p,name:$("#pn").value.trim()||"Flora",role:$("#pr").value,traits:$("#pt").value.split("\n").map(s=>s.trim()).filter(Boolean),speech_rules:$("#ps").value.split("\n").map(s=>s.trim()).filter(Boolean),core:$("#pc").value}); await api("/api/persona/custom","POST",{label:l}); $("#cpn").value=""; toast("Personalidade salva","ok"); drawCP() });
  $("#cpii",el).onclick=e=>act(e.currentTarget,async()=>{ let o; try{o=JSON.parse($("#cpi").value)}catch(x){throw new Error("JSON inválido.")} await api("/api/persona/custom/import","POST",o); toast("Importada","ok"); drawCP() });
  $$("[data-pre]",el).forEach(c=>c.onclick=async()=>{ if(!await confirmBox("Aplicar o estilo <b>"+esc(c.querySelector("b").textContent)+"</b>? Os traços e regras atuais serão substituídos.","Aplicar"))return; await api("/api/persona/preset/"+c.dataset.pre,"POST"); toast("Estilo aplicado","ok"); refreshPage() });
  $("#psave",el).onclick=e=>act(e.currentTarget,async()=>{ let voc,rel; try{voc=JSON.parse($("#pv").value||"{}");rel=JSON.parse($("#prl").value||"{}")}catch(x){throw new Error("O JSON avançado está inválido.")}
    const lines=id=>$(id).value.split("\n").map(s=>s.trim()).filter(Boolean);
    await api("/api/persona","PUT",{...p,name:$("#pn").value.trim()||"Flora",role:$("#pr").value,traits:lines("#pt"),speech_rules:lines("#ps"),core:$("#pc").value,vocabulary:voc,relationships:rel,preset:""});
    await saveCfg("owner_name",$("#po").value.trim()||"Mestre",null); STATE=await api("/api/state"); renderSide() },"Persona salva");
}});

/* ====================== MENTE ====================== */
page("mind",{title:"Mente",icon:"heart",async render(el){
  const m=await api("/api/mind"); const E=CFG.engines||{};
  el.innerHTML=`<div class="grid g3" style="margin-bottom:14px">
    <div class="card"><h3>${ico("heart")} Emoções <span class="tag acc" style="margin-left:auto">${faceOf(m.expression)} ${esc(m.expression)}</span></h3><div style="display:grid;place-items:center">${radar(m.emotion)}</div></div>
    <div class="card"><h3>${ico("cog")} Motores</h3>
      ${[["intent","Intenção","Separa conversa de comandos"],["emotion","Emoção","Humor que muda a resposta"],["thoughts","Pensamentos","Reflete depois de conversar"],["memory","Memória","Lembra de você entre as conversas"],["initiative","Iniciativa","Puxa assunto quando você some"],["game","Companhia de jogo","Comenta o que vê na tela jogando"]].map(([k,n,h])=>`<div class="opt" style="padding:8px 0"><div><b>${n}</b><small>${h}</small></div>${sw("e_"+k,E[k])}</div>`).join("")}</div>
    <div class="card"><h3>${ico("spark")} Memória</h3><div class="grid" style="grid-template-columns:1fr 1fr">${Object.entries(m.stats).map(([k,v])=>`<div><div class="kpi">${v}</div><div class="sm mut">${k}</div></div>`).join("")}</div>
      <button class="btn bad sm" id="wipe" style="margin-top:12px">${ico("trash")} Apagar toda a memória</button></div></div>
  <div class="grid g2"><div class="card"><h3>O que ela sabe sobre você</h3>${Object.keys(m.facts).length?Object.entries(m.facts).map(([k,v])=>`<div class="row sp" style="padding:6px 0;border-bottom:1px solid var(--line)"><div><b>${esc(k)}</b> <span class="mut">${esc(v)}</span></div><button class="btn sm ico bad" data-df="${esc(k)}">${ico("x")}</button></div>`).join(""):'<div class="empty sm">Ainda nada.</div>'}</div>
   <div class="card"><h3>Pensamentos recentes</h3>${m.thoughts.length?m.thoughts.slice().reverse().map(t=>`<div style="padding:7px 0;border-bottom:1px solid var(--line)" class="mut">“${esc(t)}”</div>`).join(""):'<div class="empty sm">Nenhum ainda.</div>'}
   ${m.summaries.length?`<h3 style="margin-top:16px">Resumos de conversas</h3>${m.summaries.map(t=>`<div class="sm mut" style="padding:6px 0">${esc(t)}</div>`).join("")}`:""}</div></div>`;
  Object.keys(E).forEach(k=>{const i=$("#e_"+k,el);if(i)i.onchange=()=>saveCfg("engines."+k,i.checked,null)});
  $$("[data-df]",el).forEach(b=>b.onclick=async()=>{await api("/api/memory/fact/"+encodeURIComponent(b.dataset.df),"DELETE");refreshPage()});
  $("#wipe",el).onclick=async()=>{ if(await confirmBox("Apagar <b>toda</b> a memória (conversas, fatos, pensamentos)? Não dá para desfazer.","Apagar")){await api("/api/memory/wipe","POST");toast("Memória apagada","ok");refreshPage()} };
}});
