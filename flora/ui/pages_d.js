/* Casa inteligente: Home Assistant (que traz HomeKit, Zigbee, Tuya, Alexa…), Hue, WLED, webhooks, Wake-on-LAN */
function mapEditor(id,obj,ph){return `<textarea id="${id}" rows="3" placeholder="${ph}" style="font-family:ui-monospace,Consolas,monospace;font-size:12.5px">${esc(Object.entries(obj||{}).map(([k,v])=>`${k} = ${typeof v==="string"?v:v.url||""}`).join("\n"))}</textarea>`}
function parseMap(t){const o={};t.split("\n").forEach(l=>{const i=l.indexOf("=");if(i>0){const k=l.slice(0,i).trim(),v=l.slice(i+1).trim();if(k&&v)o[k]=v}});return o}

page("casa",{title:"Casa inteligente",icon:"home",async render(el){
  const h=await api("/api/home"); const H=h.cfg||{}; const ha=h.ha||{};
  const st=ha.ok?`<span class="tag ok">conectado · ${esc(ha.name||"")} · ${ha.entities} itens</span>`:`<span class="tag ${h.keys.HASS_TOKEN?"err":""}">${esc(h.keys.HASS_TOKEN?(ha.error||"sem conexão"):"não configurado")}</span>`;
  el.innerHTML=`
  <div class="banner info"><div><b>E o HomeKit?</b> O Windows não consegue falar direto com acessórios HomeKit. O jeito que funciona é o <b>Home Assistant</b> (grátis): ele importa seus acessórios HomeKit (integração “HomeKit Device”) e também Zigbee, Tuya, Alexa, Google Home, TVs e mais. A Flora controla tudo isso por ele. Sem Home Assistant, ainda dá para usar Hue, WLED, tomadas Shelly/Tasmota, webhooks e Wake-on-LAN (abaixo).</div></div>
  <div class="grid g2" style="margin-top:14px">
   <div class="card"><h3>${ico("home")} Home Assistant ${st}</h3><p class="sub">Perfil → Segurança → “Tokens de acesso de longa duração”. Dica: o endereço costuma ser http://IP-do-seu-servidor:8123.</p>
     <div class="col"><label class="f">Endereço<input id="haurl" value="${esc(H.ha_url||"")}"></label>${await keyField("HASS_TOKEN","Token de acesso","Fica só no seu PC (.env).")}
     <div class="row"><button class="btn pri" id="hasave">Salvar e testar</button></div></div></div>
   <div class="card"><h3>${ico("spark")} Fale assim</h3><div class="col sm mut"><div>“Flora, <b>liga a luz da sala</b>”</div><div>“<b>deixa a luz do quarto na cor azul</b>”</div><div>“<b>coloca a luz da sala em 40%</b>”</div><div>“<b>ativa a cena cinema</b>”</div><div>“<b>desliga a tv</b>” · “<b>temperatura de casa</b>”</div><div class="dim">Fechaduras, portões e alarmes sempre pedem a sua confirmação.</div></div></div>
  </div>
  <div class="card" style="margin:14px 0"><div class="row sp"><h3 style="margin:0">Dispositivos</h3><input id="hq" placeholder="filtrar…" style="width:200px"></div><div id="hdev" class="grid g3" style="margin-top:12px"><div class="empty sm">${ha.ok?"carregando…":"Conecte o Home Assistant para ver seus dispositivos."}</div></div></div>
  <div class="grid g2">
   <div class="card"><h3>Philips Hue (sem Home Assistant)</h3><p class="sub">Informe o IP da bridge, aperte o botão físico dela e clique em parear.</p><div class="row"><input id="hue" placeholder="192.168.0.x" value="${esc(H.hue_bridge||"")}" style="flex:1"><button class="btn" id="huep">Parear Hue ${h.keys.HUE_APP_KEY?"✓":""}</button></div></div>
   <div class="card"><h3>WLED (fita de LED)</h3><p class="sub">uma por linha: <span class="mono">nome = IP</span></p>${mapEditor("wled",H.wled,"fita = 192.168.0.50")}</div>
   <div class="card"><h3>Webhooks (IFTTT, Alexa, n8n…)</h3><p class="sub"><span class="mono">nome = https://…</span> (use {value} se quiser passar um valor)</p>${mapEditor("hooks",H.webhooks,"cafe = https://maker.ifttt.com/trigger/cafe/with/key/XXXX")}</div>
   <div class="card"><h3>Wake-on-LAN</h3><p class="sub"><span class="mono">nome = MAC</span> para ligar PCs e TVs pela rede</p>${mapEditor("macs",H.macs,"pc = AA:BB:CC:DD:EE:FF")}</div>
   <div class="card"><h3>Apelidos de dispositivos</h3><p class="sub"><span class="mono">apelido = entidade</span> (ex.: luz do quarto = light.quarto_hue)</p>${mapEditor("alias",H.aliases,"luz do quarto = light.quarto")}</div>
   <div class="card"><h3>MQTT</h3><div class="col"><label class="f">Servidor<input id="mqh" value="${esc(H.mqtt?.host||"")}" placeholder="192.168.0.10"></label><label class="f">Usuário<input id="mqu" value="${esc(H.mqtt?.user||"")}"></label>${await keyField("MQTT_PASSWORD","Senha do MQTT","")}</div></div>
  </div>
  <div class="row" style="margin-top:14px"><button class="btn pri" id="hsave">${ico("play")} Salvar atalhos</button></div>`;
  bindKeys(el,refreshPage);
  $("#hasave").onclick=e=>act(e.currentTarget,async()=>{await saveCfg("home.ha_url",$("#haurl").value.trim(),"");refreshPage()},"Testando…");
  $("#hsave").onclick=e=>act(e.currentTarget,async()=>{await api("/api/config","PUT",{home:{wled:parseMap($("#wled").value),webhooks:Object.fromEntries(Object.entries(parseMap($("#hooks").value)).map(([k,v])=>[k,{url:v,method:"POST"}])),macs:parseMap($("#macs").value),aliases:parseMap($("#alias").value),mqtt:{host:$("#mqh").value.trim(),port:1883,user:$("#mqu").value.trim()}}});CFG=await api("/api/config");toast("Atalhos salvos","ok")});
  $("#huep").onclick=e=>act(e.currentTarget,async()=>{const r=await api("/api/home/hue_pair","POST",{bridge:$("#hue").value});toast(r.result,"ok");refreshPage()});
  if(!ha.ok)return;
  let devs=[]; try{devs=await api("/api/home/devices")}catch(e){$("#hdev").innerHTML=`<div class="banner err"><div>${esc(e.message)}</div></div>`;return}
  const draw=()=>{const q=$("#hq").value.toLowerCase(); const list=devs.filter(d=>!q||d.name.toLowerCase().includes(q)||d.domain.includes(q));
    $("#hdev").innerHTML=list.map(d=>{const ctl=["light","switch","fan","media_player","cover"].includes(d.domain)?`<button class="btn sm" data-d="${esc(d.name)}" data-a="alternar">${d.state==="on"||d.state==="open"||d.state==="playing"?"Desligar":"Ligar"}</button>`:["scene","script"].includes(d.domain)?`<button class="btn sm" data-d="${esc(d.name)}" data-a="ligar">Ativar</button>`:`<span class="mono dim">${esc(d.state)} ${esc(d.unit)}</span>`;
      return `<div class="row sp card" style="padding:10px 12px"><div><b>${esc(d.name)}</b><div class="dim sm">${d.domain} · ${esc(d.state)}</div></div>${ctl}</div>`}).join("")||'<div class="empty sm">Nada encontrado.</div>';
    $$("#hdev [data-d]").forEach(b=>b.onclick=()=>act(b,async()=>{const r=await api("/api/home/control","POST",{device:b.dataset.d,action:b.dataset.a});toast(r.result,"ok");devs=await api("/api/home/devices");draw()}))};
  $("#hq").oninput=draw; draw();
}});
