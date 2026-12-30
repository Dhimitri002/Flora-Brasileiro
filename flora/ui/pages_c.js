/* Páginas: IA e Voz, Celular e Rede, Atualizações, Sistema */
"use strict";

/* ====================== IA E VOZ ====================== */
let AI_TAB="prov";
page("ai",{title:"IA e Voz",icon:"spark",short:"IA e Voz",async render(el){
  const d=await api("/api/providers"); const P=d.providers; const chain=JSON.parse(JSON.stringify(d.llm_chain||[]));
  window._KEYS=await api("/api/keys").catch(()=>({}));
  el.innerHTML=`<div class="tabs">${[["prov","Provedores"],["chain","Ordem de uso"],["voz","Voz da Flora"],["ouvir","Escuta"],["diag","Diagnóstico de voz"]].map(([k,n])=>`<button data-t="${k}" class="${AI_TAB===k?"on":""}">${n}</button>`).join("")}</div><div id="aib"></div>`;
  $$(".tabs button",el).forEach(b=>b.onclick=()=>{AI_TAB=b.dataset.t;refreshPage()});
  const body=$("#aib",el);
  if(AI_TAB==="prov")await tabProv(body,P,d);
  else if(AI_TAB==="chain")tabChain(body,P,chain);
  else if(AI_TAB==="voz")await tabVoz(body);
  else if(AI_TAB==="diag")await tabDiag(body);
  else await tabOuvir(body);
}});

