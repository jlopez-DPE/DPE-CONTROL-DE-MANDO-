// El juicio del latido (etapa 6, F5). Es el código del nodo «Juzgar» de salud_recepcion.json.
// El MISMO juicio está en Python (cierre_semanal/juez_salud.py) para el modo local del vigilante: los dos corren los casos
// de casos_salud.json y el banco compara lo que deciden. Si aquí cambia algo, allá tiene que cambiar igual.
//
// Entra un item: el latido de la PC (webhook), el tic de cada 5 minutos, o lo que contestó /salud (modo directo).
// Sale un item: {ok, origen, acciones: [{metodo, clave, chat, texto, suena, mensaje_id}]}.
// Reglas: una alerta sale con 2 latidos seguidos y se resuelve con 2 sin ella; abierta, no se repite; el silencio de más
// de 15 minutos en horario avisa y se resuelve con el primer latido; el cierre parado (la vuelta completa con más de 45
// minutos o la corta con más de 20) avisa. Nada de lo que sale lleva direcciones, claves ni el detalle de un error.
const MIN = 60000;
const TOPE_ALERTAS = 10;
const TOPE_TEXTO = 160;
const NO_RESPONDE = 'El servicio de recepción no responde';

function limpiar(texto) {
  let t = (texto === null || texto === undefined ? '' : String(texto)).split(/\s+/).filter(Boolean).join(' ');
  const corte = t.indexOf(': ');
  if (corte > 0) t = t.slice(0, corte);
  t = t.replace(/https?:\/\/[^\s]+/g, '(dirección)');
  t = t.replace(/[0-9]{6,}:[A-Za-z0-9_-]{20,}/g, '(clave)');
  t = t.replace(/[0-9]{1,3}(\.[0-9]{1,3}){3}(:[0-9]+)?/g, '(dirección)');
  t = t.replace(/[A-Za-z0-9_-]{24,}/g, '(clave)');
  return t.slice(0, TOPE_TEXTO).trim();
}

