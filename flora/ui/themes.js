/* v1.6: muitos temas novos, 5 layouts, fonte, cantos e fundos animados. Carregado por último. */
(function(){
const hex2=h=>{h=h.replace("#","");if(h.length===3)h=h.split("").map(c=>c+c).join("");return[parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)]};
const toHex=a=>"#"+a.map(v=>Math.max(0,Math.min(255,Math.round(v))).toString(16).padStart(2,"0")).join("");
const mixc=(a,b,t)=>{const x=hex2(a),y=hex2(b);return toHex(x.map((v,i)=>v+(y[i]-v)*t))};
const rgb=h=>hex2(h).join(",");

/* id, nome, destaque, destaque2, fundo, fundo2, modo (d escuro / l claro), extras */
const NEW=[
 ["sakura","Sakura noturna","#ff8fc7","#c9a0ff","#150d16","#201225","d"],
 ["quarto-rosa","Quarto rosa","#ff6fae","#ffa3cf","#ffe9f3","#fff7fb","l"],
 ["menta","Menta","#12b886","#38d9a9","#e6faf3","#f6fffb","l"],
 ["pessego","Pêssego","#ff8a5c","#ffb36b","#fff1e8","#fffaf6","l"],
 ["lavanda","Lavanda","#8f6df0","#c28bff","#f0eaff","#faf7ff","l"],
 ["ceu","Céu de verão","#3b9cff","#52d1ff","#e8f3ff","#f8fbff","l"],
 ["aqua-vidro","Aqua vidro","#5eead4","#67e8f9","#05181b","#0a2a2e","d",{fx:"aurora"}],
 ["floresta-pixel","Floresta pixel","#7ed957","#ffd23f","#0f1a12","#16261a","d",{radius:"0",font:"mono",fx:"grade"}],
 ["montanhas","Montanhas","#9db4c8","#d6e2ee","#0e1217","#161d25","d"],
 ["ciberpunk","Ciberpunk","#ff2bd6","#19f1ff","#0a0412","#150a22","d",{fx:"grade"}],
 ["synthwave","Synthwave","#ff7e5f","#b46bff","#120a24","#1f1038","d",{fx:"gradiente"}],
 ["vulcao","Vulcão","#ff5a36","#ffb02e","#150907","#241009","d"],
 ["ouro","Preto e ouro","#e8c15a","#fff0b8","#0b0a07","#17140c","d"],
 ["esmeralda","Esmeralda","#2ee59d","#00bfa6","#04120d","#08201a","d"],
 ["cafe","Café","#d9a066","#f0c987","#14100c","#201912","d",{font:"serifa"}],
 ["nevoa","Névoa","#8aa4c8","#b7c7e0","#12151a","#1b2027","d"],
 ["galaxia","Galáxia","#9b7bff","#58c8ff","#05040d","#0d0a1f","d",{fx:"estrelas"}],
 ["matcha","Matcha","#9fcf66","#d4e79e","#10150c","#1a2214","d"],
 ["tulipa","Tulipa","#e8334f","#ff7a8a","#fff0f1","#fffafa","l"],
 ["halloween","Halloween","#ff8a1f","#9b4dff","#0d0612","#1a0b22","d"],
 ["gato-preto","Gato preto","#ff9ac8","#b28cff","#08070b","#121019","d",{fx:"pontos"}],
 ["algodao-doce","Algodão-doce","#ff8fd8","#8fd3ff","#fdeefb","#fff8fe","l",{font:"redonda",radius:"24"}],
 ["noite-azul","Noite azul","#4f8cff","#7cc0ff","#060b18","#0c1630","d"],
 ["terminal","Terminal verde","#39ff7a","#b6ff00","#020a04","#06140a","d",{radius:"2",font:"mono"}],
];
const css=[], THEME_X={};
NEW.forEach(([id,name,a,b,bg,bg2,mode,x])=>{
  const light=mode==="l";
  const v=light?
   `color-scheme:light;--bg:${bg};--bg2:${bg2};--panel:rgba(255,255,255,.78);--panel2:${mixc(bg,a,.1)};--line:${mixc(bg,"#1b1830",.14)};--text:${mixc("#1b1830",a,.12)};--mut:${mixc("#57547a",a,.1)};--dim:${mixc("#8a87a8",a,.1)};--acc:${a};--acc2:${b};--grad:linear-gradient(135deg,${a},${b});--glow1:${rgb(a)};--glow2:${rgb(b)};--accrgb:${rgb(a)};--ok:#16a34a;--warn:#b45309;--err:#e11d48;--info:#2563eb;--surface:#ffffff;--toast:#ffffff;--sidebg:rgba(255,255,255,.72);--topbg:${"rgba("+rgb(mixc(bg,"#ffffff",.5))+",.78)"};--inbg:rgba(255,255,255,.92);--hover:rgba(20,16,60,.09);--seg:rgba(20,16,60,.06);--tabbg:rgba(255,255,255,.95);--onacc:#fff`
  :`--bg:${bg};--bg2:${bg2};--acc:${a};--acc2:${b};--grad:linear-gradient(135deg,${a},${b});--glow1:${rgb(a)};--glow2:${rgb(b)};--accrgb:${rgb(a)};--surface:${mixc(bg2,"#ffffff",.04)};--toast:${mixc(bg2,"#ffffff",.06)};--sidebg:${"rgba("+rgb(mixc(bg,"#000000",.25))+",.68)"};--topbg:${"rgba("+rgb(bg)+",.6)"}${(id==="ouro"||id==="mono")?";--onacc:#111":""}`;
  css.push(`html[data-theme=${id}]{${v}}`);
  if(light)css.push(`html[data-theme=${id}] .nav.on,html[data-theme=${id}] .seg button.on,html[data-theme=${id}] .tabs button.on,html[data-theme=${id}] .face.talk{color:var(--text)}html[data-theme=${id}] pre.log{background:rgba(20,16,60,.05)}html[data-theme=${id}] #modal{background:rgba(230,225,245,.6)}`);
  THEMES.push([id,name,a,b,bg]); THEME_X[id]=x||{};
});

/* ---------- layouts, fontes, cantos e fundos ---------- */
const D=min=>`@media(min-width:861px){${min}}`;
css.push(
 D(`html[data-layout=compacto]{--side:78px}html[data-layout=compacto] #side{padding:14px 8px;align-items:center}html[data-layout=compacto] #side .nav span,html[data-layout=compacto] #side .grp,html[data-layout=compacto] .brand div:last-child{display:none}html[data-layout=compacto] #side .nav{justify-content:center;padding:11px 0;width:100%}html[data-layout=compacto] .brand{padding:6px 0 12px}html[data-layout=compacto] #side .nav .badge{position:absolute;top:1px;right:6px;margin:0;line-height:16px;font-size:10px;padding:0 5px}`),
 D(`html[data-layout=topo] #app{grid-template-columns:minmax(0,1fr);grid-template-rows:auto 1fr}html[data-layout=topo] #side{flex-direction:row;align-items:center;height:auto;position:sticky;top:0;z-index:45;border-right:0;border-bottom:1px solid var(--line);padding:8px 16px;gap:4px;overflow-x:auto;overflow-y:hidden}html[data-layout=topo] .grp{display:none}html[data-layout=topo] .brand{padding:0 14px 0 0}html[data-layout=topo] #side .nav{white-space:nowrap;padding:8px 12px}html[data-layout=topo] #top{top:57px}`),
 D(`html[data-layout=flutuante] #app{padding:12px;gap:12px}html[data-layout=flutuante] #side{top:12px;height:calc(100vh - 24px);border:1px solid var(--line);border-radius:26px;box-shadow:0 14px 48px rgba(0,0,0,.35)}html[data-layout=flutuante] #top{border-radius:20px;margin:0 0 4px;border:1px solid var(--line);top:12px}`),
 D(`html[data-layout=dock] #app{grid-template-columns:minmax(0,1fr)}html[data-layout=dock] #side{position:fixed;left:50%;bottom:14px;top:auto;transform:translateX(-50%);height:auto;flex-direction:row;align-items:center;border:1px solid var(--line);border-radius:28px;padding:8px 12px;z-index:70;max-width:94vw;overflow-x:auto;overflow-y:hidden;gap:2px;box-shadow:0 14px 50px rgba(0,0,0,.45)}html[data-layout=dock] #side .nav span,html[data-layout=dock] #side .grp,html[data-layout=dock] .brand div:last-child{display:none}html[data-layout=dock] #side .nav{padding:11px 13px;border-radius:16px}html[data-layout=dock] #side .nav:hover{transform:translateY(-5px) scale(1.12)}html[data-layout=dock] .brand{padding:0 8px 0 4px}html[data-layout=dock] #view{padding-bottom:96px}html[data-layout=dock] #side .nav .badge{position:absolute;top:1px;right:2px;margin:0;line-height:16px;font-size:10px;padding:0 5px}`),
 `html[data-font=redonda] body{font-family:ui-rounded,"Nunito","Varela Round","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif}html[data-font=mono] body{font-family:ui-monospace,"Cascadia Code",Consolas,monospace;letter-spacing:-.2px}html[data-font=serifa] body{font-family:"Iowan Old Style",Georgia,"Palatino Linotype",serif}`,
 `html[data-radius] .card,html[data-radius] .btn,html[data-radius] input,html[data-radius] select,html[data-radius] textarea,html[data-radius] .banner,html[data-radius] .swatch,html[data-radius] .nav,html[data-radius] .tag,html[data-radius] .bub{border-radius:var(--rad)!important}`,
 `html[data-bgfx=nenhum] body::before{display:none}`,
 `html[data-bgfx=pontos] body::after,html[data-bgfx=grade] body::after,html[data-bgfx=estrelas] body::after,html[data-bgfx=gradiente] body::after{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none}`,
 `html[data-bgfx=pontos] body::after{background:radial-gradient(rgba(var(--accrgb),.28) 1.2px,transparent 1.4px) 0 0/24px 24px}`,
 `html[data-bgfx=grade] body::after{background:linear-gradient(rgba(var(--accrgb),.10) 1px,transparent 1px) 0 0/32px 32px,linear-gradient(90deg,rgba(var(--accrgb),.10) 1px,transparent 1px) 0 0/32px 32px}`,
 `html[data-bgfx=estrelas] body::after{background:radial-gradient(1.4px 1.4px at 12% 18%,#fff,transparent),radial-gradient(1px 1px at 34% 72%,#fff,transparent),radial-gradient(1.6px 1.6px at 58% 30%,#ffe9ff,transparent),radial-gradient(1px 1px at 76% 64%,#fff,transparent),radial-gradient(1.4px 1.4px at 90% 12%,#cfe,transparent),radial-gradient(1px 1px at 22% 92%,#fff,transparent),radial-gradient(1.2px 1.2px at 66% 88%,#fff,transparent),radial-gradient(1px 1px at 47% 8%,#fff,transparent);background-size:340px 340px;opacity:.75;animation:twk 5s ease-in-out infinite alternate}@keyframes twk{to{opacity:.35}}`,
 `html[data-bgfx=gradiente] body::after{background:linear-gradient(120deg,rgba(var(--glow1),.20),rgba(var(--glow2),.16),rgba(var(--glow1),.20));background-size:300% 300%;animation:gshift 18s ease infinite}@keyframes gshift{50%{background-position:100% 50%}}`,
 `html.noanim body::after{animation:none!important}`
);
const st=document.createElement("style"); st.id="theme-extra"; st.textContent=css.join("\n"); document.head.appendChild(st);

/* ---------- preferências visuais ---------- */
const LAYOUTS=[["lateral","Lateral","Barra clássica à esquerda"],["compacto","Compacto","Só ícones, mais espaço"],["flutuante","Flutuante","Barra solta com cantos redondos"],["topo","Abas no topo","Menu horizontal no alto"],["dock","Dock","Barra de ícones embaixo, estilo macOS"]];
const FONTS=[["padrao","Padrão"],["redonda","Arredondada"],["mono","Mono (pixel/terminal)"],["serifa","Serifada"]];
const RADII=[["4","Retos"],["10","Suaves"],["16","Normais"],["24","Bem redondos"]];
const FXS=[["aurora","Aurora (padrão)"],["pontos","Pontinhos"],["grade","Grade"],["estrelas","Estrelas"],["gradiente","Gradiente vivo"],["nenhum","Nenhum"]];
const get=k=>{try{return localStorage.getItem("f_"+k)||""}catch(e){return""}};
function setPref(k,v,save=true){
  const h=document.documentElement;
  if(k==="layout"){ if(!v||v==="lateral")delete h.dataset.layout; else h.dataset.layout=v }
  if(k==="font"){ if(!v||v==="padrao")delete h.dataset.font; else h.dataset.font=v }
  if(k==="radius"){ if(!v)delete h.dataset.radius; else{h.dataset.radius=v;h.style.setProperty("--rad",v+"px");h.style.setProperty("--r",v+"px")} }
  if(k==="bgfx"){ if(!v||v==="aurora")delete h.dataset.bgfx; else h.dataset.bgfx=v }
  try{localStorage.setItem("f_"+k,v||"")}catch(e){}
  if(save)saveCfg("ui."+k,v||"",null).catch(()=>{});
}
window.setPref=setPref;
["layout","font","radius","bgfx"].forEach(k=>{const v=get(k); if(v)setPref(k,v,false)});
/* tema novo pode trazer padrões próprios (fonte/cantos/fundo), só se você ainda não escolheu nada */
const _apply=window.applyTheme;
window.applyTheme=function(id,save=true){ _apply(id,save); const x=THEME_X[id]||{}; if(!save)return;
  ["font","radius","fx"].forEach(k=>{ const pk=k==="fx"?"bgfx":k; if(x[k]!==undefined)setPref(pk,x[k]); });
  ["font","radius","bgfx"].forEach(k=>{ const kx=k==="bgfx"?"fx":k; if(x[kx]===undefined&&!get("keep_"+k)&&THEME_X[window._lastTheme]&&THEME_X[window._lastTheme][kx]!==undefined)setPref(k,""); });
  window._lastTheme=id; };
window._lastTheme=(localStorage.getItem("ftheme")||"violeta");
const _rs=window.renderSide;
window.renderSide=function(){ _rs(); $$("#side .nav").forEach(n=>{ if(!n.title)n.title=(n.textContent||"").trim() }) };

/* ---------- página Aparência (substitui a anterior) ---------- */
page("look",{title:"Aparência",icon:"palette",async render(el){
  const cur=(CFG.ui&&CFG.ui.theme)||localStorage.getItem("ftheme")||"violeta"; const anim=!document.documentElement.classList.contains("noanim");
  const L=get("layout")||"lateral",F=get("font")||"padrao",R=get("radius")||"",X=get("bgfx")||"aurora";
  const chip=(grp,val,label,on,sub="")=>`<div class="card chipc ${on?"on":""}" data-g="${grp}" data-v="${val}" style="padding:11px 13px;cursor:pointer;${on?"border-color:var(--acc)":""}"><b>${label}</b>${sub?`<div class="sm mut">${sub}</div>`:""}</div>`;
  el.innerHTML=`<div class="card"><h3>${ico("palette")} Tema de cores <span class="tag">${THEMES.length} temas</span></h3><p class="sub">Muda o app inteiro na hora e fica salvo. Alguns temas já trazem fonte, cantos e fundo próprios (você pode trocar depois).</p>
   <div class="grid g4" id="thg">${THEMES.map(([id,n,a,b,bg])=>`<div><div class="swatch ${id===cur?"on":""}" data-th="${id}" style="background:linear-gradient(135deg,${bg} 40%,${a}66)"><i style="background:linear-gradient(135deg,${a},${b})"></i></div><div class="sm" style="margin-top:6px;text-align:center">${n}</div></div>`).join("")}</div></div>
  <div class="card" style="margin-top:14px"><h3>Layout do menu</h3><p class="sub">No celular o menu continua sendo a barra de baixo.</p><div class="grid g4" style="grid-template-columns:repeat(auto-fill,minmax(170px,1fr))">${LAYOUTS.map(([v,n,s])=>chip("layout",v,n,L===v,s)).join("")}</div></div>
  <div class="grid g2" style="margin-top:14px"><div class="card"><h3>Fonte</h3><div class="grid" style="grid-template-columns:1fr 1fr">${FONTS.map(([v,n])=>chip("font",v,n,F===v)).join("")}</div></div>
   <div class="card"><h3>Cantos</h3><div class="grid" style="grid-template-columns:1fr 1fr"><div class="card chipc ${R===""?"on":""}" data-g="radius" data-v="" style="padding:11px 13px;cursor:pointer;${R===""?"border-color:var(--acc)":""}"><b>Do tema</b></div>${RADII.map(([v,n])=>chip("radius",v,n,R===v)).join("")}</div></div></div>
  <div class="card" style="margin-top:14px"><h3>Fundo</h3><div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr))">${FXS.map(([v,n])=>chip("bgfx",v,n,X===v)).join("")}</div></div>
  <div class="card" style="margin-top:14px"><h3>Animações</h3><div class="opt"><div><b>Animações e transições</b><small>Entrada do app, ondas nos botões, balões do chat, fundo em movimento. Desligue em PCs fracos ou se incomodar.</small></div>${sw("fxon",anim)}</div>
   <div class="row" style="margin-top:10px"><button class="btn" id="lreset">Restaurar visual padrão</button></div></div>`;
  $$("[data-th]",el).forEach(s=>s.onclick=()=>{applyTheme(s.dataset.th);$$(".swatch",el).forEach(x=>x.classList.toggle("on",x===s));toast("Tema aplicado","ok",1500); setTimeout(()=>refreshPage(),50)});
  $$(".chipc",el).forEach(c=>c.onclick=()=>{ setPref(c.dataset.g,c.dataset.v); try{localStorage.setItem("f_keep_"+c.dataset.g,"1")}catch(e){}; $$(`.chipc[data-g="${c.dataset.g}"]`,el).forEach(x=>{const on=x===c;x.classList.toggle("on",on);x.style.borderColor=on?"var(--acc)":""}) });
  $("#fxon",el).onchange=e=>{applyFx(e.target.checked);saveCfg("ui.anim",e.target.checked,null)};
  $("#lreset",el).onclick=()=>{ ["layout","font","radius","bgfx"].forEach(k=>{setPref(k,"");try{localStorage.removeItem("f_keep_"+k)}catch(e){}}); applyTheme("violeta"); refreshPage() };
}});
/* aplica as preferências guardadas na conta (para o celular e o PC ficarem iguais) */
setTimeout(()=>{ try{ const u=(CFG&&CFG.ui)||{}; ["layout","font","radius","bgfx"].forEach(k=>{ if(u[k]!==undefined&&u[k]!==get(k))setPref(k,u[k],false) }) }catch(e){} },1500);
})();