async function tabProv(b,P,d){
  b.innerHTML=`<div class="banner"><div>Cole <b>pelo menos uma chave grátis</b> (Groq é a mais rápida; Gemini e NVIDIA também são ótimas). Várias chaves no mesmo campo, separadas por vírgula, fazem rodízio automático.</div><button class="btn" id="tall" style="margin-left:auto">${ico("bolt")} Testar todas</button></div>
   <div class="grid g2">${P.map(p=>`<div class="card" style="padding:15px"><div class="row sp"><b>${esc(p.name)}</b>${p.no_key?'<span class="tag ok">sem chave</span>':p.keys?`<span class="tag ok">${p.keys} chave${p.keys>1?"s":""}</span>`:'<span class="tag warn">sem chave</span>'}</div>
     <div class="sm dim" style="margin:3px 0 9px">${esc(p.note||"")} ${p.key_url?`<a href="${p.key_url}" target="_blank">pegar chave</a>`:""}</div>
     ${p.no_key||!p.env?"":`<div class="row" style="flex-wrap:nowrap"><input type="password" data-k="${p.env}" placeholder="${p.keys?"•••• trocar chave":"cole a chave"}" autocomplete="off"><button class="btn" data-sk="${p.env}">Salvar</button></div>`}
     <div class="row sp" style="margin-top:9px"><span class="sm mono dim" id="tr_${p.id}">${p.stats&&p.stats.ok?`${p.stats.ok} ok · ${p.stats.avg_ms||"—"} ms`:""}</span><button class="btn sm" data-test="${p.id}" ${!p.keys&&!p.no_key?"disabled":""}>Testar</button></div></div>`).join("")}</div>
   <div class="card" style="margin-top:14px"><h3>${ico("plug")} Provedor personalizado</h3><p class="sub">Qualquer API compatível com OpenAI (LM Studio, vLLM, outro serviço).</p>
     <div class="grid g3">${[0,1,2].map(i=>{const c=(d.custom||[])[i]||{};return `<div class="col"><b class="sm mut">Slot ${i+1}</b><input data-c="name${i}" placeholder="Nome" value="${esc(c.name||"")}"><input data-c="url${i}" placeholder="https://…/v1" value="${esc(c.url||"")}"><input data-c="model${i}" placeholder="modelo" value="${esc(c.model||"")}"></div>`}).join("")}</div>
     <div class="row" style="margin-top:10px"><button class="btn" id="csave">Salvar personalizados</button><span class="sm dim">A chave vai em CUSTOM_API_KEY_1..3 (campos "Personalizado" acima, após salvar).</span></div></div>`;
  $$("[data-sk]",b).forEach(x=>x.onclick=()=>act(x,async()=>{const i=$(`[data-k="${x.dataset.sk}"]`,b);if(!i.value.trim()){toast("Cole a chave.","warn");return}
    await api("/api/keys","PUT",{[x.dataset.sk]:i.value.trim()});toast("Chave salva","ok");refreshPage()}));
  $$("[data-test]",b).forEach(x=>x.onclick=()=>act(x,async()=>{const r=await api(`/api/providers/${x.dataset.test}/test`,"POST");const o=$("#tr_"+x.dataset.test);o.textContent=r.result;o.style.color=r.result.startsWith("ok")?"var(--ok)":"var(--err)"}));
  $("#tall",b).onclick=e=>act(e.currentTarget,async()=>{toast("Testando…","info");const r=await api("/api/providers/test_all","POST");Object.entries(r.results).forEach(([k,v])=>{const o=$("#tr_"+k);if(o){o.textContent=v;o.style.color=v.startsWith("ok")?"var(--ok)":"var(--err)"}})});
  $("#csave",b).onclick=e=>act(e.currentTarget,async()=>{const l=[0,1,2].map(i=>({name:$(`[data-c=name${i}]`).value,url:$(`[data-c=url${i}]`).value,model:$(`[data-c=model${i}]`).value})).filter(x=>x.url&&x.model);await api("/api/llm/custom","PUT",l);refreshPage()},"Salvo");
}
function tabChain(b,P,chain){
  const ids=P.map(p=>p.id);
  const draw=()=>{ b.innerHTML=`<div class="banner"><div>A Flora tenta de cima para baixo. Se um demorar mais de ${(CFG.llm||{}).hedge_ms||2200} ms, o próximo já começa em paralelo, e vale quem responder primeiro.</div></div>
   <div class="card"><div class="col" id="ch">${chain.map((s,i)=>{const p=P.find(x=>x.id===s.provider)||{};const ok=p.keys||p.no_key;return `<div class="row" style="flex-wrap:nowrap;padding:6px 0;border-bottom:1px solid var(--line)"><span class="stepn" style="${ok?"":"background:var(--dim)"}">${i+1}</span>
     <select data-p="${i}" style="width:170px">${ids.map(id=>`<option value="${id}" ${id===s.provider?"selected":""}>${esc(P.find(x=>x.id===id).name)}</option>`).join("")}</select>
     <input data-m="${i}" list="ml_${i}" value="${esc(s.model||"")}" placeholder="modelo"><datalist id="ml_${i}"></datalist>
     <button class="btn sm ico" data-ml="${i}" title="Listar modelos">${ico("search")}</button>
     <button class="btn sm ico" data-up="${i}">${ico("up")}</button><button class="btn sm ico" data-dn="${i}">${ico("dn")}</button><button class="btn sm ico bad" data-rm="${i}">${ico("x")}</button>
     ${ok?"":'<span class="tag warn">sem chave</span>'}</div>`}).join("")}</div>
    <div class="row" style="margin-top:12px"><button class="btn" id="cadd">${ico("plus")} Adicionar</button><button class="btn pri" id="csv">Salvar ordem</button></div></div>`;
   $$("[data-p]",b).forEach(s=>s.onchange=()=>{chain[+s.dataset.p].provider=s.value;chain[+s.dataset.p].model=(P.find(x=>x.id===s.value)||{}).model||"";draw()});
   $$("[data-m]",b).forEach(s=>s.oninput=()=>chain[+s.dataset.m].model=s.value);
   $$("[data-up]",b).forEach(x=>x.onclick=()=>{const i=+x.dataset.up;if(i>0){[chain[i-1],chain[i]]=[chain[i],chain[i-1]];draw()}});
   $$("[data-dn]",b).forEach(x=>x.onclick=()=>{const i=+x.dataset.dn;if(i<chain.length-1){[chain[i+1],chain[i]]=[chain[i],chain[i+1]];draw()}});
   $$("[data-rm]",b).forEach(x=>x.onclick=()=>{chain.splice(+x.dataset.rm,1);draw()});
   $$("[data-ml]",b).forEach(x=>x.onclick=()=>act(x,async()=>{const i=+x.dataset.ml;const r=await api(`/api/providers/${chain[i].provider}/models`,"POST");$("#ml_"+i).innerHTML=r.models.map(m=>`<option value="${esc(m)}">`).join("");toast(r.models.length+" modelos: clique no campo para escolher","ok")}));
   $("#cadd",b).onclick=()=>{const p=P.find(x=>!chain.some(c=>c.provider===x.id))||P[0];chain.push({provider:p.id,model:p.model});draw()};
   $("#csv",b).onclick=e=>act(e.currentTarget,()=>saveCfg("llm.chain",chain,"Ordem salva"));
  }; draw();
}
async function tabVoz(b){
  const vs=await api("/api/voice/status").catch(()=>({tts:{}})); let voices=[]; try{voices=await api("/api/voices")}catch(e){}
  const T=CFG.tts||{};
  b.innerHTML=`<div class="grid g2"><div class="card"><h3>${ico("vol")} Voz</h3><div class="col">
     <label class="f">Voz neural (Edge, grátis)<select id="tv">${voices.length?voices.map(v=>`<option value="${v.name}" ${v.name===T.voice?"selected":""}>${v.name} (${v.gender==="Female"?"fem":"masc"})</option>`).join(""):`<option value="${esc(T.voice)}">${esc(T.voice)}</option>`}</select>${voices.length?"":'<span class="help">Não consegui carregar a lista (sem internet?).</span>'}</label>
     <label class="f">Velocidade <span id="rv" class="mono"></span><input type="range" id="tr" min="-40" max="60" step="5"></label>
     <label class="f">Tom <span id="pv2" class="mono"></span><input type="range" id="tp" min="-30" max="30" step="2"></label>
     <label class="f">Volume <span id="vv" class="mono"></span><input type="range" id="tvol" min="30" max="200" step="5"></label>
     <div class="row"><button class="btn pri" id="tplay">${ico("play")} Ouvir</button><button class="btn" id="tsave">Salvar</button><button class="btn" id="tstop">${ico("stop")}</button></div></div></div>
   <div class="card"><h3>${ico("cog")} Como ela fala</h3>
     ${optRow("Falar as respostas","Desliga toda a voz se desmarcar","tts.enabled","bool")}
     ${optRow("Entonação pela emoção","Mais animada quando feliz, mais lenta quando triste","tts.emotion_prosody","bool")}
     <div class="sm" style="margin-top:12px"><b>Motores de voz</b> (tenta nesta ordem):</div>
     <label class="f" style="margin-top:8px">Motor de voz<select id="teng"><option value="auto" ${(T.engine||"auto")==="auto"?"selected":""}>Automático (tenta em ordem)</option>${(vs.tts_engines||[]).map(e=>`<option value="${e.id}" ${T.engine===e.id?"selected":""} ${e.ready?"":"disabled"}>${esc(e.name)}${e.ready?"":" (falta chave/instalação)"}</option>`).join("")}</select></label>
     ${optRow("Usar outro se esse falhar","Desmarque para ela ficar muda em vez de trocar de voz","tts.fallback","bool")}
     <div class="col" style="margin-top:8px">${(vs.tts_engines||[]).map(e=>`<div class="row sp" style="padding:5px 0;border-bottom:1px solid var(--line)"><div><b>${esc(e.name)}</b><div class="sm dim">${esc(e.desc)}</div></div><div class="row"><span class="tag ${e.ready?"ok":"err"}">${e.ready?"pronto":"faltando"}</span><button class="btn sm" data-tt="${e.id}" ${e.ready?"":"disabled"}>Testar</button></div></div>`).join("")}</div>
     <div class="sm dim" style="margin-top:6px">Chaves (ElevenLabs, OpenAI, Google TTS) entram na aba Chaves. Voz por motor: <span class="mono">tts.se_voice</span> (Camila/Vitoria/Ricardo), <span class="mono">tts.gemini_voice</span> (Kore, Puck…), <span class="mono">tts.openai_voice</span> (nova, shimmer…), <span class="mono">tts.elevenlabs_voice</span> (id), <span class="mono">tts.gcloud_voice</span>.</div>
     <div class="sm dim" style="margin-top:8px">Último motor usado: <b>${esc(vs.tts_engine||"—")}</b> ${vs.tts_error?`<br><span style="color:var(--warn)">${esc(vs.tts_error)}</span>`:""}</div></div></div>`;
  const num=s=>parseInt(String(s||"0").replace(/[^\d\-]/g,""))||0;
  const r=$("#tr",b),p=$("#tp",b),v=$("#tvol",b); r.value=num(T.rate);p.value=num(T.pitch);v.value=T.volume||100;
  const lab=()=>{$("#rv").textContent=(+r.value>=0?"+":"")+r.value+"%";$("#pv2").textContent=(+p.value>=0?"+":"")+p.value+"Hz";$("#vv").textContent=v.value+"%"}; [r,p,v].forEach(x=>x.oninput=lab); lab();
  const cur=()=>({voice:$("#tv").value,rate:(+r.value>=0?"+":"")+r.value+"%",pitch:(+p.value>=0?"+":"")+p.value+"Hz",volume:+v.value});
  $("#tplay",b).onclick=e=>act(e.currentTarget,async()=>{await api("/api/tts/test","POST",{voice:$("#tv").value,browser:!IS_LOCAL}).then(x=>{if(x.audio)playUrl(x.audio);else toast("Tocando no PC ("+x.engine+")","ok")})});
  $("#tsave",b).onclick=e=>act(e.currentTarget,()=>saveCfg("tts",cur(),"Voz salva"));
  $("#tstop",b).onclick=()=>api("/api/stop_speaking","POST");
  bindOpts(b,[["tts.enabled","bool"],["tts.emotion_prosody","bool"],["tts.fallback","bool"]]);
  $("#teng",b).onchange=()=>saveCfg("tts.engine",$("#teng",b).value,"Motor de voz salvo");
  $$("[data-tt]",b).forEach(x=>x.onclick=e=>act(e.currentTarget,async()=>{ const r=await api("/api/tts/test","POST",{engine:x.dataset.tt,browser:!IS_LOCAL}); if(r.audio)playUrl(r.audio); else toast("Tocando no PC ("+r.engine+")","ok") }));
}
async function tabOuvir(b){
  const V=CFG.voice||{}; let mics=[]; try{mics=await api("/api/mics")}catch(e){}
  const vs=await api("/api/voice/status").catch(()=>({}));
  b.innerHTML=`<div class="grid g2"><div class="card"><h3>${ico("mic")} Escuta pelo microfone ${vs.mic_running?'<span class="tag ok">ligada</span>':'<span class="tag">desligada</span>'}</h3>
    ${vs.mic_error?`<div class="banner err"><div>${esc(vs.mic_error)}</div></div>`:""}
    ${optRow("Escutar sempre","A Flora fica ouvindo o microfone do PC","voice.enabled","bool")}
    ${optRow("Só responder se me chamarem","Diga 'Flora' antes. Apelidos como Lora/Laura também valem","voice.wake_required","bool")}
    ${optRow("Janela de conversa (s)","Depois de chamada, ela ouve sem precisar do nome por este tempo","voice.conversation_window_s","num",{min:5,max:120})}
    ${optRow("Sensibilidade do microfone","Menor = capta voz mais baixa (padrão 2,6)","voice.sensitivity","num",{min:1.2,max:6,step:.2})}
    ${optRow("Pausa para considerar fim da frase (s)","","voice.silence_s","num",{min:.4,max:2,step:.1})}
    ${optRow("Me deixar interromper","Se você falar enquanto ela fala, ela para na hora (com fone funciona melhor)","voice.barge_in","bool")}
    ${optRow("Firmeza da interrupção","Maior = precisa falar mais alto que o eco dela (use 2,5+ sem fone)","voice.barge_sens","num",{min:1.2,max:5,step:.1})}
    <div class="opt"><div><b>Microfone</b><small>Se a Flora não te ouve, escolha o certo aqui</small></div><select id="micsel" style="width:220px"><option value="">Padrão do Windows</option>${mics.map(m=>`<option value="${m.id}" ${String(V.mic_device)===String(m.id)?"selected":""}>${esc(m.name.slice(0,40))}</option>`).join("")}</select></div></div>
   <div class="card"><h3>${ico("spark")} Reconhecimento (STT)</h3><p class="sub">Vários provedores (Gemini, Mistral, Cloudflare, Hugging Face, Deepgram, Groq ou local). Usa o primeiro que responder.</p>
    <div class="row" style="flex-wrap:wrap;gap:6px"><span class="sm mut">Escuta (tenta nesta ordem):</span>${(vs.stt_engines||[]).map(e=>`<span class="tag ${e.ready?"ok":"warn"}" title="${e.ready?"pronto":"falta: "+e.needs.join(", ")}">${e.id}</span>`).join("")}</div>
    <div class="col" style="margin:8px 0">${await keyField("DEEPGRAM_API_KEY","Deepgram (opcional)","Cadastro grátis com crédito inicial.","https://console.deepgram.com/signup")}</div><p class="sm dim">Sem Groq? Cadastre a chave do Gemini, Mistral, Hugging Face, Cloudflare ou Deepgram em Chaves: a Flora usa o primeiro que responder.</p>
    ${optRow("Ignorar 'alucinações'","Descarta 'Tchau.', 'Obrigado.' e legendas que o Whisper inventa no silêncio","stt.filter_hallucinations","bool")}
    ${optRow("Apelidos do nome (separe por vírgula)","Palavras que valem como chamar a Flora","voice.wake_aliases","text")}
    <div class="sm dim" style="margin-top:8px">Atalhos globais: <span class="mono">Ctrl+Alt+Espaço</span> liga/desliga a escuta, <span class="mono">Ctrl+Alt+F</span> abre a janela, <span class="mono">Ctrl+Alt+S</span> cala.</div></div></div>`;
  bindOpts(b,[["voice.enabled","bool"],["voice.wake_required","bool"],["voice.conversation_window_s","num"],["voice.sensitivity","num"],["voice.silence_s","num"],["voice.barge_in","bool"],["voice.barge_sens","num"],["stt.filter_hallucinations","bool"]]);
  bindKeys(b);
  const al=$("#o_voice_wake_aliases",b); if(al){al.value=(V.wake_aliases||[]).join(", ");al.onchange=()=>saveCfg("voice.wake_aliases",al.value.split(",").map(s=>s.trim().toLowerCase()).filter(Boolean))}
  $("#micsel",b).onchange=e=>saveCfg("voice.mic_device",e.target.value===""?null:+e.target.value,"Microfone salvo (reinicie a escuta)");
}

