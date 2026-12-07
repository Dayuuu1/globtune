"""Página del control remoto (la que abre el celular). Todo en un archivo, sin nada de internet."""

PAGINA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, user-scalable=no">
<meta name="theme-color" content="#0f0d17">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>GlobTune · Control remoto</title>
<style>
:root { --fondo:#0f0d17; --panel:#1a1726; --borde:#2c2840; --texto:#f4f2ff; --tenue:#a49fbf;
        --violeta:#7c3aed; --cian:#06b6d4; --verde:#16a34a; --rojo:#dc2626; }
* { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
html, body { margin:0; height:100%; background:var(--fondo); color:var(--texto);
             font-family:system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
body { display:flex; flex-direction:column; user-select:none; -webkit-user-select:none;
       padding:env(safe-area-inset-top) env(safe-area-inset-right) 0 env(safe-area-inset-left); }
button { font:inherit; color:inherit; border:0; cursor:pointer; touch-action:manipulation; }
header { display:flex; align-items:center; gap:10px; padding:12px 14px 6px; }
header .logo { width:30px; height:30px; border-radius:9px; background:linear-gradient(135deg,var(--violeta),var(--cian));
               display:grid; place-items:center; font-weight:900; font-size:15px; }
header .titulo { flex:1; min-width:0; }
header b { display:block; font-size:16px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
header small { color:var(--tenue); font-size:12px; }
.punto { display:inline-block; width:8px; height:8px; border-radius:50%; background:#22c55e; margin-right:5px; }
.punto.mal { background:var(--rojo); }
#hora { font-variant-numeric:tabular-nums; font-weight:800; font-size:18px; }
nav { display:flex; gap:8px; overflow-x:auto; padding:6px 14px 10px; scrollbar-width:none; }
nav::-webkit-scrollbar { display:none; }
nav button { flex:none; padding:8px 14px; border-radius:18px; background:var(--panel); border:1px solid var(--borde);
             font-weight:700; font-size:14px; color:var(--tenue); }
nav button.sel { background:var(--violeta); border-color:var(--violeta); color:#fff; }
main { flex:1; overflow-y:auto; padding:0 14px 12px; }
#pads { display:grid; gap:8px; }
.pad { position:relative; border-radius:14px; min-height:82px; padding:20px 6px 16px; overflow:hidden;
       background:var(--panel); border:1px solid var(--borde);
       background:color-mix(in srgb, var(--c) 24%, var(--panel)); border:1px solid color-mix(in srgb, var(--c) 55%, transparent);
       display:flex; align-items:center; justify-content:center; text-align:center; touch-action:manipulation;
       transition:transform .08s, box-shadow .2s; }
.pad.vacio { background:transparent; border:1px dashed var(--borde); }
.pad .nombre { font-weight:800; font-size:clamp(12px, 3.4vw, 15px); line-height:1.15; overflow-wrap:break-word;
               hyphens:auto; -webkit-hyphens:auto; display:-webkit-box;
               -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
.pad .tecla { position:absolute; top:6px; left:7px; font-size:10px; font-weight:800; padding:1px 5px; border-radius:5px;
              background:rgba(0,0,0,.35); color:#ddd; }
.pad .tiempo { position:absolute; bottom:6px; right:8px; font-size:11px; font-weight:700; color:#fff;
               font-variant-numeric:tabular-nums; opacity:0; }
.pad .barra { position:absolute; left:0; right:0; bottom:0; height:4px; background:rgba(0,0,0,.3); opacity:0; }
.pad .barra i { display:block; height:100%; width:0; background:#fff; }
.pad.sonando { background:var(--c); border-color:#fff; box-shadow:0 0 16px var(--c); }
.pad.sonando .tiempo, .pad.sonando .barra, .pad.pausado .tiempo, .pad.pausado .barra { opacity:1; }
.pad.pausado { background:var(--c); opacity:.7; border-style:dashed; border-color:#fff; }
.pad.toque { transform:scale(.95); }
#musica { margin:0 14px 8px; padding:10px 12px; border-radius:14px; background:var(--panel); border:1px solid #8b5cf6;
          display:flex; align-items:center; gap:10px; }
#musica .datos { flex:1; min-width:0; }
#musica b { display:block; font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
#musica small { color:var(--tenue); font-size:12px; }
#musica .barra { height:3px; background:var(--borde); border-radius:3px; margin-top:6px; }
#musica .barra i { display:block; height:100%; width:0; background:#a78bfa; border-radius:3px; }
#musica button { width:42px; height:42px; border-radius:21px; background:#2a2440; font-size:16px; font-weight:900; }
footer { display:grid; grid-template-columns:1.4fr 1fr; grid-template-rows:auto auto; gap:8px;
         padding:10px 14px calc(12px + env(safe-area-inset-bottom)); background:var(--panel); border-top:1px solid var(--borde); }
#go { grid-row:span 2; border-radius:18px; background:linear-gradient(135deg,#059669,#22c55e); padding:10px;
      display:flex; flex-direction:column; align-items:center; justify-content:center; gap:3px; min-height:96px; }
#go span { font-size:30px; font-weight:900; letter-spacing:1px; }
#go small { font-size:12px; opacity:.9; max-width:100%; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
#go:disabled { opacity:.45; }
#pausa { border-radius:14px; background:#2a2440; font-weight:800; padding:12px 6px; }
#pausa.activa { background:#f59e0b; color:#1a1300; }
#stop { border-radius:14px; background:linear-gradient(135deg,var(--rojo),#f43f5e); font-weight:900; padding:12px 6px; }
#entrar { position:fixed; inset:0; background:var(--fondo); display:flex; flex-direction:column; align-items:center;
          justify-content:center; gap:16px; padding:24px; z-index:5; }
#entrar .logo { width:72px; height:72px; border-radius:22px; background:linear-gradient(135deg,var(--violeta),var(--cian));
                display:grid; place-items:center; font-size:34px; font-weight:900; }
#entrar h1 { margin:0; font-size:22px; }
#entrar p { margin:0; color:var(--tenue); text-align:center; font-size:14px; max-width:320px; }
#entrar input { width:200px; text-align:center; font-size:32px; letter-spacing:10px; padding:10px; border-radius:14px;
                border:1px solid var(--borde); background:var(--panel); color:var(--texto); }
#entrar button { width:200px; padding:14px; border-radius:14px; background:var(--violeta); font-weight:800; font-size:16px; }
#error { color:#f87171; min-height:20px; font-size:14px; }
.aviso { text-align:center; color:var(--tenue); padding:40px 10px; }
[hidden] { display:none !important; }
</style>
</head>
<body>
<header>
  <div class="logo">G</div>
  <div class="titulo"><b id="nombre">GlobTune</b><small><span id="punto" class="punto"></span><span id="conexion">Conectando…</span></small></div>
  <div id="hora"></div>
</header>
<nav id="bancos"></nav>
<main><div id="pads"></div></main>
<section id="musica" hidden>
  <div class="datos"><b id="m_pista"></b><small id="m_detalle"></small><div class="barra"><i id="m_barra"></i></div></div>
  <button id="m_pausa" aria-label="Reproducir o pausar">II</button>
  <button id="m_sig" aria-label="Siguiente canción">&raquo;</button>
</section>
<footer>
  <button id="go"><span>GO</span><small id="cue">Secuencia vacía</small></button>
  <button id="pausa">Pausar todo</button>
  <button id="stop">DETENER TODO</button>
</footer>
<div id="entrar" hidden>
  <div class="logo">G</div>
  <h1>GlobTune</h1>
  <p>Escribe el PIN que aparece en GlobTune, en Ajustes &rsaquo; Control remoto.</p>
  <input id="pin" inputmode="numeric" pattern="[0-9]*" maxlength="8" autocomplete="one-time-code">
  <button id="boton_entrar">Entrar</button>
  <div id="error"></div>
</div>
<script>
"use strict";
const $ = (s) => document.querySelector(s);
let token = localStorage.getItem("gt_token") || "";
let estructura = null, version = -1, banco = +(localStorage.getItem("gt_banco") || 0), fallos = 0;
let elementos = {};

function tiempo(s) {
  s = Math.max(0, Math.round(s));
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
}

async function api(ruta, cuerpo) {
  const op = { headers: { "X-Token": token } };
  if (cuerpo !== undefined) {
    op.method = "POST";
    op.headers["Content-Type"] = "application/json";
    op.body = JSON.stringify(cuerpo);
  }
  const r = await fetch(ruta, op);
  if (r.status === 401) { pedirPin(); throw new Error("pin"); }
  if (!r.ok) throw new Error("http " + r.status);
  return r.json();
}

function pedirPin(mensaje) {
  token = "";
  localStorage.removeItem("gt_token");
  $("#entrar").hidden = false;
  $("#error").textContent = mensaje || "";
  setTimeout(() => $("#pin").focus(), 50);
}

async function entrar(pin) {
  $("#error").textContent = "";
  try {
    const r = await fetch("/api/entrar", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify({ pin: pin }) });
    const d = await r.json();
    if (d.token) {
      token = d.token;
      localStorage.setItem("gt_token", token);
      $("#entrar").hidden = true;
      version = -1;
      return;
    }
    pedirPin(d.error || "No se pudo entrar");
  } catch (e) {
    pedirPin("Sin conexión con GlobTune");
  }
}

function accion(nombre, id) {
  if (navigator.vibrate) navigator.vibrate(12);
  api("/api/accion", { accion: nombre, id: id || "" }).catch(() => {});
}

function pintarBancos() {
  const nav = $("#bancos");
  nav.innerHTML = "";
  estructura.bancos.forEach((b, i) => {
    const boton = document.createElement("button");
    boton.textContent = (i + 1) + ". " + b.nombre;
    if (i === banco) boton.className = "sel";
    boton.onclick = () => { banco = i; localStorage.setItem("gt_banco", i); pintarBancos(); pintarPads(); };
    nav.appendChild(boton);
  });
  nav.hidden = estructura.bancos.length < 2;
}

function pintarPads() {
  const caja = $("#pads");
  caja.innerHTML = "";
  elementos = {};
  const b = estructura.bancos[banco];
  if (!b) { caja.innerHTML = '<div class="aviso">El espectáculo no tiene bancos</div>'; return; }
  const ancho = caja.clientWidth || window.innerWidth - 28;
  const cabe = Math.max(2, Math.floor((ancho + 8) / 84));
  const completa = b.columnas <= cabe;   // si entra, la misma grilla que en la computadora
  const columnas = completa ? b.columnas : cabe;
  caja.style.gridTemplateColumns = "repeat(" + columnas + ", 1fr)";
  const porPos = {};
  b.pads.forEach((p) => { porPos[p.pos] = p; });
  const lugares = completa ? b.columnas * b.filas : 0;
  const lista = completa ? Array.from({ length: lugares }, (_, i) => porPos[i] || null)
                         : b.pads.slice().sort((x, y) => x.pos - y.pos);
  if (!b.pads.length) { caja.innerHTML = '<div class="aviso">Este banco no tiene pads</div>'; return; }
  lista.forEach((p) => {
    const div = document.createElement("div");
    if (!p) { div.className = "pad vacio"; caja.appendChild(div); return; }
    div.className = "pad";
    div.style.setProperty("--c", p.color);
    div.innerHTML = (p.tecla ? '<span class="tecla"></span>' : "") +
      '<span class="nombre"></span><span class="tiempo"></span><span class="barra"><i></i></span>';
    div.querySelector(".nombre").textContent = p.nombre;
    if (p.tecla) div.querySelector(".tecla").textContent = p.tecla;
    let largo = null, detenido = false;
    div.addEventListener("pointerdown", () => {
      div.classList.add("toque");
      detenido = false;
      largo = setTimeout(() => { detenido = true; accion("detener", p.id); }, 650);
    });
    const soltar = (disparar) => {
      div.classList.remove("toque");
      clearTimeout(largo);
      if (disparar && !detenido) accion("disparar", p.id);
      detenido = true;
    };
    div.addEventListener("pointerup", () => soltar(true));
    div.addEventListener("pointerleave", () => soltar(false));
    div.addEventListener("pointercancel", () => soltar(false));
    div.addEventListener("contextmenu", (e) => e.preventDefault());
    caja.appendChild(div);
    elementos[p.id] = { div: div, barra: div.querySelector(".barra i"), tiempo: div.querySelector(".tiempo") };
  });
}

function pintarEstado(e) {
  for (const id in elementos) {
    const el = elementos[id], s = e.sonando[id];
    el.div.classList.toggle("sonando", !!s && s.e !== "pausada");
    el.div.classList.toggle("pausado", !!s && s.e === "pausada");
    if (s) {
      el.barra.style.width = (s.p * 100).toFixed(1) + "%";
      el.tiempo.textContent = "-" + tiempo(s.r);
    }
  }
  const go = $("#go");
  if (e.cue) {
    $("#cue").textContent = e.cue.numero + ". " + e.cue.nombre;
    go.disabled = false;
  } else {
    $("#cue").textContent = e.hay_cues ? "Fin de la secuencia" : "Secuencia vacía";
    go.disabled = !e.hay_cues;
  }
  $("#pausa").classList.toggle("activa", !!e.pausa);
  $("#pausa").textContent = e.pausa ? "Reanudar" : "Pausar todo";
  const m = e.musica;
  $("#musica").hidden = !m;
  if (m) {
    $("#m_pista").textContent = m.pista;
    $("#m_detalle").textContent = m.lista + (m.pausada ? " · en pausa" : m.atenuada ? " · atenuada" : "");
    $("#m_barra").style.width = (m.progreso * 100).toFixed(1) + "%";
    $("#m_pausa").innerHTML = m.pausada ? "&#9654;" : "II";
  }
  $("#hora").textContent = e.hora || "";
}

async function ciclo() {
  if (token) {
    try {
      const e = await api("/api/estado");
      if (e.version !== version) {
        estructura = await api("/api/espectaculo");
        version = estructura.version;
        $("#nombre").textContent = estructura.nombre || "GlobTune";
        if (banco >= estructura.bancos.length) banco = 0;
        pintarBancos();
        pintarPads();
      }
      pintarEstado(e);
      fallos = 0;
      $("#punto").className = "punto";
      $("#conexion").textContent = "Conectado";
    } catch (err) {
      if (String(err.message) !== "pin") {
        fallos++;
        $("#punto").className = "punto mal";
        $("#conexion").textContent = "Sin conexión, reintentando…";
      }
    }
  }
  setTimeout(ciclo, fallos ? Math.min(2000, 400 * fallos) : 350);
}

$("#go").onclick = () => accion("go");
$("#stop").onclick = () => accion("detener_todo");
$("#pausa").onclick = () => accion("pausar_todo");
$("#m_pausa").onclick = () => accion("musica_pausar");
$("#m_sig").onclick = () => accion("musica_siguiente");
$("#boton_entrar").onclick = () => entrar($("#pin").value.trim());
$("#pin").addEventListener("keydown", (e) => { if (e.key === "Enter") entrar($("#pin").value.trim()); });
window.addEventListener("resize", () => { if (estructura) pintarPads(); });

const enlace = location.hash.match(/pin=(\d+)/);
if (enlace) {
  history.replaceState(null, "", location.pathname);
  entrar(enlace[1]);
} else if (!token) {
  pedirPin();
}
ciclo();
</script>
</body>
</html>
"""
