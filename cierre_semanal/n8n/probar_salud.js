// probar_salud.js - Corre los nodos Code de salud_recepcion.json fuera de n8n (etapa 6, F5), con un reloj de mentira.
//   node cierre_semanal/n8n/probar_salud.js            la forma del flujo, el token, los dos modos y los casos de casos_salud.json
//   node cierre_semanal/n8n/probar_salud.js --traza    además imprime «TRAZA {...}»: lo que decidió en cada paso, para que
//                                                      banco_vigilante_salud.py lo compare con juez_salud.py (el mismo juicio en Python)
// Los casos: ok, alerta, alerta resuelta, silencio, silencio fuera de horario, vuelve, la misma alerta tres veces seguidas (sale
// una vez), una alerta que dura un solo latido (no sale), el cierre parado, y los bordes (ver casos_salud.json).
const fs = require('fs');
const path = require('path');
const { armar } = require('./armar_salud.js');

const crudo = fs.readFileSync(path.join(__dirname, 'salud_recepcion.json'), 'utf8').replace(/\r\n/g, '\n');
const flujo = JSON.parse(crudo);
const casos = JSON.parse(fs.readFileSync(path.join(__dirname, 'casos_salud.json'), 'utf8'));
let fallas = 0;
function debe(cond, msg) { console.log((cond ? '  ok  ' : '  FALLO: ') + msg); if (!cond) fallas++; }
const nodo = nombre => flujo.nodes.find(n => n.name === nombre);

console.log('-- La forma del flujo --');
debe(crudo === JSON.stringify(armar(), null, 2) + '\n', 'salud_recepcion.json está al día con sus cuatro .js (si no: node cierre_semanal/n8n/armar_salud.js)');
const nombres = flujo.nodes.map(n => n.name);
const esperados = ['Latido de la PC', 'Cada 5 minutos', 'Parámetros', '¿Consulta directa?', 'Consultar /salud', 'Juzgar', '¿Vino de la PC?', 'Responder a la PC',
  'Mensajes', 'Telegram (sendMessage / editMessageText)', 'Anotar los ID'];
debe(esperados.every(n => nombres.includes(n)) && nombres.length === esperados.length, 'los 11 nodos: el latido de la PC, el reloj, los parámetros, la consulta directa, el juicio y Telegram');
const webhook = nodo('Latido de la PC'), reloj = nodo('Cada 5 minutos');
debe(webhook.parameters.httpMethod === 'POST' && webhook.parameters.responseMode === 'responseNode' && webhook.parameters.path === 'salud-recepcion',
  'el webhook del latido es POST y responde desde un nodo (200, o 401 con el token malo)');
debe(reloj.type === 'n8n-nodes-base.scheduleTrigger' && reloj.parameters.rule.interval[0].field === 'minutes' && reloj.parameters.rule.interval[0].minutesInterval === 5,
  'el reloj de n8n corre cada 5 minutos');