/* ====================== CELULAR E REDE ====================== */
page("net",{title:"Celular e Rede",icon:"phone",short:"Celular",async render(el){
  if(!IS_LOCAL){ el.innerHTML=`<div class="banner ok"><div>Você está conectado pelo celular. Para mudar essas opções, abra a Flora no PC.</div></div>`; return }
  const c=await api("/api/connect"); const first=c.ips[0];
  el.innerHTML=`<div class="grid g2"><div class="card"><h3>${ico("phone")} Usar no celular</h3>
     ${!c.lan_enabled?`<div class="banner warn"><div>O acesso pela rede está <b>desligado</b>.</div></div>`:""}
     <p class="sub">PC e celular precisam estar no <b>mesmo Wi-Fi</b>. Aponte a câmera do celular para o código:</p>
     ${first&&first.qr?`<div class="row" style="align-items:flex-start;gap:18px"><div class="qr">${first.qr}</div><div class="col" style="flex:1;min-width:200px"><div class="sm mut">Ou digite no navegador do celular:</div><div class="mono" style="word-break:break-all;color:var(--acc)" id="urlbox">${esc(first.url)}</div><button class="btn sm" id="ucopy">${ico("copy")} Copiar link</button></div></div>`:`<div class="empty">Não encontrei o IP do PC na rede. Conecte ao Wi-Fi.</div>`}
     ${c.ips.length>1?`<details style="margin-top:10px"><summary>Outros endereços (se o primeiro não abrir)</summary>${c.ips.slice(1).map(i=>`<div class="row sp sm" style="padding:5px 0"><span class="mono">${esc(i.ip)} <span class="dim">${esc(i.iface)}${i.virtual?" (virtual)":""}</span></span><button class="btn sm" data-qr="${esc(i.url)}">QR</button></div>`).join("")}</details>`:""}</div>
   <div class="card"><h3>${ico("shield")} Se não abrir no celular</h3>
     <div class="row sp" style="padding:8px 0"><div><b>1. Acesso pela rede</b><div class="sm dim">Liga o servidor para o Wi-Fi</div></div>${sw("lan",c.lan_enabled)}</div>
     <div class="row sp" style="padding:8px 0"><div><b>2. Firewall do Windows</b><div class="sm dim">${c.firewall.supported?(c.firewall.open?"Porta "+c.port+" liberada":"Porta "+c.port+" bloqueada: é o motivo mais comum"):"Não necessário"}</div></div>${c.firewall.supported?`<button class="btn ${c.firewall.open?"":"pri"}" id="fw">${c.firewall.open?"Reaplicar":"Liberar porta"}</button>`:""}</div>
     <div class="row sp" style="padding:8px 0"><div><b>3. Microfone no celular (HTTPS)</b><div class="sm dim">O navegador só libera o microfone em HTTPS. Ligando, o celular avisa "site não seguro": toque em Avançado e continue.</div></div>${sw("https",c.https)}</div>
     <div class="row sp" style="padding:8px 0"><div><b>Trocar a senha de acesso</b><div class="sm dim">Quem tinha o link antigo perde o acesso</div></div><button class="btn" id="rt">Gerar nova</button></div>
     <div class="sm" style="color:var(--warn);margin-top:6px">O celular só conversa e vê o status; chaves, MCP e permissões só mudam no PC.</div></div></div>`;
  const cp=$("#ucopy",el); if(cp)cp.onclick=()=>{navigator.clipboard.writeText(first.url);toast("Link copiado","ok")};
  $$("[data-qr]",el).forEach(b=>b.onclick=async()=>{const r=await api("/api/connect/qr","POST",{url:b.dataset.qr});modal(`<div class="qr" style="margin:auto">${r.qr}</div><p class="mono sm" style="word-break:break-all">${esc(b.dataset.qr)}</p>`)});
  $("#lan",el).onchange=e=>saveCfg("web.lan_access",e.target.checked,"Salvo: reinicie a Flora para valer").then(()=>toast("Reinicie a Flora (Sistema > Reiniciar) para aplicar","warn",6000));
  $("#https",el).onchange=e=>saveCfg("web.https",e.target.checked,null).then(()=>toast("Reinicie a Flora para aplicar o HTTPS","warn",6000));
  const fw=$("#fw",el); if(fw)fw.onclick=e=>act(e.currentTarget,async()=>{toast("Vai aparecer uma janela do Windows pedindo permissão: aceite.","info",7000);const r=await api("/api/firewall","POST",{all:false});toast(r.result,r.firewall.open?"ok":"warn",8000);refreshPage()});
  $("#rt",el).onclick=async()=>{ if(await confirmBox("Gerar nova senha? O celular precisará do novo QR.","Gerar")){await api("/api/token/renew","POST");refreshPage()} };
}});

