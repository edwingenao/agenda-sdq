// Los datos salen de events.json, que el scraper publica cada día (python -m agenda run).
const MESES=["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"];
const DIAS=["domingo","lunes","martes","miércoles","jueves","viernes","sábado"];
// El orden de CAT es el de los chips de filtro. Teatro y danza van juntos; Arte son exposiciones, performances, etc.
const CAT={musica:"Música",teatro:"Teatro y danza",arte:"Arte",gastronomia:"Gastronomía",cultura:"Cultura"};
const SUB={cine:"Cine",literatura:"Literatura",charlas:"Charlas",talleres:"Talleres"};
// Categoría del scraper -> [categoría principal, subcategoría] de la app
const MAPCAT={"Música":["musica",null],"Gastronomía":["gastronomia",null],"Teatro":["teatro",null],"Danza":["teatro",null],"Arte":["arte",null],"Cine":["cultura","cine"],"Literatura":["cultura","literatura"],"Cultura":["cultura",null]};
// Hasta 2 categorías: la etiqueta las muestra en orden; la primera da el color.
const etq=e=>CAT[e.categorias[0]]+(e.subcategoria?" · "+SUB[e.subcategoria]:"")+(e.categorias[1]?" · "+CAT[e.categorias[1]]:"");
const PUNTO={musica:"#D43F2A",teatro:"#3A7BD5",arte:"#7C5CD6",gastronomia:"#FFB62E",cultura:"#0B7A75"};
const HERO={musica:["#D43F2A","#B3301D","#FFB62E","#FBE3DE"],teatro:["#3A7BD5","#1F4E8C","#FFB62E","#DDE8F8"],arte:["#7C5CD6","#4B2A8A","#FFB62E","#E9E1F7"],gastronomia:["#FFB62E","#E39A10","#D43F2A","#FFF0CC"],cultura:["#0B7A75","#086660","#FFB62E","#D6EFEC"]};
const ZONA="America/Santo_Domingo";
const fmt=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
const parse=s=>{const[y,m,d]=s.split("-").map(Number);return new Date(y,m-1,d)};
const suma=(s,n)=>{const d=parse(s);d.setDate(d.getDate()+n);return fmt(d)};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

// Convierte un evento de events.json en una o varias ocurrencias con la forma que usan las pantallas.
function expandir(lista,hoy){
  const out=[];
  for(const e of lista){
    const[cat,sub]=MAPCAT[e.cat]||["cultura",null];
    // "cats" trae hasta 2 categorías del scraper; dos que caen en el mismo chip (Teatro y Danza) cuentan una vez.
    const cats=[...new Set([cat,...(e.cats||[]).map(c=>(MAPCAT[c]||["cultura"])[0])])].slice(0,2);
    const precio=e.price===0?{estado:"gratis",min:0,max:null}
      :e.price>0?{estado:"con_precio",min:e.price,max:e.price_max&&e.price_max!==e.price?e.price_max:null}
      :{estado:"por_confirmar",min:null,max:null};
    const base={titulo:e.title,descripcion:e.description||null,categorias:cats,subcategoria:sub,
      hora_inicio:e.time||null,horario:e.time?"hora":"por_confirmar",
      lugar:{nombre:e.venue||"Lugar por confirmar",sector:e.zone||null,direccion:e.address||null},
      precio,enlace:e.srcUrl,eid:e.id,url:e.url||null,enlace_boletos:e.ticketUrl||null,
      fuentes:(e.sources&&e.sources.length?e.sources:[{srcName:e.srcName,srcUrl:e.srcUrl}])};
    // Sesiones sueltas: una ocurrencia por sesión. Rango (fecha y fin): la fuente no dice qué días
    // hay función dentro del rango, así que sale una sola vez con "Hasta"; si ya empezó, hoy.
    let fechas=[e.date],cierre=null;
    if(e.sessions&&e.sessions.length)fechas=e.sessions;
    else if(e.end&&e.end>e.date){fechas=[e.date<hoy&&e.end>=hoy?hoy:e.date];cierre=e.end}
    for(const f of fechas)out.push({...base,id:e.id+":"+f,fecha:f,fecha_cierre:cierre});
  }
  const orden=e=>e.fecha+(e.horario==="hora"?"0"+e.hora_inicio:"1");
  return out.sort((a,b)=>orden(a)<orden(b)?-1:orden(a)>orden(b)?1:0)}