debe(!flujo.nodes.some(n => n.type === 'n8n-nodes-base.telegramTrigger'), 'sin disparador de Telegram: no le quita el suyo a ningún bot (solo manda y edita)');
debe(!flujo.nodes.some(n => n.type === 'n8n-nodes-base.wait'), 'no hay Wait: lo que recuerda está en los datos del flujo');
for (const [desde, c] of Object.entries(flujo.connections)) {
  for (const rama of c.main) for (const dest of rama) debe(nombres.includes(dest.node), 'conexión ' + desde + ' → ' + dest.node);
}
debe(!/[0-9]{6,}:[A-Za-z0-9_-]{30,}/.test(crudo) && !/[0-9]{1,3}(\.[0-9]{1,3}){3}/.test(crudo) && !/TOKEN\s*=\s*['"][^'"]+/.test(crudo),
  'el flujo no lleva tokens, claves ni direcciones: salen de las variables de n8n');
const tg = nodo('Telegram (sendMessage / editMessageText)'), consulta = nodo('Consultar /salud');
debe(/AUDITORIA_BOT_TOKEN/.test(tg.parameters.url) && tg.parameters.options.response.response.neverError === true,
  'Telegram sale por el bot de auditoría (AUDITORIA_BOT_TOKEN) y devuelve el cuerpo aunque conteste 400');
debe(consulta.parameters.url === '={{ $json.P.url_salud }}' && /RECEPCION_API_CLAVE/.test(JSON.stringify(consulta.parameters.headerParameters))
  && consulta.onError === 'continueRegularOutput', 'la consulta directa usa url_salud de los parámetros y la clave de n8n, y si no contesta el flujo sigue');

// ── Correr un nodo Code con el reloj de mentira ─────────────────────────────
function correr(nombre, items, ctx) {
  class Fecha extends Date {
    constructor(...a) { if (a.length) super(...a); else super(ctx.reloj); }
    static now() { return ctx.reloj; }
  }
  const $input = { all: () => items, first: () => items[0] };
  const $ = n => ({ all: () => ctx.previos[n] || [], first: () => (ctx.previos[n] || [])[0] });
  const salida = new Function('$input', '$env', '$getWorkflowStaticData', '$', 'Date', nodo(nombre).parameters.jsCode)($input, ctx.env, () => ctx.estatico, $, Fecha);
  ctx.previos[nombre] = salida;
  return salida;
}
function expr(texto, $json) { return new Function('$json', 'return (' + texto.replace(/^=\{\{/, '').replace(/\}\}$/, '') + ');')($json); }
function mezclar(a, b) {
  if (!b) return JSON.parse(JSON.stringify(a));
  const out = JSON.parse(JSON.stringify(a));
  for (const k of Object.keys(b)) {
    out[k] = (b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && out[k] && typeof out[k] === 'object') ? mezclar(out[k], b[k]) : JSON.parse(JSON.stringify(b[k]));
  }
  return out;
}
const TOKEN = 'secreto-salud';
const ENV = { N8N_SALUD_TOKEN: TOKEN };
const aMs = local => Date.parse(local + ':00-04:00');
const dos = n => (n < 10 ? '0' : '') + n;
function aLocal(ms) { const t = new Date(ms - 4 * 3600000); return t.getUTCFullYear() + '-' + dos(t.getUTCMonth() + 1) + '-' + dos(t.getUTCDate()) + 'T' + dos(t.getUTCHours()) + ':' + dos(t.getUTCMinutes()); }

function latidoDe(ev, ms) {
  const L = { ok: ev.ok !== undefined ? ev.ok : !(ev.alertas && ev.alertas.length), alertas: ev.alertas || [], hora: new Date(ms).toISOString() };
  if (!ev.sin_destinos) L.destinos = ev.destinos || casos.destinos;
  L.habil = ev.habil !== undefined ? ev.habil : true;
  if (ev.proximo_habil) L.proximo_habil = ev.proximo_habil;
  if (ev.cierre) {
    const c = {};
    for (const k of ['completa', 'corta']) {
      const v = ev.cierre[k];
      c[k] = (v === null || v === undefined) ? null : new Date(typeof v === 'object' ? ms - v.hace * 60000 : aMs(v)).toISOString();
    }
    c.completa_codigo = ev.cierre.codigo !== undefined ? ev.cierre.codigo : 0;
    L.cierre = c;
  }
  return L;
}

function expandir(eventos) {
  const out = [];
  eventos.forEach((ev, orden) => {
    if (ev.en) out.push({ ev, ms: aMs(ev.en), orden });
    else for (let ms = aMs(ev.desde); ms <= aMs(ev.hasta); ms += ev.cada_min * 60000) out.push({ ev, ms, orden });
  });
  return out.sort((a, b) => a.ms - b.ms || a.orden - b.orden);
}

function unPaso(ctx, sobre, ev, ms) {
  ctx.reloj = ms;
  ctx.previos = {};
  const entrada = ev.tipo === 'latido' ? [{ json: { headers: { 'x-cierre-token': TOKEN }, body: latidoDe(ev, ms) } }] : [{ json: { timestamp: new Date(ms).toISOString() } }];
  const conP = correr('Parámetros', entrada, ctx).map(i => ({ json: Object.assign({}, i.json, { P: mezclar(i.json.P, sobre) }) }));
  ctx.previos['Parámetros'] = conP;
  const directa = expr(nodo('¿Consulta directa?').parameters.conditions.boolean[0].value1, conP[0].json) === true;
  let aJuzgar = conP;
  if (ev.tipo === 'salud') {
    if (!directa) throw new Error('un evento «salud» solo existe en modo directo');
    aJuzgar = [{ json: ev.salud === null ? { error: { message: 'connect ECONNREFUSED' } } : ev.salud }];
  } else if (directa) throw new Error('en modo directo el tic consulta /salud: el caso tiene que traer un evento «salud»');
  const sal = correr('Juzgar', aJuzgar, ctx)[0].json;
  const acciones = sal.acciones || [];
  const ids = [];
  let cuerpos = [];
  if (acciones.length) {
    const items = correr('Mensajes', [{ json: sal }], ctx);
    cuerpos = items.map(i => i.json);
    const respuestas = items.map(i => {
      if (ev.telegram === 'falla') { ids.push(null); return { json: { ok: false, error_code: 400, description: 'Bad Request: chat not found' } }; }
      if (i.json.metodo === 'sendMessage') { ctx.envios += 1; ids.push('m' + ctx.envios); return { json: { ok: true, result: { message_id: ctx.envios } } }; }
      ids.push('m' + i.json.cuerpo.message_id);
      return { json: { ok: true, result: { message_id: i.json.cuerpo.message_id } } };
    });
    correr('Anotar los ID', respuestas, ctx);
  }
  return { sal, acciones, ids, cuerpos };
}

console.log('\n-- El token y los dos modos --');
{
  const ctx = { env: ENV, estatico: {}, envios: 0, previos: {}, reloj: aMs('2026-11-11T10:00') };
  const malo = correr('Juzgar', [{ json: { headers: { 'x-cierre-token': 'otro' }, body: { ok: false, alertas: ['x'] }, P: {} } }], Object.assign(ctx, { previos: { 'Parámetros': correr('Parámetros', [{ json: {} }], ctx) } }))[0].json;
  const resp = nodo('Responder a la PC').parameters;
  debe(malo.ok === false && malo.error === 'token' && malo.acciones.length === 0 && JSON.stringify(ctx.estatico.salud) === '{}', 'con el token malo no se juzga ni se guarda nada');
  debe(expr(resp.options.responseCode, malo) === 401 && expr(resp.options.responseCode, { ok: true }) === 200, 'la PC recibe 401 con el token malo y 200 con el bueno');
  debe(expr(nodo('¿Vino de la PC?').parameters.conditions.string[0].value1, malo) === 'latido', 'solo lo que vino de la PC se le contesta (el tic no tiene a quién)');
  const sinToken = correr('Juzgar', [{ json: { headers: {}, body: {}, P: {} } }], Object.assign(ctx, { env: {} }))[0].json;
  debe(sinToken.ok === false, 'si n8n no tiene N8N_SALUD_TOKEN, no acepta ningún latido');
  const P0 = correr('Parámetros', [{ json: {} }], ctx)[0].json.P;
  const si = nodo('¿Consulta directa?').parameters.conditions.boolean[0].value1;
  debe(P0.modo === 'empujado' && expr(si, { P: P0 }) === false, 'de fábrica el modo es «empujado»: el tic no consulta /salud');
  debe(expr(si, { P: Object.assign({}, P0, { modo: 'directo' }) }) === true && expr(si, { P: Object.assign({}, P0, { modo: 'directo' }), body: {} }) === false,
    'con modo «directo» el tic consulta /salud, y el latido de la PC sigue yendo al juicio: cambiar de modo es solo ese parámetro');
  const codigos = flujo.nodes.filter(n => n.type === 'n8n-nodes-base.code').map(n => n.name + ': ' + (n.parameters.jsCode.match(/'directo'/g) || []).length).join(' · ');
  debe(!/'directo'/.test(nodo('Mensajes').parameters.jsCode + nodo('Anotar los ID').parameters.jsCode), 'el modo solo se mira en los parámetros, en la bifurcación y en el juicio (' + codigos + ')');
}

console.log('\n-- Los casos --');
const traza = { parametros: null, casos: [] };
{
  const ctx = { env: ENV, estatico: {}, envios: 0, previos: {}, reloj: 0 };
  traza.parametros = correr('Parámetros', [{ json: {} }], ctx)[0].json.P;
}
for (const caso of casos.casos) {
  const ctx = { env: ENV, estatico: {}, envios: 0, previos: {}, reloj: 0 };
  const malos = [];
  const pasos = [];
  for (const { ev, ms } of expandir(caso.eventos)) {
    let r;
    try { r = unPaso(ctx, caso.parametros, ev, ms); } catch (e) { malos.push(aLocal(ms) + ': ' + e.message); break; }
    pasos.push({ en: aLocal(ms), tipo: ev.tipo, acciones: r.acciones });
    const espera = ev.espera || [];
    if (r.acciones.length !== espera.length) { malos.push(aLocal(ms) + ': salieron ' + r.acciones.length + ' acciones y se esperaban ' + espera.length); continue; }
    espera.forEach((x, i) => {
      const a = r.acciones[i], cuerpo = r.cuerpos[i];
      const dice = [];
      if (a.metodo !== x.metodo) dice.push('método ' + a.metodo);
      if (a.chat !== x.chat) dice.push('chat ' + a.chat);
      if (x.suena !== undefined && a.suena !== x.suena) dice.push('suena ' + a.suena);
      if (x.mensaje !== undefined && r.ids[i] !== x.mensaje) dice.push('mensaje ' + r.ids[i]);
      for (const t of x.contiene || []) if (!a.texto.includes(t)) dice.push('falta «' + t + '»');
      for (const t of x.no_contiene || []) if (a.texto.includes(t)) dice.push('sobra «' + t + '»');
      if (cuerpo.cuerpo.parse_mode !== 'HTML' || cuerpo.cuerpo.disable_web_page_preview !== true || String(cuerpo.cuerpo.chat_id) !== a.chat) dice.push('cuerpo de Telegram');
      if (a.metodo === 'sendMessage' && cuerpo.cuerpo.disable_notification !== (a.suena === false)) dice.push('sonido en el cuerpo');
      if (a.metodo === 'editMessageText' && typeof cuerpo.cuerpo.message_id !== 'number') dice.push('ID a editar');
      if (a.texto.length > 4096) dice.push('largo');
      if (dice.length) malos.push(aLocal(ms) + ' #' + (i + 1) + ': ' + dice.join(', ') + ' · «' + a.texto.replace(/\n/g, ' ⏎ ') + '»');
    });
  }
  traza.casos.push({ nombre: caso.nombre, pasos: pasos, estado: ctx.estatico.salud || {} });
  debe(!malos.length, caso.nombre + (malos.length ? ' → ' + malos.join(' | ') : ''));
}
debe(casos.casos.length >= 20, casos.casos.length + ' casos corridos');

if (process.argv.includes('--traza')) console.log('TRAZA ' + JSON.stringify(traza));
console.log('\n=== FLUJO DE SALUD: ' + (fallas ? fallas + ' FALLOS' : 'todo pasa') + ' ===');
process.exit(fallas ? 1 : 0);