/* ====================== ATUALIZAÇÕES ====================== */
let UPD_FILE=null;
function waitRestart(){
  modal(`<div class="empty"><div class="kpi">↻</div><p>Reiniciando a Flora…</p></div>`);
  setTimeout(async()=>{ for(let i=0;i<60;i++){ await sleep(1500); try{ const r=await fetch("/api/ping"); if(r.ok){ location.reload(); return } }catch(e){} } toast("A Flora demorou para voltar. Abra pelo atalho.","warn") },3500);
}
page("updates",{title:"Atualizações",icon:"down",async render(el){
  if(!IS_LOCAL){ el.innerHTML=`<div class="banner"><div>Atualizações só pelo PC.</div></div>`; return }
  const u=await api("/api/updates"); UPD_FILE=null;
  el.innerHTML=`<div class="banner ok"><div>Versão instalada: <b>${esc(u.version)}</b>. Solte aqui o pacote <span class="mono">flora-update-X.zip</span> que eu te mandar: ele troca só o código e <b>nunca</b> mexe nas suas conversas, memória, chaves, persona e configurações.</div></div>
   <div class="grid g2"><div class="card"><h3>${ico("down")} Aplicar atualização</h3>
     <div class="drop" id="udrop"><div style="font-size:30px">⬇</div><div id="utxt">Solte o .zip aqui ou clique para escolher</div><input type="file" id="ufile" accept=".zip" hidden></div>
     <div id="uprev" style="margin-top:14px"></div>
     ${u.inbox.length?`<div style="margin-top:14px"><div class="sm mut">Pacotes na pasta data/updates:</div>${u.inbox.map(i=>`<div class="row sp" style="padding:6px 0"><span>${esc(i.name)} <b>${esc(i.version)}</b></span><button class="btn sm" data-ib="${esc(i.file)}">Aplicar</button></div>`).join("")}</div>`:""}
     ${u.pip.running||u.pip.log.length?`<div style="margin-top:14px"><div class="sm mut">Instalando bibliotecas ${u.pip.running?"…":u.pip.ok===false?"(algumas falharam)":"(concluído)"}</div><pre class="log">${esc(u.pip.log.join("\n"))}</pre></div>`:""}</div>
   <div class="card"><h3>${ico("shield")} Backups e histórico</h3><p class="sub">Cada atualização guarda uma cópia dos arquivos antigos. Algo deu errado? Volte com um clique.</p>
     ${u.backups.length?u.backups.map(b=>`<div class="row sp" style="padding:8px 0;border-bottom:1px solid var(--line)"><div><b>${esc(b.from)} → ${esc(b.to)}</b><div class="sm dim">${new Date(b.ts*1000).toLocaleString("pt-BR")} · ${b.files} arquivos</div></div><button class="btn sm" data-rb="${esc(b.id)}">Voltar para ${esc(b.from)}</button></div>`).join(""):'<div class="empty sm">Nenhum backup ainda.</div>'}
     ${u.history.length?`<details style="margin-top:12px"><summary>Histórico (${u.history.length})</summary>${u.history.map(h=>`<div class="sm" style="padding:5px 0"><b>${esc(h.name)}</b> ${esc(h.from)} → ${esc(h.to)} <span class="dim">${new Date(h.ts*1000).toLocaleString("pt-BR")}</span></div>`).join("")}</details>`:""}</div></div>`;
  const prev=$("#uprev",el);
  const inspectFile=async f=>{ if(!f)return; UPD_FILE=f; $("#utxt").textContent=f.name; prev.innerHTML="<div class='mut sm'>Lendo o pacote…</div>";
    try{ const i=await api("/api/updates/inspect","POST",await f.arrayBuffer(),true);
      prev.innerHTML=`<div class="card" style="background:rgba(167,139,250,.08)"><div class="row sp"><b>${esc(i.name)}</b><span class="tag acc">${esc(i.current)} → ${esc(i.version)}</span></div>
        ${(i.notes||[]).length?`<ul class="sm mut" style="margin:8px 0;padding-left:18px">${i.notes.map(n=>`<li>${esc(n)}</li>`).join("")}</ul>`:""}
        <div class="sm dim">${i.files.length} arquivo(s)${i.pip.length?` · instala: ${esc(i.pip.join(", "))}`:""}${i.has_migrate?" · com migração":""}</div>
        ${i.warnings.map(w=>`<div class="sm" style="color:var(--warn);margin-top:4px">⚠ ${esc(w)}</div>`).join("")}
        <details><summary>Ver arquivos</summary><div class="mono dim sm">${i.files.map(esc).join("<br>")}</div></details>
        <button class="btn pri" id="uapply" style="margin-top:12px" ${i.blocked?"disabled":""}>${ico("check")} Aplicar atualização</button></div>`;
      $("#uapply").onclick=e=>act(e.currentTarget,async()=>{ const r=await api("/api/updates/apply","POST",await f.arrayBuffer(),true); done(r) });
    }catch(e){ prev.innerHTML=`<div class="banner err"><div>${esc(e.message)}</div></div>` } };
  const done=r=>modal(`<h3 style="margin:0 0 8px">${ico("check")} Atualizado para ${esc(r.to)}</h3><p class="mut">${r.files} arquivo(s) trocados. Backup salvo (${esc(r.backup)}).${(r.pip||[]).length?" As bibliotecas novas estão sendo instaladas em segundo plano.":""}</p><p>Reinicie a Flora para usar a versão nova.</p>
     <div class="row" style="justify-content:flex-end"><button class="btn" onclick="closeModal();refreshPage()">Depois</button><button class="btn pri" id="rs">Reiniciar agora</button></div>`,b=>$("#rs",b).onclick=async()=>{await api("/api/restart","POST");waitRestart()});
  const dz=$("#udrop",el),uf=$("#ufile",el); dz.onclick=()=>uf.click(); uf.onchange=()=>inspectFile(uf.files[0]);
  dz.ondragover=e=>{e.preventDefault();dz.classList.add("hot")}; dz.ondragleave=()=>dz.classList.remove("hot"); dz.ondrop=e=>{e.preventDefault();dz.classList.remove("hot");inspectFile(e.dataTransfer.files[0])};
  $$("[data-ib]",el).forEach(b=>b.onclick=()=>act(b,async()=>done(await api("/api/updates/apply_inbox","POST",{file:b.dataset.ib}))));
  $$("[data-rb]",el).forEach(b=>b.onclick=async()=>{ if(await confirmBox("Voltar para a versão anterior? Os arquivos de código serão restaurados (suas conversas e chaves não mudam).","Voltar")){ await act(b,async()=>{await api("/api/updates/rollback","POST",{id:b.dataset.rb});await api("/api/restart","POST");waitRestart()}) } });
  if(u.pip.running){ const t=setTimeout(refreshPage,3000); PAGES._cleanup=()=>clearTimeout(t) }
}});

