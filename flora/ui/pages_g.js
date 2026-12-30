/* Flora UI - Modelo VTuber (VTube Studio) e Palco */
"use strict";
Object.assign(IC,{
 sliders:'<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
 body:'<circle cx="12" cy="7" r="3.5"/><path d="M5 21c0-4 3-7 7-7s7 3 7 7"/><path d="M17 4l1.5-1.5M7 4L5.5 2.5"/>',
 stage:'<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4M7 9l2 2 3-3 4 4"/>'});

page("vtuber",{title:"Modelo VTuber",icon:"body",async render(el){
  if(!IS_LOCAL){ el.innerHTML=`<div class="banner"><div>Esta página só funciona no PC.</div></div>`; return }
  const v=await api("/api/vtuber"); const C=(CFG.vtuber||{}); const on=v.enabled;
  const hk=(v.hotkeys||[]).map(h=>h.name);
  const corners=[["cima esquerda","↖"],["cima","↑"],["cima direita","↗"],["esquerda meio","←"],["centro meio","●"],["direita meio","→"],["baixo esquerda","↙"],["baixo","↓"],["baixo direita","↘"]];
  el.innerHTML=`<div class="banner ${v.authed?"ok":on?"warn":""}"><div><b>${v.authed?"Conectada":"Desconectada"}</b> — ${esc(v.status||"desligado")}${v.error?`<br><span class="sm">${esc(v.error)}</span>`:""}</div>
   <div class="row"><button class="btn ${on?"":"pri"}" id="vpow">${on?"Desligar":"Ligar corpo VTuber"}</button><button class="btn" id="vlaunch">Abrir VTube Studio</button><button class="btn" id="vref">Atualizar lista</button></div></div>
  <div class="card"><h3>${ico("spark")} Como ligar (1 minuto)</h3><ol class="sm mut" style="margin:6px 0 0 18px;line-height:1.7">
   <li>Abra o <b>VTube Studio</b> e carregue seu modelo.</li><li>Nas configurações dele (engrenagem), ligue <b>Start API</b> (porta 8001).</li>
   <li>Aqui, clique em <b>Ligar corpo VTuber</b> e, na janela do VTube Studio, clique em <b>Permitir</b> (só na primeira vez).</li>
   <li>Para ficar solta no canto da tela: no VTube Studio ligue <b>Transparent background</b> e <b>Always on top</b>; aí use os botões de posição abaixo.</li></ol></div>
  <div class="grid g2">
   <div class="card"><h3>${ico("user")} Modelo</h3>${v.model&&v.model.modelName?`<p class="sub">Atual: <b>${esc(v.model.modelName)}</b></p>`:`<p class="sub">Nenhum modelo informado.</p>`}
     <select id="vmodel" style="width:100%"><option value="">— trocar de modelo —</option>${(v.models||[]).map(m=>`<option value="${esc(m.modelID)}">${esc(m.modelName)}</option>`).join("")}</select>
     <div class="row" style="margin-top:10px"><button class="btn" id="vload" ${v.authed?"":"disabled"}>Carregar</button></div></div>
   <div class="card"><h3>${ico("more")} Posição na tela</h3><div class="grid" style="grid-template-columns:repeat(3,48px);gap:6px;margin-bottom:10px">${corners.map(([c,i])=>`<button class="btn" data-corner="${c}" title="${c}" style="padding:10px 0;justify-content:center">${i}</button>`).join("")}</div>
     <div class="row"><label class="sm mut">Largura <input id="vw" type="number" value="${C.win_w||420}" style="width:84px"></label><label class="sm mut">Altura <input id="vh" type="number" value="${C.win_h||640}" style="width:84px"></label></div>
     <p class="sm dim" style="margin-top:6px">Move a janela do VTube Studio (Windows). Marque "sempre por cima" nas opções ao lado.</p></div></div>
  <div class="grid g2">
   <div class="card"><h3>${ico("heart")} Expressões (emoção → hotkey do modelo)</h3>
     ${(v.slots||[]).map(s=>`<div class="row sp" style="padding:5px 0"><span style="min-width:80px">${esc(s.label)}</span>
       <select data-slot="${s.id}" style="flex:1"><option value="">— nenhuma (usa pose automática) —</option>${hk.map(n=>`<option ${v.mapping[s.id]===n?"selected":""}>${esc(n)}</option>`).join("")}</select>
       <button class="btn sm" data-texp="${s.id}">Testar</button></div>`).join("")}
     <p class="sm dim" style="margin-top:6px">A Flora troca sozinha conforme o humor (feliz, raiva, amor, triste...). Crie as expressões no VTube Studio e escolha aqui.</p></div>
   <div class="card"><h3>${ico("sliders")} Movimento e boca</h3>
     <div class="opt"><div><b>Respirar e balançar</b><small>Movimento suave quando parada</small></div><span class="sw"><input type="checkbox" id="vidle" ${C.idle!==false?"checked":""}><i></i></span></div>
     <div class="opt"><div><b>Piscar</b><small>Pisca sozinha</small></div><span class="sw"><input type="checkbox" id="vblink" ${C.blink!==false?"checked":""}><i></i></span></div>
     <div class="opt"><div><b>Gestos ao falar</b><small>Acena, nega, inclina a cabeça, ri...</small></div><span class="sw"><input type="checkbox" id="vgest" ${C.auto_gestures!==false?"checked":""}><i></i></span></div>
     <div class="opt"><div><b>Sempre por cima</b><small>Janela do VTube Studio acima dos jogos</small></div><span class="sw"><input type="checkbox" id="vtop" ${C.topmost!==false?"checked":""}><i></i></span></div>
     <label class="f" style="margin-top:8px">Abertura da boca: <b id="vgv">${(C.mouth_gain||1.25)}</b><input type="range" id="vgain" min="0.5" max="2.5" step="0.05" value="${C.mouth_gain||1.25}"></label>
     <label class="f">Atraso da boca (ms) <input type="number" id="vlag" value="${C.lipsync_offset_ms??90}" style="width:100px"></label>
     <div class="row" style="margin-top:10px"><input id="vsay" placeholder="Digite algo para ela falar..." style="flex:1"><button class="btn pri" id="vtalk">Testar fala</button></div></div></div>
  <div class="card"><h3>${ico("spark")} Animações</h3><div id="vanims" class="row" style="flex-wrap:wrap;gap:8px">${(v.anims||[]).map(a=>`<button class="btn sm" data-anim="${esc(a.name)}" title="${a.kind}">${a.kind==="sua"?"★ ":a.kind==="hotkey"?"⌨ ":""}${esc(a.name)}</button>`).join("")||'<span class="sm dim">Conecte para ver as hotkeys do modelo.</span>'}</div>
   <details style="margin-top:14px"><summary class="sm"><b>Criar minha animação</b></summary>
    <p class="sm mut" style="margin:8px 0">Cada passo é <code>[segundo, {parâmetro: valor}]</code>; a Flora suaviza entre eles. Parâmetros comuns: FaceAngleX/Y/Z (graus), MouthOpen, MouthSmile, EyeOpenLeft/Right, Brows, EyeRightX/EyeLeftX. Dica: pode também ligar uma hotkey do modelo (animação .motion3 que você colocou no VTube Studio).</p>
    <div class="row"><input id="an_name" placeholder="Nome (ex.: giro)" style="width:180px"><select id="an_hk" style="flex:1"><option value="">hotkey do modelo (opcional)</option>${hk.map(n=>`<option>${esc(n)}</option>`).join("")}</select><label class="sm mut">repetir <input id="an_loop" type="number" value="1" min="1" max="20" style="width:60px"></label></div>
    <textarea id="an_steps" rows="5" style="width:100%;font-family:monospace;margin-top:8px">[[0,{"FaceAngleZ":0}],[0.5,{"FaceAngleZ":18,"MouthSmile":1}],[1,{"FaceAngleZ":-18}],[1.5,{"FaceAngleZ":0}]]</textarea>
    <div class="row" style="margin-top:8px"><button class="btn pri" id="an_save">Salvar animação</button><button class="btn" id="an_del">Apagar a selecionada</button><span class="sm dim" id="an_sel"></span></div></details></div>`;
  const P=(p,b)=>api(p,"POST",b);
  $("#vpow",el).onclick=e=>act(e.currentTarget,async()=>{await P("/api/vtuber/power",{on:!on}); await sleep(1200); refreshPage()});
  $("#vlaunch",el).onclick=e=>act(e.currentTarget,async()=>{const r=await P("/api/vtuber/launch"); toast(r.msg,"ok")});
  $("#vref",el).onclick=e=>act(e.currentTarget,async()=>{await P("/api/vtuber/refresh"); refreshPage()});
  $("#vload",el).onclick=e=>{const id=$("#vmodel",el).value; if(id)act(e.currentTarget,async()=>{await P("/api/vtuber/model",{id}); refreshPage()},"Modelo carregado.")};
  $$("[data-corner]",el).forEach(b=>b.onclick=()=>act(b,async()=>{const r=await P("/api/vtuber/place",{corner:b.dataset.corner,w:+$("#vw",el).value,h:+$("#vh",el).value}); toast(r.msg,"ok")}));
  $$("[data-slot]",el).forEach(s=>s.onchange=async()=>{await P("/api/vtuber/map",{slot:s.dataset.slot,hotkey:s.value}); toast("Salvo","ok")});
  $$("[data-texp]",el).forEach(b=>b.onclick=()=>act(b,async()=>{const r=await P("/api/vtuber/test",{expression:b.dataset.texp}); toast(r.msg,r.ok?"ok":"error")}));
  let sel="";
  $$("[data-anim]",el).forEach(b=>b.onclick=()=>act(b,async()=>{ sel=b.dataset.anim; $("#an_sel",el).textContent="selecionada: "+sel;
    const r=await P("/api/vtuber/test",{animate:sel}); toast(r.msg,r.ok?"ok":"error");
    const u=await api("/api/vtuber/anim/"+encodeURIComponent(sel)); if(u&&u.steps){ $("#an_name",el).value=sel; $("#an_steps",el).value=JSON.stringify(u.steps); $("#an_loop",el).value=u.loop||1 } }));
  const cfgSave=async o=>{ await P("/api/vtuber/config",o) };
  [["vidle","idle"],["vblink","blink"],["vgest","auto_gestures"],["vtop","topmost"]].forEach(([id,k])=>{$("#"+id,el).onchange=e=>cfgSave({[k]:e.target.checked})});
  $("#vgain",el).oninput=e=>$("#vgv",el).textContent=e.target.value; $("#vgain",el).onchange=e=>cfgSave({mouth_gain:+e.target.value});
  $("#vlag",el).onchange=e=>cfgSave({lipsync_offset_ms:+e.target.value});
  $("#vtalk",el).onclick=e=>act(e.currentTarget,async()=>{const t=$("#vsay",el).value.trim()||"Oi! Estou testando a minha boca e meu corpo novo."; const r=await P("/api/vtuber/test",{speak:t}); toast(r.msg,r.ok?"ok":"error")});
  $("#an_save",el).onclick=e=>act(e.currentTarget,async()=>{ let steps=[]; try{steps=JSON.parse($("#an_steps",el).value)}catch(x){throw new Error("Os passos precisam ser JSON válido.")}
    await api("/api/vtuber/anim","PUT",{name:$("#an_name",el).value,steps,hotkey:$("#an_hk",el).value,loop:+$("#an_loop",el).value}); refreshPage()},"Animação salva.");
  $("#an_del",el).onclick=async e=>{ if(!sel){toast("Clique numa animação sua (★) primeiro.","warn");return} if(await confirmBox("Apagar a animação '"+esc(sel)+"'?","Apagar"))act(e.currentTarget,async()=>{await api("/api/vtuber/anim/"+encodeURIComponent(sel),"DELETE"); refreshPage()},"Apagada.") };
}});