let DATOS,EV=[],hoy,muestra=false,st;
const CLAVE="agenda-sdq-guardados";
let guardados=new Set();
try{guardados=new Set(JSON.parse(localStorage.getItem(CLAVE)||"[]"))}catch(_){}
const persistir=()=>{try{localStorage.setItem(CLAVE,JSON.stringify([...guardados]))}catch(_){}};
function ventana(){
  const dow=parse(hoy).getDay();
  if(st.rango==="hoy")return[hoy,hoy];
  if(st.rango==="manana")return[suma(hoy,1),suma(hoy,1)];
  // El fin de semana va de viernes a domingo. Si ya es sábado o domingo, empieza hoy (lo pasado no se muestra).
  if(st.rango==="finde"){const vie=suma(hoy,(5-dow+7)%7);return dow===0?[hoy,hoy]:dow===6?[hoy,suma(hoy,1)]:[vie,suma(vie,2)]}
  return[hoy,"9999-12-31"]}
const nombreDia=f=>{const d=parse(f);return DIAS[d.getDay()][0].toUpperCase()+DIAS[d.getDay()].slice(1)+" "+d.getDate()+" de "+MESES[d.getMonth()]};
const corto=f=>{const d=parse(f);return DIAS[d.getDay()].slice(0,3)+" "+d.getDate()};
const cortoMes=f=>{const d=parse(f);return d.getDate()+" "+MESES[d.getMonth()].slice(0,3)};
const pesos=n=>"RD$ "+n.toLocaleString("es-DO");
function hora(e){if(e.horario!=="hora")return null;const[h,m]=e.hora_inicio.split(":").map(Number);return{t:`${((h+11)%12)+1}:${String(m).padStart(2,"0")}`,ap:h<12?"AM":"PM"}}
function etiquetaPrecio(p){
  if(p.estado==="gratis")return`<span class="gratis">Gratis</span>`;
  if(p.estado==="con_precio")return`<span class="pago">${p.max?pesos(p.min)+" – "+pesos(p.max):"Desde "+pesos(p.min)}</span>`;
  return`<span class="pago nd">Precio por confirmar</span>`}
const PIN='<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>';
const LOGO='<svg class="logo" width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="30" cy="30" r="24" fill="#0B7A75"/><circle cx="30" cy="30" r="17" fill="#D43F2A"/><circle cx="30" cy="30" r="10" fill="#FFB62E"/></svg>';
// Botón «Publica tu evento» arriba a la derecha (como en AU Agenda), en la cabecera de cada pantalla.
const PUB='<a class="publica" href="/publica/">Publica tu evento</a>';
const CAB=`<div class="cabeza"><button class="top" data-n="inicio" aria-label="Ir al inicio">${LOGO}<b>Agenda SDQ</b></button>${PUB}</div>`;
// Pie legal (igual que en agenda/paginas.py): correo de contacto, derechos y enlaces a privacidad y «Publica tu evento».
const CONTACTO="edwingenao@gmail.com";
const LEGAL=`<p class="legal">© ${new Date().getFullYear()} Agenda SDQ · Contacto: <a href="mailto:${CONTACTO}">${CONTACTO}</a><br>Los datos de cada evento vienen de su fuente (el lugar, el organizador o la boletería): confirma fecha, hora y precio ahí antes de ir.<br><a href="/acerca/">Acerca de</a> · <a href="/privacidad/">Privacidad</a> · <a href="/publica/">Publica tu evento</a></p>`;
const MARCA='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>';
const botonGuardar=e=>`<button class="gu" data-s="${esc(e.id)}" aria-pressed="${guardados.has(e.id)}" aria-label="${guardados.has(e.id)?"Quitar de guardados":"Guardar evento"}">${MARCA}</button>`;
function tarjeta(e,i){
  const h=hora(e),c=e.categorias[0];
  const sin=e.horario==="todo_el_dia"?"Todo el día":"Hora por confirmar";
  // Con página propia la tarjeta es un enlace (los buscadores la siguen); el clic normal abre el detalle aquí mismo.
  const abre=e.url?`<a class="card" href="${esc(e.url)}" data-i="${i}">`:`<button class="card" data-i="${i}">`;
  return`<div class="cw">${abre}<div class="t">${h?`<div class="h">${h.t}</div><div class="ap">${h.ap}</div>`:`<div class="h sin">${sin}</div>`}</div>
  <div class="c"><span class="cat ${c}">${etq(e)}</span><h3>${esc(e.titulo)}</h3><div class="lugar">${PIN}${esc(e.lugar.nombre)}</div>${e.fecha_cierre?`<span class="hasta">Hasta ${cortoMes(e.fecha_cierre)}</span>`:""}${etiquetaPrecio(e.precio)}</div>${e.url?"</a>":"</button>"}${botonGuardar(e)}</div>`}