/* ====================== SISTEMA ====================== */
page("settings",{title:"Sistema",icon:"cog",async render(el){
  const L=IS_LOCAL; let auto=false; if(L){try{auto=(await api("/api/autostart")).on}catch(e){}}
  el.innerHTML=`<div class="grid g2"><div class="card"><h3>Geral</h3>
     ${optRow("Seu nome","Como a Flora chama você","owner_name","text")}${optRow("Cidade","Para clima e horários","location.city","text")}
     ${optRow("Fuso horário","Ex.: America/Bahia (usado na agenda)","timezone","text")}
     ${L?`<div class="opt"><div><b>Abrir com o Windows</b><small>Fica na bandeja desde que o PC liga</small></div>${sw("auto",auto)}</div>`:""}
     ${optRow("Começar minimizada","Abre só na bandeja","ui.start_minimized","bool")}${optRow("Atalhos globais","Ctrl+Alt+F abre, Ctrl+Alt+Espaço escuta, Ctrl+Alt+S cala","ui.hotkeys","bool")}</div>
   <div class="card"><h3>Velocidade e respostas</h3>
     ${optRow("Tamanho máximo da resposta","Tokens. Menor = mais rápida","llm.max_tokens","num",{min:80,max:2000,step:20})}
     ${optRow("Resposta falada: tamanho","Tokens para voz e jogo (menor = fala mais rápido)","voice.voice_max_tokens","num",{min:60,max:400,step:10})}
     ${optRow("Disparar o próximo provedor após (ms)","Se o 1º demorar, o 2º começa em paralelo","llm.hedge_ms","num",{min:500,max:8000,step:100})}
     ${optRow("Criatividade","0 = objetiva, 1 = criativa","llm.temperature","num",{min:0,max:1.5,step:.1})}
     ${optRow("Classificador de intenção por IA","Entende pedidos que as regras não pegam (gasta 1 chamada)","intent.use_llm","bool")}
     ${optRow("Rodadas de ferramentas","Quantas ferramentas seguidas ela pode usar","tools.max_rounds","num",{min:1,max:8})}</div>
   <div class="card"><h3>Imagens e visão</h3>
     ${optRow("Gerador de imagens","Perchance é grátis e ilimitado (usa o navegador interno)","image.engine","select",[["perchance","Perchance (navegador)"],["pollinations","Pollinations"],["huggingface","HuggingFace"]])}
     ${optRow("Tamanho máx. da tela enviada à IA (px)","Menor = visão mais rápida","vision.screen_max_side","num",{min:640,max:2560,step:80})}
     ${L?`<div class="row" style="margin-top:10px"><button class="btn" id="chrom">${ico("down")} Instalar/atualizar o navegador interno</button><span class="sm dim" id="chst"></span></div>`:""}</div>
   <div class="card"><h3>Programação</h3>
     ${optRow("Permitir que a Flora rode código","Sempre pergunta antes. Tudo fica em data/workspace","code.allow_run","bool")}${optRow("Pasta de trabalho de código","Vazio = data/workspace","code.workspace","text")}</div>
   <div class="card"><h3>Companhia de jogo</h3>${optRow("Intervalo entre comentários (s)","","game.interval_s","num",{min:20,max:600,step:10})}${optRow("Falar os comentários","","game.speak","bool")}
     <h3 style="margin-top:16px">Memória</h3>${optRow("Mensagens de contexto","Quanto da conversa ela enxerga","memory.history_turns","num",{min:4,max:40})}${optRow("Pensar a cada N respostas","Gasta chamadas extras de IA","thoughts.every_n_turns","num",{min:1,max:20})}</div>
   ${L?`<div class="card"><h3>Manutenção</h3><div class="col"><div class="row"><button class="btn" id="rst">${ico("refresh")} Reiniciar a Flora</button><button class="btn" id="logs">${ico("eye")} Ver registros (logs)</button></div>
     <div class="sm dim">Dados em <span class="mono">data/</span>. Para backup completo, copie essa pasta e o arquivo <span class="mono">.env</span>.</div></div></div>`:""}</div>`;
  const O=[["owner_name","text"],["location.city","text"],["timezone","text"],["ui.start_minimized","bool"],["ui.hotkeys","bool"],["llm.max_tokens","num"],["voice.voice_max_tokens","num"],["llm.hedge_ms","num"],["llm.temperature","num"],["intent.use_llm","bool"],["tools.max_rounds","num"],["image.engine","select"],["vision.screen_max_side","num"],["code.allow_run","bool"],["code.workspace","text"],["game.interval_s","num"],["game.speak","bool"],["memory.history_turns","num"],["thoughts.every_n_turns","num"]];
  bindOpts(el,O);
  const a=$("#auto",el); if(a)a.onchange=()=>act(null,async()=>{const r=await api("/api/autostart","PUT",{on:a.checked});a.checked=r.on;toast(r.on?"Vai abrir com o Windows":"Não abre mais com o Windows","ok")});
  const ch=$("#chrom",el); if(ch)ch.onclick=()=>act(ch,async()=>{ $("#chst").textContent="Baixando… pode levar alguns minutos"; await api("/api/system/chromium","POST"); const t=setInterval(async()=>{const s=await api("/api/tasks/chromium");$("#chst")&&($("#chst").textContent=s.msg);if(!s.running)clearInterval(t)},2500) });
  const rs=$("#rst",el); if(rs)rs.onclick=async()=>{ if(await confirmBox("Reiniciar a Flora agora?","Reiniciar")){await api("/api/restart","POST");waitRestart()} };
  const lg=$("#logs",el); if(lg)lg.onclick=async()=>{ const r=await api("/api/logs"); modal(`<h3 style="margin:0 0 10px">Registros</h3><pre class="log">${esc(r.file||r.events.map(e=>e.level+": "+e.text).join("\n")||"(vazio)")}</pre><div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn" id="lcp">Copiar</button><button class="btn pri" onclick="closeModal()">Fechar</button></div>`,b=>$("#lcp",b).onclick=()=>{navigator.clipboard.writeText(r.file);toast("Copiado","ok")}) };
}});