/* ====================== PALCO ====================== */
page("stage",{title:"Palco (lives)",icon:"stage",async render(el){
  if(!IS_LOCAL){ el.innerHTML=`<div class="banner"><div>O palco é configurado no PC.</div></div>`; return }
  const d=await api("/api/stage"); const S=d.cfg||{};
  const sel=(id,opts,val)=>`<select id="${id}">${opts.map(([v,l])=>`<option value="${v}" ${v===val?"selected":""}>${l}</option>`).join("")}</select>`;
  const full=location.origin+new URL(d.url).pathname+new URL(d.url).search;
  el.innerHTML=`<div class="banner"><div><b>Palco da Flora</b> — um cenário para lives com comentários, legendas e o seu espírito. Coloque o endereço abaixo como <b>Fonte de Navegador</b> no OBS (1920x1080). O corpo dela vem do VTube Studio (Captura de Janela ou Spout) por cima.</div></div>
  <div class="card"><h3>${ico("link")} Endereço do palco</h3><div class="row"><input id="surl" readonly value="${esc(full)}" style="flex:1"><button class="btn" id="scopy">Copiar</button><button class="btn pri" id="sopen">Abrir</button></div>
   <p class="sm dim" style="margin-top:6px">Só quem tem este link vê o palco. <a href="#" id="sreset">Gerar link novo</a></p></div>
  <div class="grid g2">
   <div class="card"><h3>${ico("spark")} Aparência</h3>
    <label class="f">Cenário ${sel("s_scene",[["quarto_rosa","Quarto rosa"],["floresta_pixel","Floresta pixel"],["montanhas","Montanhas (mono)"],["espaco","Espaço estrelado"],["cafe_noite","Café na chuva"],["aqua","Aqua vidro"]],S.scene)}</label>
    <label class="f">Balões do chat ${sel("s_style",[["fofo","Fofo (rosa)"],["pergaminho","Pergaminho"],["pixel","Pixel"],["vidro","Vidro"]],S.chat_style)}</label>
    <label class="f">Chat fica à ${sel("s_side",[["esquerda","esquerda"],["direita","direita"]],S.chat_side)}</label>
    <label class="f">Título da live <input id="s_title" value="${esc(S.title||"")}"></label>
    <div class="opt"><div><b>Legendas</b><small>Mostra o que ela e você falam</small></div><span class="sw"><input type="checkbox" id="s_caps" ${S.captions!==false?"checked":""}><i></i></span></div>
    <div class="opt"><div><b>Mostrar chat</b></div><span class="sw"><input type="checkbox" id="s_chat" ${S.show_chat!==false?"checked":""}><i></i></span></div>
    <div class="opt"><div><b>Neko de pontos no lugar dela</b><small>Só aparece se o VTube Studio não estiver ligado</small></div><span class="sw"><input type="checkbox" id="s_orb" ${S.show_orb!==false?"checked":""}><i></i></span></div>
    <div class="opt"><div><b>Fundo transparente</b><small>Para pôr o seu próprio cenário/VTube Studio por baixo</small></div><span class="sw"><input type="checkbox" id="s_tr" ${S.transparent?"checked":""}><i></i></span></div></div>
   <div class="card"><h3>${ico("heart")} Seu espírito no cenário</h3><p class="sub">Você aparece como um bichinho/espírito que pula quando você fala e se anima quando você joga.</p>
    <label class="f">Forma ${sel("s_spirit",[["lobo","Lobo"],["alma","Alma"],["estrela","Estrela"],["neko","Neko"]],S.spirit)}</label>
    <label class="f">Nome embaixo <input id="s_sname" value="${esc(S.spirit_name||"")}"></label>
    <label class="f">Cor <input type="color" id="s_scol" value="${S.spirit_color||"#9bdcff"}" style="width:80px;padding:2px"></label>
    <h3 style="margin-top:16px">${ico("chat")} Quando a Flora responde o chat</h3>
    <label class="f">Modo ${sel("s_rmode",[["mencoes","Só quando falam o nome dela ou perguntam"],["todos","Escolhe um comentário de vez em quando"],["desligado","Não responde (só mostra)"]],S.reply_mode)}</label>
    <label class="f">Intervalo mínimo (s) <input id="s_rint" type="number" min="4" max="120" value="${S.reply_every_s||9}" style="width:90px"></label>
    <p class="sm dim">No chat ela só conversa: nunca mexe no seu PC por pedido de espectador.</p></div></div>
  <div class="grid g2">
   <div class="card"><h3>${ico("link")} Conectar o chat</h3>
    <label class="f">Twitch (canal) <div class="row"><input id="c_tw" value="${esc(S.twitch_channel||"")}" placeholder="meucanal" style="flex:1"><button class="btn" id="c_twb">${d.status.twitch.startsWith("ouvindo")?"Reconectar":"Conectar"}</button></div></label>
    <div class="sm"><span class="tag ${d.status.twitch.startsWith("ouvindo")?"ok":"warn"}">${esc(d.status.twitch)}</span> <span class="dim">${esc(d.error.twitch||"")}</span></div>
    <label class="f" style="margin-top:12px">YouTube (link ou ID da live) <div class="row"><input id="c_yt" value="${esc(S.youtube_video||"")}" placeholder="https://youtube.com/watch?v=..." style="flex:1"><button class="btn" id="c_ytb">Conectar</button></div></label>
    <div class="sm"><span class="tag ${d.status.youtube.startsWith("ouvindo")?"ok":"warn"}">${esc(d.status.youtube)}</span> <span class="dim">${esc(d.error.youtube||"")}</span></div>
    <p class="sm dim" style="margin-top:8px">Leitura anônima, sem senha. YouTube precisa do pacote <span class="mono">pytchat</span>.</p></div>
   <div class="card"><h3>${ico("play")} Testar</h3><div class="row"><input id="t_user" value="Visitante" style="width:130px"><input id="t_text" placeholder="Flora, qual seu jogo favorito?" style="flex:1"></div>
    <div class="row" style="margin-top:8px"><button class="btn" id="t_send">Só mostrar</button><button class="btn pri" id="t_reply">Mostrar e ela responde</button></div>
    <div id="feed" style="margin-top:12px;max-height:180px;overflow:auto" class="sm">${(d.comments||[]).slice().reverse().map(c=>`<div><b>${esc(c.user)}</b> <span class="dim">${esc(c.platform)}</span> ${esc(c.text)}</div>`).join("")||'<span class="dim">Sem comentários ainda.</span>'}</div></div></div>
  <div class="card"><h3>Prévia</h3><iframe id="sprev" src="${esc(d.url)}" style="width:100%;aspect-ratio:16/9;border:0;border-radius:14px;background:#000"></iframe></div>`;
  $("#scopy",el).onclick=async()=>{try{await navigator.clipboard.writeText($("#surl",el).value);toast("Link copiado","ok")}catch(e){$("#surl",el).select()}};
  $("#sopen",el).onclick=()=>window.open(d.url,"_blank");
  $("#sreset",el).onclick=async e=>{e.preventDefault(); if(await confirmBox("Gerar link novo? O link antigo (no OBS) para de funcionar.","Gerar"))act(e.target,async()=>{await api("/api/stage/token/reset","POST");refreshPage()})};
  const sv=(path,v)=>saveCfg(path,v,"");
  [["s_scene","stage.scene"],["s_style","stage.chat_style"],["s_side","stage.chat_side"],["s_spirit","stage.spirit"],["s_rmode","stage.reply_mode"]].forEach(([i,p])=>$("#"+i,el).onchange=e=>sv(p,e.target.value));
  [["s_title","stage.title"],["s_sname","stage.spirit_name"],["s_scol","stage.spirit_color"]].forEach(([i,p])=>$("#"+i,el).onchange=e=>sv(p,e.target.value));
  $("#s_rint",el).onchange=e=>sv("stage.reply_every_s",+e.target.value);
  [["s_caps","stage.captions"],["s_chat","stage.show_chat"],["s_orb","stage.show_orb"],["s_tr","stage.transparent"]].forEach(([i,p])=>$("#"+i,el).onchange=e=>sv(p,e.target.checked));
  $("#c_twb",el).onclick=e=>act(e.currentTarget,async()=>{await api("/api/stage/connect","POST",{twitch:$("#c_tw",el).value});refreshPage()});
  $("#c_ytb",el).onclick=e=>act(e.currentTarget,async()=>{await api("/api/stage/connect","POST",{youtube:$("#c_yt",el).value});refreshPage()});
  const send=r=>async e=>act(e.currentTarget,async()=>{await api("/api/stage/comment","POST",{user:$("#t_user",el).value,text:$("#t_text",el).value,reply:r});$("#t_text",el).value=""});
  $("#t_send",el).onclick=send(false); $("#t_reply",el).onclick=send(true);
}});