function actualizado(){
  try{return new Date(DATOS.generated_at).toLocaleString("es-DO",{timeZone:ZONA,day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"})}
  catch(_){return DATOS.generated_at.slice(0,10)}}
function nombresFuentes(){return[...new Set(DATOS.events.flatMap(e=>(e.sources||[{srcName:e.srcName}]).map(s=>s.srcName)))].join(", ")}
function lista(){
  const[a,b]=ventana();
  const evs=EV.map((e,i)=>({e,i})).filter(({e})=>e.fecha>=hoy&&e.fecha>=a&&e.fecha<=b&&(!st.gratis||e.precio.estado==="gratis")&&(!st.cat||e.categorias.includes(st.cat)));
  const nG=evs.filter(({e})=>e.precio.estado==="gratis").length;
  const titulo=st.rango==="hoy"?"Hoy":st.rango==="manana"?"Mañana":st.rango==="finde"?"Este fin de semana":"Próximos días";
  const sub=st.rango==="todo"?"Desde el "+nombreDia(hoy).toLowerCase():a===b?nombreDia(a):corto(a)+" y "+corto(b);
  let cuerpo="",ult="";
  evs.forEach(({e,i})=>{if(a!==b&&e.fecha!==ult){cuerpo+=`<div class="dia">${esc(nombreDia(e.fecha))}</div>`;ult=e.fecha}cuerpo+=tarjeta(e,i)});
  const rangos=[["hoy","Hoy"],["manana","Mañana"],["finde","Este finde"],["todo","Todo"]];
  const chip=(t,p,on,at)=>`<button class="chip" ${at} aria-pressed="${on}"><i style="background:${p}"></i>${t}</button>`;
  return`${CAB}
  <div class="fecha">${esc(sub)} · Santo Domingo</div><h1>${titulo}</h1>
  <p class="resumen">${evs.length} ${evs.length===1?"evento":"eventos"} · ${nG} gratis</p>
  <div class="rango" role="group" aria-label="Rango de fechas">${rangos.map(([k,t])=>`<button data-r="${k}" aria-pressed="${st.rango===k}">${t}</button>`).join("")}</div>
  <div class="chips" role="group" aria-label="Filtros">${chip("Gratis","#FFD166",st.gratis,'data-g="1"')}${Object.keys(CAT).map(k=>chip(CAT[k],PUNTO[k],st.cat===k,`data-c="${k}"`)).join("")}</div>
  <div class="lista">${cuerpo||`<div class="vacio"><b>Nada con estos filtros</b><span>Prueba otro día o quita algún filtro.</span><button data-x="1">Ver todos los próximos</button></div>`}</div>
  <p class="pie">Fuentes: ${esc(nombresFuentes())} · actualizado el ${esc(actualizado())}${muestra?" (muestra: esas fechas ya pasaron)":""}.</p>${LEGAL}`}
const svgI=p=>`<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const SITIO="https://agendasdq.com/";
// Enlace de búsqueda de Google Maps (esquema público, sin clave): solo se manda el nombre y la dirección o zona del lugar.
const urlMapa=e=>{const n=e.lugar.nombre;if(!n||n==="Lugar por confirmar")return null;
  const q=[n,e.lugar.direccion||e.lugar.sector,"Santo Domingo, República Dominicana"].filter(Boolean).join(", ");
  return"https://www.google.com/maps/search/?api=1&query="+encodeURIComponent(q)};
// Texto que se manda por WhatsApp: qué, cuándo, dónde, precio y el enlace a la página del evento (su vista previa
// muestra el evento). Sin página propia, el enlace a la fuente original y el del sitio.
function mensajeWA(e,cuando){
  const p=e.precio,precio=p.estado==="gratis"?"Gratis":p.estado==="con_precio"?(p.max?`${pesos(p.min)} – ${pesos(p.max)}`:`Desde ${pesos(p.min)}`):"Precio por confirmar";
  return[e.titulo,cuando,e.lugar.nombre+(e.lugar.sector?`, ${e.lugar.sector}`:""),precio,...(e.url?["",SITIO+e.url.slice(1)]:[e.enlace,"","Visto en Agenda SDQ: "+SITIO])].join("\n")}
const WA='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 21l1.7-4.9A8.5 8.5 0 1 1 8 19.3z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-1 .8c-.8-.4-1.6-1.2-2-2l.8-1-1-2z"/></svg>';
function detalle(e){
  const c=e.categorias[0],H=HERO[c],h=hora(e);
  const cuando=nombreDia(e.fecha)+" · "+(h?`${h.t} ${h.ap}`:e.horario==="todo_el_dia"?"Todo el día":"Hora por confirmar")+(e.fecha_cierre?` · hasta el ${parse(e.fecha_cierre).getDate()} de ${MESES[parse(e.fecha_cierre).getMonth()]}`:"");
  const otros=EV.map((x,i)=>({x,i})).filter(({x})=>x.fecha===e.fecha&&x!==e).slice(0,3);
  const extra=e.fuentes.filter(f=>f.srcUrl!==e.enlace);
  return`<div class="det"><div class="hero" style="--hero:${H[0]}"><svg viewBox="0 0 390 200" preserveAspectRatio="xMaxYMax slice" aria-hidden="true"><circle cx="390" cy="200" r="230" fill="${H[1]}"/><circle cx="390" cy="200" r="165" fill="${H[2]}"/><circle cx="390" cy="200" r="100" fill="${H[3]}"/><circle cx="390" cy="200" r="40" fill="#10222E"/></svg>
  <button class="volver" data-v="1" aria-label="Volver a la lista">${svgI('<path d="M15 6l-6 6 6 6"/>')}</button>${botonGuardar(e)}<span class="cat ${c}">${etq(e)}</span></div>
  <h1>${esc(e.titulo)}</h1>
  <div>${etiquetaPrecio(e.precio)}</div>
  <div class="filas">
   <div class="fila"><span class="ic">${svgI('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>')}</span><div><small>Cuándo</small><strong>${esc(cuando)}</strong></div></div>
   <div class="fila"><span class="ic">${svgI('<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>')}</span><div><small>Dónde</small><strong>${esc(e.lugar.nombre)}</strong>${e.lugar.sector?`<div style="color:var(--muted);font-size:14px">${esc(e.lugar.sector)}</div>`:""}${urlMapa(e)?`<a class="mapa" href="${esc(urlMapa(e))}" target="_blank" rel="noopener">Ver en Google Maps</a>`:""}</div></div>
  </div>
  ${e.horario==="por_confirmar"?`<p class="aviso">La fuente no publica la hora. Revísala en la página original antes de ir.</p>`:""}
  ${e.descripcion?`<p class="desc">${esc(e.descripcion)}</p>`:""}
  <div class="acciones">${e.enlace_boletos?`<a class="p" href="${esc(e.enlace_boletos)}" target="_blank" rel="noopener">Comprar boletos</a>`:""}<a class="${e.enlace_boletos?"":"p"}" href="${esc(e.enlace)}" target="_blank" rel="noopener">Ver fuente original</a></div>
  <a class="wa" href="https://wa.me/?text=${encodeURIComponent(mensajeWA(e,cuando))}" target="_blank" rel="noopener">${WA}Compartir por WhatsApp</a>
  ${extra.length?`<p class="tambien">También publicado en ${extra.map(f=>`<a href="${esc(f.srcUrl)}" target="_blank" rel="noopener">${esc(f.srcName)}</a>`).join(", ")}.</p>`:""}
  ${otros.length?`<h2 style="font:700 18px var(--display);margin:26px 0 8px">También ese día</h2><div class="lista" style="margin-top:0">${otros.map(({x,i})=>tarjeta(x,i)).join("")}</div>`:""}</div>`}
const ICON={hoy:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',cal:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',gua:'<path d="M6 3h12v18l-6-4-6 4z"/>'};
const nav=()=>`<nav class="nav" aria-label="Navegación principal">${[["hoy","Hoy"],["cal","Calendario"],["gua","Guardados"]].map(([k,t])=>`<button data-n="${k}" ${st.vista===k?'aria-current="page"':""}>${svgI(ICON[k])}${t}</button>`).join("")}</nav>`;
const FLECHA='<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
function inicio(){
  const prox=EV.filter(e=>e.fecha>=hoy);
  const unicos=new Set(prox.map(e=>e.titulo+"|"+e.lugar.nombre));
  const gratis=new Set(prox.filter(e=>e.precio.estado==="gratis").map(e=>e.titulo+"|"+e.lugar.nombre));
  const hayHoy=EV.some(e=>e.fecha===hoy);
  const rapido=(q,t,punto)=>`<button class="chip" data-q="${q}"><i style="background:${punto}"></i>${t}</button>`;
  return`<div class="bienvenida">${PUB}
  <div class="arte" aria-hidden="true"><svg viewBox="0 0 390 300" preserveAspectRatio="xMaxYMid slice"><circle cx="330" cy="150" r="300" fill="#0B7A75"/><circle cx="330" cy="150" r="226" fill="#D43F2A"/><circle cx="330" cy="150" r="152" fill="#FFB62E"/><circle cx="330" cy="150" r="78" fill="#10222E"/></svg></div>
  <div><div class="kicker">Santo Domingo · actualizada cada día</div>
  <h1>Qué hacer hoy en la ciudad.</h1>
  <p class="sub">Música, teatro, arte y planes gratis, en un solo lugar.</p>
  ${unicos.size?`<div class="cifras"><span class="pill-c">${unicos.size} planes próximos</span>${gratis.size?`<span class="gratis">${gratis.size} gratis</span>`:""}</div>`:""}</div>
  <button class="cta" data-n="hoy">${hayHoy?"Ver qué hay pa' hoy":"Ver la agenda"}${FLECHA}</button>
  <div class="rapidos" role="group" aria-label="Atajos">${rapido("gratis","Solo gratis","#FFD166")}${rapido("musica","Música",PUNTO.musica)}${rapido("teatro","Teatro y danza",PUNTO.teatro)}${rapido("arte","Arte",PUNTO.arte)}</div>
  <p class="nota">Revisa siempre la fuente original antes de ir.</p></div>`}
const indices=f=>EV.map((e,i)=>({e,i})).filter(({e})=>f(e));
function calendario(){
  const[y,m]=st.mes.split("-").map(Number);
  const primero=new Date(y,m-1,1),dias=new Date(y,m,0).getDate(),lead=(primero.getDay()+6)%7;
  const porDia={};EV.forEach(e=>{if(e.fecha>=hoy)(porDia[e.fecha]??=[]).push(e)});
  let cel="";for(let k=0;k<lead;k++)cel+=`<button class="vac" tabindex="-1" aria-hidden="true"></button>`;
  for(let d=1;d<=dias;d++){
    const f=`${y}-${String(m).padStart(2,"0")}-${String(d).padStart(2,"0")}`,ev=porDia[f]||[];
    const cats=[...new Set(ev.flatMap(e=>e.categorias))];
    cel+=`<button data-d="${f}" class="${f<hoy?"off":""}${f===hoy?" hoy":""}" aria-pressed="${st.dia===f}" aria-label="${nombreDia(f)}, ${ev.length} eventos">${d}<span class="pts">${cats.map(c=>`<i style="background:${PUNTO[c]}"></i>`).join("")}</span></button>${LEGAL}`}
  const mesHoy=hoy.slice(0,7),ultimo=EV.reduce((a,e)=>e.fecha>a?e.fecha:a,hoy).slice(0,7);
  const delDia=indices(e=>e.fecha===st.dia&&e.fecha>=hoy);
  return`${CAB}
  <div class="fecha">Elige un día</div><h1>Calendario</h1>
  <div class="mes"><button data-mm="-1" aria-label="Mes anterior" ${st.mes<=mesHoy?"disabled":""}>${svgI('<path d="M15 6l-6 6 6 6"/>')}</button><h2>${MESES[m-1]} ${y}</h2><button data-mm="1" aria-label="Mes siguiente" ${st.mes>=ultimo?"disabled":""}>${svgI('<path d="M9 6l6 6-6 6"/>')}</button></div>
  <div class="sem" aria-hidden="true">${"LMMJVSD".split("").map(x=>`<span>${x}</span>`).join("")}</div><div class="rej">${cel}</div>
  <div class="dia" style="margin-top:18px">${esc(nombreDia(st.dia))}</div>
  <div class="lista">${delDia.length?delDia.map(({e,i})=>tarjeta(e,i)).join(""):`<div class="vacio"><b>Sin eventos este día</b><span>Los días con punto de color sí tienen.</span></div>`}</div>`}
function guardadosVista(){
  const g=indices(e=>guardados.has(e.id)&&e.fecha>=hoy);
  let cuerpo="",ult="";g.forEach(({e,i})=>{if(e.fecha!==ult){cuerpo+=`<div class="dia">${esc(nombreDia(e.fecha))}</div>`;ult=e.fecha}cuerpo+=tarjeta(e,i)});
  return`${CAB}
  <div class="fecha">Tu lista</div><h1>Guardados</h1><p class="resumen">${g.length} ${g.length===1?"evento":"eventos"} por venir</p>
  <div class="lista">${cuerpo||`<div class="vacio"><b>Aún no guardas nada</b><span>Toca el marcador de un evento para verlo aquí. Se guarda solo en este dispositivo.</span><button data-n="hoy">Ver eventos de hoy</button></div>`}</div>${LEGAL}`}
const DESK=window.matchMedia("(min-width:1180px)");
const TABS=[["hoy","Hoy"],["cal","Mes"],["gua","Guardados"]];
const pasa=e=>e.fecha>=hoy&&(!st.gratis||e.precio.estado==="gratis")&&e.categorias.some(c=>!st.off[c]);
const barra=()=>`<header class="barra"><button class="top" data-n="inicio" aria-label="Ir al inicio">${LOGO}<b>Agenda SDQ</b></button><div class="tabs" role="group" aria-label="Vista">${TABS.map(([k,t])=>`<button data-n="${k}" aria-pressed="${st.vista===k}">${t}</button>`).join("")}</div>${PUB}</header>`;
function lateral(){
  const base=EV.filter(e=>e.fecha>=hoy&&(!st.gratis||e.precio.estado==="gratis"));
  return`<aside class="lat" aria-label="Filtros"><div class="lbl">Precio</div>
  <button class="fbtn pill" data-g="1" aria-pressed="${st.gratis}"><i></i>Solo gratis</button>
  <div class="lbl">Categorías</div>
  ${Object.keys(CAT).map(k=>`<button class="fbtn" data-o="${k}" aria-pressed="${!st.off[k]}"><i class="box" style="--c:${PUNTO[k]}"></i><span>${CAT[k]}</span><b>${base.filter(e=>e.categorias.includes(k)).length}</b></button>`).join("")}
  <div class="src"><b>Fuentes</b>${esc(nombresFuentes())}<br>Actualizado el ${esc(actualizado())}${muestra?" (muestra)":""}</div></aside>`}
function mainHoy(){
  const[a,b]=ventana();
  const evs=indices(e=>pasa(e)&&e.fecha>=a&&e.fecha<=b);
  const nG=evs.filter(({e})=>e.precio.estado==="gratis").length;
  const titulo=st.rango==="hoy"?"Hoy":st.rango==="manana"?"Mañana":st.rango==="finde"?"Este fin de semana":"Próximos días";
  const sub=st.rango==="todo"?"Desde el "+nombreDia(hoy).toLowerCase():a===b?nombreDia(a):corto(a)+" y "+corto(b);
  let cuerpo="",ult="";
  evs.forEach(({e,i})=>{if(a!==b&&e.fecha!==ult){cuerpo+=`<div class="dia">${esc(nombreDia(e.fecha))}</div>`;ult=e.fecha}cuerpo+=tarjeta(e,i)});
  const rangos=[["hoy","Hoy"],["manana","Mañana"],["finde","Este finde"],["todo","Todo"]];
  return`<div><div class="fecha">${esc(sub)} · Santo Domingo</div><h1>${titulo}</h1><p class="resumen">${evs.length} ${evs.length===1?"evento":"eventos"} · ${nG} gratis</p></div>
  <div class="rango" role="group" aria-label="Rango de fechas">${rangos.map(([k,t])=>`<button data-r="${k}" aria-pressed="${st.rango===k}">${t}</button>`).join("")}</div>
  <div class="lista">${cuerpo||`<div class="vacio" style="grid-column:1/-1"><b>Nada con estos filtros</b><span>Prueba otro día o activa más categorías.</span><button data-x="1">Ver todos los próximos</button></div>`}</div>
  ${LEGAL}`}
function mainGua(){
  const g=indices(e=>guardados.has(e.id)&&e.fecha>=hoy);
  let cuerpo="",ult="";g.forEach(({e,i})=>{if(e.fecha!==ult){cuerpo+=`<div class="dia">${esc(nombreDia(e.fecha))}</div>`;ult=e.fecha}cuerpo+=tarjeta(e,i)});
  return`<div><div class="fecha">Tu lista</div><h1>Guardados</h1><p class="resumen">${g.length} ${g.length===1?"evento":"eventos"} por venir</p></div>
  <div class="lista">${cuerpo||`<div class="vacio" style="grid-column:1/-1"><b>Aún no guardas nada</b><span>Toca el marcador de un evento para verlo aquí. Se guarda solo en este dispositivo.</span><button data-n="hoy">Ver eventos de hoy</button></div>`}</div>${LEGAL}`}
function mesGrande(){
  const[y,m]=st.mes.split("-").map(Number);
  const dias=new Date(y,m,0).getDate(),lead=(new Date(y,m-1,1).getDay()+6)%7;
  const porDia={};EV.forEach(e=>{if(pasa(e))(porDia[e.fecha]??=[]).push(e)});
  let cel="";for(let k=0;k<lead;k++)cel+=`<button class="cel vac" tabindex="-1" aria-hidden="true"></button>`;
  for(let d=1;d<=dias;d++){
    const f=`${y}-${String(m).padStart(2,"0")}-${String(d).padStart(2,"0")}`,ev=porDia[f]||[];
    cel+=`<button class="cel${f<hoy?" off":""}${f===hoy?" hoy":""}" data-d="${f}" aria-pressed="${st.dia===f}" aria-label="${nombreDia(f)}, ${ev.length} eventos"><span class="n">${d}</span>${ev.slice(0,2).map(e=>`<span class="ch cat ${e.categorias[0]}">${esc(e.titulo)}</span>`).join("")}${ev.length>2?`<span class="mas">+${ev.length-2} más</span>`:""}</button>${LEGAL}`}
  const mesHoy=hoy.slice(0,7),ultimo=EV.reduce((a,e)=>e.fecha>a?e.fecha:a,hoy).slice(0,7);
  return`<div class="cab"><h1 style="text-transform:capitalize">${MESES[m-1]} ${y}</h1><div class="ctl"><button class="hoybtn" data-hoy="1">Ir a hoy</button><button data-mm="-1" aria-label="Mes anterior" ${st.mes<=mesHoy?"disabled":""}>${svgI('<path d="M15 6l-6 6 6 6"/>')}</button><button data-mm="1" aria-label="Mes siguiente" ${st.mes>=ultimo?"disabled":""}>${svgI('<path d="M9 6l6 6-6 6"/>')}</button></div></div>
  <div class="gm"><span class="dn">Lun</span><span class="dn">Mar</span><span class="dn">Mié</span><span class="dn">Jue</span><span class="dn">Vie</span><span class="dn">Sáb</span><span class="dn">Dom</span>${cel}</div>`}
function panelAgenda(){
  const del=indices(e=>e.fecha===st.dia&&pasa(e));
  const nG=del.filter(({e})=>e.precio.estado==="gratis").length;
  return`<section class="panel" aria-label="Agenda del día"><div class="fecha">${st.dia===hoy?"Hoy":st.dia===suma(hoy,1)?"Mañana":"Agenda del día"}</div><h2>${esc(nombreDia(st.dia))}</h2><p class="resumen">${del.length} ${del.length===1?"evento":"eventos"} · ${nG} gratis</p>
  <div class="lista">${del.length?del.map(({e,i})=>tarjeta(e,i)).join(""):`<div class="vacio"><b>Sin eventos este día</b><span>Prueba otro día o activa más categorías.</span></div>`}</div></section>`}
function escritorio(){
  const v=st.vista,abierto=st.abierto!==null;
  const lat=v==="gua"?"":lateral();
  const main=v==="cal"?mesGrande():v==="gua"?mainGua():mainHoy();
  const panel=abierto?`<section class="panel" aria-label="Detalle del evento">${detalle(EV[st.abierto])}</section>`:(v==="cal"?panelAgenda():"");
  return barra()+`<div class="esc-wrap">${lat}<main class="esc-main">${main}</main>${panel}</div>`}
let mantener=false;
function pintar(){
  const app=document.getElementById("app");
  const enInicio=st.abierto===null&&st.vista==="inicio";
  const desk=DESK.matches&&st.vista!=="inicio";
  document.body.classList.toggle("sin-nav",enInicio);
  document.body.classList.toggle("esc",desk);
  app.innerHTML=desk?escritorio():enInicio?inicio():(st.abierto===null?(st.vista==="cal"?calendario():st.vista==="gua"?guardadosVista():lista()):detalle(EV[st.abierto]))+(st.abierto===null?nav():"");
  sincronizarURL();
  if(!mantener)window.scrollTo(0,0);mantener=false}
// La barra de direcciones sigue al detalle abierto: /evento/<slug>/ (o /serie/<slug>/) mientras se ve, y la ruta de la
// página al cerrarlo. Atrás y Adelante del navegador abren y cierran el detalle (popstate).
let BASE="/",desdePopstate=false;
function sincronizarURL(){
  const e=st.abierto!==null?EV[st.abierto]:null;
  const ruta=e&&e.url?e.url:BASE;
  document.title=e?e.titulo+" · Agenda SDQ":TITULO;
  if(desdePopstate||ruta===location.pathname)return;
  try{history.pushState(null,"",ruta)}catch(_){}}
const buscarURL=ruta=>{let k=EV.findIndex(e=>e.url===ruta&&e.fecha>=hoy);if(k<0)k=EV.findIndex(e=>e.url===ruta);return k<0?null:k};
window.addEventListener("popstate",()=>{
  if(!st)return;
  st.abierto=location.pathname===BASE?null:buscarURL(location.pathname);
  desdePopstate=true;pintar();desdePopstate=false});
document.addEventListener("click",ev=>{
  if(!st)return;
  const b=ev.target.closest("button,a[data-i]");if(!b)return;
  if(b.tagName==="A"){if(ev.button||ev.metaKey||ev.ctrlKey||ev.shiftKey||ev.altKey)return;ev.preventDefault()}
  if(b.dataset.s){const id=b.dataset.s;guardados.has(id)?guardados.delete(id):guardados.add(id);persistir();mantener=true}
  else if(b.dataset.q){const q=b.dataset.q;st.vista="hoy";st.abierto=null;st.rango="todo";st.gratis=q==="gratis";st.cat=q==="gratis"?null:q;st.off={};if(q!=="gratis")Object.keys(CAT).forEach(k=>{if(k!==q)st.off[k]=true})}
  else if(b.dataset.n)st.vista=b.dataset.n,st.abierto=null;
  else if(b.dataset.d)st.dia=b.dataset.d,st.abierto=null,mantener=true;
  else if(b.dataset.hoy){st.mes=hoy.slice(0,7);st.dia=hoy;st.abierto=null;mantener=true}
  else if(b.dataset.o){st.off[b.dataset.o]=!st.off[b.dataset.o];mantener=true}
  else if(b.dataset.mm){const[y,m]=st.mes.split("-").map(Number),d=new Date(y,m-1+ +b.dataset.mm,1);st.mes=fmt(d).slice(0,7);mantener=true}
  else if(b.dataset.i!==undefined)st.abierto=+b.dataset.i;
  else if(b.dataset.v)st.abierto=null;
  else if(b.dataset.r)st.rango=b.dataset.r;
  else if(b.dataset.g)st.gratis=!st.gratis;
  else if(b.dataset.c)st.cat=st.cat===b.dataset.c?null:b.dataset.c;
  else if(b.dataset.x){st.gratis=false;st.cat=null;st.rango="todo"}
  else return;
  if(DESK.matches&&!b.dataset.n&&!b.dataset.q)mantener=true;
  pintar()});
DESK.addEventListener("change",()=>{if(st){mantener=true;pintar()}});
async function iniciar(){
  const app=document.getElementById("app");
  try{
    const r=await fetch("/events.json",{cache:"no-cache"});
    if(!r.ok)throw new Error("HTTP "+r.status);
    DATOS=await r.json();
  }catch(err){
    app.innerHTML=`${CAB}<div class="vacio"><b>No pude cargar la agenda</b><span>${esc(err.message)}. Intenta de nuevo en un momento.</span><button onclick="location.reload()">Reintentar</button></div>`;
    return}
  hoy=new Intl.DateTimeFormat("en-CA",{timeZone:ZONA}).format(new Date());
  EV=expandir(DATOS.events||[],hoy);
  if(EV.length&&!EV.some(e=>e.fecha>=hoy)){hoy=EV[0].fecha;muestra=true}
  st={vista:"inicio",rango:"hoy",gratis:false,cat:null,off:{},abierto:null,mes:hoy.slice(0,7),dia:hoy};
  // Si hoy no hay nada, abre en "Todo" para no recibir con la lista vacía.
  if(!EV.some(e=>e.fecha===hoy))st.rango="todo";
  if(!aplicarRuta(app))return;
  pintar()}
const TITULO=document.title;
// Cada página generada (agenda/paginas.py) dice en #app qué es. Las de lista y la de un evento abren la app en ese
// estado; las de lugar, serie, «acerca» o un evento que ya pasó se quedan con su HTML (devuelve false).
function aplicarRuta(app){
  const ruta=app.dataset.ruta||"",id=app.dataset.id||"";
  if(!ruta)return true;
  if(ruta==="estatica")return false;
  BASE=location.pathname;st.vista="hoy";
  if(ruta==="hoy")st.rango="hoy";
  else if(ruta==="finde")st.rango="finde";
  else if(ruta==="gratis"){st.rango="todo";st.gratis=true}
  else if(ruta==="cat"&&CAT[id]){st.rango="todo";st.cat=id;Object.keys(CAT).forEach(k=>{if(k!==id)st.off[k]=true})}
  else if(ruta==="evento"){
    let k=EV.findIndex(e=>e.eid===id&&e.fecha>=hoy);
    if(k<0)return false;  // ya pasó o no está en events.json: queda la página tal cual
    BASE="/";st.rango="todo";st.abierto=k;
    try{history.replaceState(null,"",location.pathname)}catch(_){}}
  return true}
iniciar();