function clave(texto) {
  let t = limpiar(texto).toLowerCase();
  t = t.replace(/[0-9]+([.,][0-9]+)*/g, '#');
  t = t.replace(/s(?=$|[^a-z0-9áéíóúñü#])/g, '');
  return 'svc:' + t.split(/\s+/).filter(Boolean).join(' ');
}

function escapar(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function dos(n) { return (n < 10 ? '0' : '') + n; }
function local(ms, P) { return new Date(ms + P.utc_horas * 3600000); }
function fecha(ms, P) { const t = local(ms, P); return t.getUTCFullYear() + '-' + dos(t.getUTCMonth() + 1) + '-' + dos(t.getUTCDate()); }
function hm(ms, P) { const t = local(ms, P); return dos(t.getUTCHours()) + ':' + dos(t.getUTCMinutes()); }

function cuando(ms, ahora, P) {
  if (fecha(ms, P) === fecha(ahora, P)) return 'a las ' + hm(ms, P);
  const t = local(ms, P);
  return 'el ' + dos(t.getUTCDate()) + '/' + dos(t.getUTCMonth() + 1) + ' a las ' + hm(ms, P);
}

function duracion(ms) {
  const m = Math.floor((Math.max(ms, 0) + MIN / 2) / MIN);
  if (m < 60) return m + ' min';
  if (m < 1440) return m % 60 === 0 ? Math.floor(m / 60) + ' h' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min';
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60);
  return h === 0 ? d + ' d' : d + ' d ' + h + ' h';
}

function minutos(hhmm) { const p = String(hhmm).split(':'); return parseInt(p[0], 10) * 60 + parseInt(p[1], 10); }

function delDia(ms, P) {
  const t = local(ms, P);
  return [((t.getUTCDay() + 6) % 7) + 1, t.getUTCHours() * 60 + t.getUTCMinutes()];
}

function diaVigilado(ms, E, P) {
  const f = fecha(ms, P), ultimo = E.dia_ultimo, proximo = E.proximo_habil;
  if (ultimo && proximo && ultimo < f && f < proximo) return false;
  if (ultimo && f === ultimo && E.habil_hoy === false) return false;
  return true;
}

function enHorario(ms, horario, E, P, corrido) {
  const d = delDia(ms, P);
  if (P.horario.dias.indexOf(d[0]) < 0 || !diaVigilado(ms, E, P)) return false;
  return minutos(horario.desde) + (corrido || 0) <= d[1] && d[1] <= minutos(horario.hasta) + (corrido || 0);
}

function aMs(iso) {
  if (!iso || typeof iso !== 'string') return null;
  const s = iso.trim();
  if (!/(Z|[+-][0-9]{2}:[0-9]{2})$/.test(s)) return null;
  const t = Date.parse(s);
  return isNaN(t) ? null : Math.round(t);
}

function textoAbierta(k, a, P) {
  const cola = k.indexOf('svc:') === 0 ? ' · desde las ' + hm(a.desde, P) : '';
  return '🔴 <b>' + escapar(a.titulo) + '</b>\n' + escapar(a.detalle) + cola;
}

function textoResuelta(a, ahora, P) {
  return '<b>' + escapar(a.titulo) + '</b>\n' + escapar(a.detalle) + '\n✓ resuelto · ' + hm(ahora, P) + ' · duró ' + duracion(ahora - a.desde);
}

function destinosDe(E, P) {
  if (E.destinos && E.destinos.length) return E.destinos.slice();
  return (P.destinos_respaldo || []).slice();
}

function abrir(E, k, a, P, acc) {
  const destinos = destinosDe(E, P);
  if (!destinos.length) return false;       // todavía no se sabe a quién avisar: sigue pendiente
  a.abierta = true;
  a.mensajes = [];
  const texto = textoAbierta(k, a, P);
  for (const chat of destinos) acc.push({ metodo: 'sendMessage', clave: k, chat: String(chat), texto: texto, suena: true });
  return true;
}

function cerrar(E, k, ahora, P, acc) {
  const a = E.alertas[k];
  delete E.alertas[k];
  const texto = textoResuelta(a, ahora, P);
  for (const par of a.mensajes || []) acc.push({ metodo: 'editMessageText', clave: k, chat: String(par[0]), mensaje_id: String(par[1]), texto: texto, suena: false });
}

function recibir(E, L, ahora, P) {
  if (!E.ultimo || ahora - E.ultimo > P.silencio_min * MIN) E.racha_desde = ahora;
  E.ultimo = ahora;
  const destinos = [];
  for (const x0 of (Array.isArray(L.destinos) ? L.destinos : [])) {
    const x = String(x0).trim();
    if (x && destinos.indexOf(x) < 0) destinos.push(x);
  }
  if (destinos.length) E.destinos = destinos;
  E.dia_ultimo = fecha(ahora, P);
  E.habil_hoy = typeof L.habil === 'boolean' ? L.habil : null;
  E.proximo_habil = (typeof L.proximo_habil === 'string' && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(L.proximo_habil)) ? L.proximo_habil : null;
  const c = L.cierre;
  if (c && typeof c === 'object' && !Array.isArray(c)) {
    E.cierre = { completa: aMs(c.completa), corta: aMs(c.corta), completa_codigo: Number.isInteger(c.completa_codigo) ? c.completa_codigo : null };
  }
}

function alertasServicio(L) {
  if (!L || typeof L !== 'object' || Array.isArray(L)) return { 'svc:no responde': ['Falla en recepción', NO_RESPONDE] };
  const out = {};
  const lista = Array.isArray(L.alertas) ? L.alertas : [];
  for (const x of lista.slice(0, TOPE_ALERTAS)) {
    const detalle = limpiar(x);
    if (detalle) out[clave(x)] = ['Falla en recepción', detalle];
  }
  if (!Object.keys(out).length && L.ok === false) out['svc:sin detalle'] = ['Falla en recepción', 'El servicio avisa de una falla, sin detalle'];
  return out;
}

function alertasCierre(E, ahora, P) {
  const c = E.cierre;
  if (!c) return {};
  const out = {}, viejas = [];
  for (const par of [['completa', 'vuelta completa'], ['corta', 'vuelta corta']]) {
    const t = c[par[0]], cfg = P.cierre[par[0]];
    if (t === null || t === undefined) continue;          // nunca corrió (la corta sin programar): no se vigila
    const tope = cfg.max_min * MIN;
    if (!enHorario(ahora, cfg, E, P, cfg.max_min)) continue;
    if (ahora - (E.racha_desde === undefined || E.racha_desde === null ? ahora : E.racha_desde) < tope) continue;   // la PC acaba de volver
    if (ahora - t > tope) viejas.push('la última ' + par[1] + ' terminó ' + cuando(t, ahora, P) + ' (hace ' + duracion(ahora - t) + ')');
  }
  if (viejas.length) out['cierre'] = ['El cierre no está corriendo', viejas.join('; ')];
  const cod = c.completa_codigo;
  if (P.cierre.avisar_error && cod !== null && cod !== undefined && cod !== 0 && c.completa !== null && c.completa !== undefined) {
    out['cierre.error'] = ['El cierre terminó con error', 'la vuelta completa que terminó ' + cuando(c.completa, ahora, P) + ' salió con código ' + cod];
  }
  return out;
}

function contar(E, presentes, ahora, P, acc, esDelAmbito) {
  for (const k of Object.keys(presentes).sort()) {
    let a = E.alertas[k];
    if (!a) a = E.alertas[k] = { vistos: 0, ausentes: 0, desde: ahora, abierta: false, mensajes: [] };
    a.vistos += 1;
    a.ausentes = 0;
    if (!a.abierta) {
      a.titulo = presentes[k][0];
      a.detalle = presentes[k][1];
      if (a.vistos >= P.confirmar) abrir(E, k, a, P, acc);
    }
  }
  for (const k of Object.keys(E.alertas).sort()) {
    if (Object.prototype.hasOwnProperty.call(presentes, k) || !esDelAmbito(k)) continue;
    const a = E.alertas[k];
    a.ausentes += 1;
    if (!a.abierta) delete E.alertas[k];                   // se vio una vez y no volvió: no sale
    else if (a.ausentes >= P.resolver) cerrar(E, k, ahora, P, acc);
  }
}

function esServicio(k) { return k.indexOf('svc:') === 0; }
function esCierre(k) { return k === 'cierre' || k.indexOf('cierre.') === 0; }

function juzgar(E, evento, P) {
  const ahora = Math.round(evento.ahora);
  if (!E.alertas) E.alertas = {};
  const acc = [];
  const tipo = evento.tipo, directo = P.modo === 'directo';
  if (tipo === 'latido') {
    const L = (evento.latido && typeof evento.latido === 'object' && !Array.isArray(evento.latido)) ? evento.latido : {};
    recibir(E, L, ahora, P);
    if (!directo) {
      if (E.alertas['silencio']) cerrar(E, 'silencio', ahora, P, acc);        // volvió: se edita con cuánto duró
      const presentes = alertasServicio(L);
      Object.assign(presentes, alertasCierre(E, ahora, P));
      contar(E, presentes, ahora, P, acc, k => esServicio(k) || esCierre(k));
    }
  } else if (tipo === 'salud' && directo) {
    contar(E, alertasServicio(evento.latido), ahora, P, acc, esServicio);
    contar(E, alertasCierre(E, ahora, P), ahora, P, acc, esCierre);
  } else if (tipo === 'tic' && !directo) {
    if (E.ultimo && !E.alertas['silencio'] && ahora - E.ultimo > P.silencio_min * MIN && enHorario(ahora, P.horario, E, P, 0)) {
      const a = { vistos: 1, ausentes: 0, desde: E.ultimo, abierta: false, mensajes: [], titulo: 'Sin señal de recepción',
        detalle: 'El servicio no responde o la PC está apagada · último latido ' + cuando(E.ultimo, ahora, P) };
      if (abrir(E, 'silencio', a, P, acc)) E.alertas['silencio'] = a;
    }
  }
  return acc;
}

// ── El nodo ─────────────────────────────────────────────────────────────────
const P = $('Parámetros').first().json.P;
const datos = $getWorkflowStaticData('global');
if (!datos.salud) datos.salud = {};
const E = datos.salud;
const j = $input.first().json || {};
const ahora = Date.now();
let origen, evento;
if (j.headers && j.body !== undefined) {
  origen = 'latido';
  const esperado = $env.N8N_SALUD_TOKEN || '';
  const token = j.headers['x-cierre-token'] || j.headers['X-Cierre-Token'] || '';
  if (!esperado || token !== esperado) return [{ json: { ok: false, origen: origen, error: 'token', acciones: [] } }];
  evento = { tipo: 'latido', ahora: ahora, latido: j.body };
} else if (j.P) {
  origen = 'tic';
  evento = { tipo: 'tic', ahora: ahora };
} else {
  origen = 'salud';
  evento = { tipo: 'salud', ahora: ahora, latido: (typeof j.ok === 'boolean' && !j.error) ? j : null };
}
const acciones = juzgar(E, evento, P);
return [{ json: { ok: true, origen: origen, acciones: acciones, abiertas: Object.keys(E.alertas || {}).filter(k => E.alertas[k].abierta).sort() } }];
