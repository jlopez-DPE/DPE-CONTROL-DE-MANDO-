// probar_flujo_auditoria.js - Corre los nodos Code de avisos_auditoria.json fuera de n8n (etapa 6, F3; un bot, un disparador: 11/11/2026).
//   node cierre_semanal/n8n/probar_flujo_auditoria.js
// 1. La forma: los 11 nodos que se pegan en el flujo del cierre, sin disparador de Telegram propio, sin tokens y al día con sus .js.
// 2. Lo que manda la PC: enviar, editar, borrar, silenciar, token malo, chat malo, y el buzón que recoge y queda vacío.
// 3. LOS DOS TIPOS DE BOTÓN, con los nodos ya cableados como quedan en n8n (armarIntegrado): un solo disparador que va a la rama de
//    auditoría y, por el filtro «Solo lo del cierre», a la rama que hoy contesta el paquete. Los botones del paquete llegan a su rama
//    tal cual y auditoría no los toca; los de auditoría («aud:…») no llegan a la rama del cierre; /start llega a los dos lados.
const fs = require('fs');
const path = require('path');
const { armar, armarIntegrado, DISPARADOR, RAMA_DEL_CIERRE, FILTRO, TOQUE } = require('./armar_auditoria.js');

const flujo = JSON.parse(fs.readFileSync(path.join(__dirname, 'avisos_auditoria.json'), 'utf8'));
let fallas = 0;
function debe(cond, msg) { console.log((cond ? '  ok  ' : '  FALLO: ') + msg); if (!cond) fallas++; }

console.log('-- 1. La forma --');
debe(JSON.stringify(flujo) === JSON.stringify(armar()), 'avisos_auditoria.json está al día con auditoria_validar.js, auditoria_toque.js y auditoria_filtro.js (si no: node armar_auditoria.js)');
const nombres = flujo.nodes.map(n => n.name);
const esperados = ['Auditoría · webhook de la PC', 'Auditoría · validar token y armar', 'Auditoría · ¿token válido?', 'Auditoría · ¿Telegram o buzón?',
  'Auditoría · Telegram (enviar / editar / borrar)', 'Auditoría · responder con el ID del mensaje', 'Auditoría · responder el buzón', 'Auditoría · rechazar (401)',
  TOQUE, 'Auditoría · contestar el toque', FILTRO];
debe(esperados.every(n => nombres.includes(n)) && nombres.length === esperados.length, 'los 11 nodos: el webhook de la PC, la rama del toque y el filtro');
debe(!flujo.nodes.some(n => n.type === 'n8n-nodes-base.telegramTrigger'),
  'NO trae disparador de Telegram: un bot tiene uno solo y es el del flujo del cierre (importado aparte le quitaría el bot)');
const webhook = flujo.nodes.find(n => n.type === 'n8n-nodes-base.webhook');
debe(webhook.parameters.httpMethod === 'POST' && webhook.parameters.responseMode === 'responseNode' && webhook.parameters.path === 'avisos-auditoria',
  'el webhook de la PC es POST, en su propia ruta, y responde desde un nodo (el ID del mensaje o el buzón)');
debe(!flujo.nodes.some(n => n.type === 'n8n-nodes-base.wait'), 'no hay Wait: n8n no recuerda ni escala');
debe(!flujo.connections[FILTRO] && !Object.values(flujo.connections).some(c => c.main.some(r => r.some(d => d.node === FILTRO || d.node === TOQUE))),
  'el filtro y la rama del toque vienen sueltos: se conectan a mano al disparador del flujo del cierre');
for (const [desde, c] of Object.entries(flujo.connections)) {
  for (const rama of c.main) for (const dest of rama) debe(nombres.includes(dest.node), 'conexión ' + desde + ' → ' + dest.node);
}
const texto = JSON.stringify(flujo);
debe(!/\d{6,}:[A-Za-z0-9_-]{30,}/.test(texto) && !/N8N_AUDITORIA_TOKEN\s*=\s*['"][^'"]+/.test(texto), 'el flujo no lleva ningún token: salen de las variables de n8n');
debe(flujo.nodes.filter(n => n.type === 'n8n-nodes-base.httpRequest').every(n => n.parameters.options.response.response.neverError === true
  && /AUDITORIA_BOT_TOKEN/.test(n.parameters.url)), 'los nodos de Telegram usan AUDITORIA_BOT_TOKEN y devuelven el cuerpo aunque Telegram conteste 400');

// Los datos del flujo: el del cierre ya guarda ahí su paquete y qué página ve cada chat. Auditoría no puede tocarlos.
const DEL_CIERRE = { paquete: { 'todos/resumen': 'el pulso de las 10:25' }, chats: { 5551: { seccion: 'compras', pagina: 2 } } };
const estatico = JSON.parse(JSON.stringify(DEL_CIERRE));
function correrCode(nodo, items, env) {
  const $input = { all: () => items, first: () => items[0] };
  return new Function('$input', '$env', '$getWorkflowStaticData', nodo.parameters.jsCode)($input, env || {}, () => estatico);
}
function code(nombre, items, env) {
  return correrCode(flujo.nodes.find(n => n.name === nombre), items, env).map(x => x.json);
}
const ENV = { N8N_AUDITORIA_TOKEN: 'secreto-1' };
const desdePC = (cuerpos, token) => cuerpos.map(b => ({ json: { headers: { 'x-cierre-token': token }, body: b } }));
const VALIDAR = 'Auditoría · validar token y armar';

console.log('\n-- 2. La PC manda, edita y borra --');
const enviar = { tipo: 'enviar', chat: '5551', texto: '🔴 <b>Factura repetida</b>\nH46-0003', suena: true,
  botones: [{ texto: 'Ver la recepción', url: 'http://servicio/exp/abc' }, { texto: 'Revisado', accion: 'revisado', datos: '41' }] };
const r = code(VALIDAR, desdePC([enviar, { ...enviar, suena: false }, { tipo: 'editar', chat: '5551', mensaje_id: '43', texto: '✓ resuelto · 11:02', botones: [] },
  { tipo: 'borrar', chat: '5553', mensaje_id: '44' }, { tipo: 'enviar', chat: '@alguien', texto: 'x' }, { tipo: 'otro', chat: '5551' },
  { ...enviar, botones: [{ texto: 'Largo', accion: 'revisado', datos: '9'.repeat(80) }] }], 'secreto-1'), ENV);
debe(r[0].ok && r[0].accion === 'telegram' && r[0].metodo === 'sendMessage' && r[0].cuerpo.chat_id === '5551' && r[0].cuerpo.parse_mode === 'HTML'
  && r[0].cuerpo.disable_notification === false, 'enviar → sendMessage con el chat, HTML y sonido');
debe(JSON.stringify(r[0].cuerpo.reply_markup.inline_keyboard) === JSON.stringify([[{ text: 'Ver la recepción', url: 'http://servicio/exp/abc' }], [{ text: 'Revisado', callback_data: 'aud:revisado:41' }]]),
  'los botones: el enlace como URL y [Revisado] como callback «aud:revisado:41» (todo botón de auditoría sale con «aud:»)');
debe(r[6].cuerpo.reply_markup.inline_keyboard[0][0].callback_data.length === 64 && r[6].cuerpo.reply_markup.inline_keyboard[0][0].callback_data.startsWith('aud:revisado:'),
  'el dato del botón nunca pasa de los 64 caracteres que acepta Telegram');
debe(r[1].cuerpo.disable_notification === true, 'suena: false → disable_notification');
debe(r[0].cuerpo.disable_web_page_preview === true, 'sin vista previa de enlaces: el cierre de control (F4) lleva los enlaces dentro del texto');
debe(r[2].metodo === 'editMessageText' && r[2].cuerpo.message_id === 43 && JSON.stringify(r[2].cuerpo.reply_markup.inline_keyboard) === '[]',
  'editar → editMessageText con el ID y sin botones');
debe(r[3].metodo === 'deleteMessage' && r[3].cuerpo.message_id === 44 && r[3].cuerpo.chat_id === '5553', 'borrar → deleteMessage');
debe(!r[4].ok && r[4].error === 'chat' && !r[5].ok && r[5].error === 'tipo', 'un chat que no es número o un tipo desconocido se rechazan');
const malo = code(VALIDAR, desdePC([enviar], 'otro'), ENV);
debe(!malo[0].ok && malo[0].accion === 'rechazo' && malo[0].error === 'token', 'con el token equivocado, rechazo (401)');
const sinVar = code(VALIDAR, desdePC([enviar], ''), {});
debe(!sinVar[0].ok, 'sin N8N_AUDITORIA_TOKEN en n8n no pasa nada');

// ── 3. Los dos tipos de botón, por el cableado de verdad ────────────────────
// Un corredor mínimo de n8n: sigue las conexiones desde el disparador. Un nodo Code corre su código; uno que devuelve vacío corta
// la rama (como en n8n); la rama del cierre (de mentira) y los nodos de Telegram solo anotan lo que les llega.
const integrado = armarIntegrado();
function llegar(updates) {
  const llego = {};
  const items = updates.map(u => ({ json: u }));
  function seguir(nombre, entrada) {
    for (const rama of ((integrado.connections[nombre] || {}).main || [])) {
      for (const dest of rama) {
        const nodo = integrado.nodes.find(n => n.name === dest.node);
        let salida = entrada;
        if (nodo.type === 'n8n-nodes-base.code') salida = correrCode(nodo, entrada, ENV);
        (llego[nodo.name] = llego[nodo.name] || []).push(...(nodo.type === 'n8n-nodes-base.code' ? salida : entrada));
        if (salida.length) seguir(nodo.name, salida);
      }
    }
  }
  seguir(DISPARADOR, items);
  return { items, cierre: llego[RAMA_DEL_CIERRE] || [], telegram: (llego['Auditoría · contestar el toque'] || []).map(x => x.json) };
}
const cb = (id, data, chat) => ({ update_id: 900 + Number(String(id).replace(/\D/g, '') || 0),
  callback_query: { id, data, from: { id: chat || 5551, first_name: 'Raúl', last_name: 'Patrón' }, message: { message_id: 77, chat: { id: chat || 5551 } } } });

console.log('\n-- 3. Los dos tipos de botón, con un solo disparador --');
debe(integrado.nodes.filter(n => n.type === 'n8n-nodes-base.telegramTrigger').length === 1
  && JSON.stringify(integrado.connections[DISPARADOR].main[0].map(d => d.node).sort()) === JSON.stringify([TOQUE, FILTRO].sort())
  && integrado.connections[FILTRO].main[0][0].node === RAMA_DEL_CIERRE,
  'el cableado: un solo disparador; va a «Auditoría · Revisado o /start» y a «Solo lo del cierre», y de ahí a la rama del paquete');

// (a) Los botones del paquete del cierre, como los manda hoy: cualquier dato que no empiece por «aud:».
const DEL_PAQUETE = ['todos/compras', 'a203/compras#2', 'a101/ventas', 'todos/mas', 'todos/resumen', 'compras', 'mas', 'resumen', 'f:a203', 'pagina:compras#3', 'revisado', 'auditoria/x', 'AUD:x'];
const a1 = llegar(DEL_PAQUETE.map((d, i) => cb('p' + i, d)));
debe(a1.cierre.length === DEL_PAQUETE.length && a1.cierre.every((it, i) => it === a1.items[i]),
  'los ' + DEL_PAQUETE.length + ' botones del paquete llegan a la rama del cierre, en el mismo orden y TAL CUAL (el mismo item, sin tocar)');
debe(a1.telegram.length === 0 && estatico.aud_buzon.length === 0, 'auditoría no los contesta ni los anota: los contesta la rama del cierre, como hoy');

// (b) El botón de auditoría.
const toque = cb('cb-1', 'aud:revisado:41');
const b1 = llegar([toque, toque]);
debe(b1.cierre.length === 0, '[Revisado] («aud:revisado:41») NO llega a la rama del cierre: «Buscar la sección» ni se entera');
debe(estatico.aud_buzon.length === 1 && estatico.aud_buzon[0].hallazgo_id === 41 && estatico.aud_buzon[0].usuario === 'Raúl Patrón' && estatico.aud_buzon[0].chat === '5551',
  'el toque queda en el buzón con el hallazgo, quién y su chat (el mismo toque dos veces, una sola vez)');
debe(b1.telegram.length === 2 && b1.telegram[0].metodo === 'answerCallbackQuery' && b1.telegram[0].cuerpo.callback_query_id === 'cb-1' && /Anotado/.test(b1.telegram[0].cuerpo.text),
  'y se le contesta el toque («Anotado»)');
const b2 = llegar([cb('cb-9', 'aud:otra:5'), cb('cb-10', 'aud:revisado:abc')]);
debe(b2.cierre.length === 0 && b2.telegram.length === 2 && b2.telegram.every(t => t.metodo === 'answerCallbackQuery' && /ya no está en uso/.test(t.cuerpo.text)) && estatico.aud_buzon.length === 1,
  'un botón «aud:» que el flujo no conoce tampoco llega al cierre: se contesta el toque y no se anota nada');

// (c) Los dos mezclados en la misma entrega, /start y el texto suelto.
const start = { update_id: 1, message: { message_id: 5, chat: { id: 7777 }, text: '/start' } };
const hola = { update_id: 2, message: { message_id: 6, chat: { id: 7777 }, text: 'hola' } };
const c1 = llegar([cb('m1', 'todos/compras'), cb('m2', 'aud:revisado:52', 6660), start, hola, cb('m3', 'a203/ventas#2')]);
debe(c1.cierre.length === 4 && c1.cierre[0] === c1.items[0] && c1.cierre[1] === c1.items[2] && c1.cierre[2] === c1.items[3] && c1.cierre[3] === c1.items[4],
  'mezclados: a la rama del cierre llegan los dos botones del paquete, /start y el texto (lo de siempre); el de auditoría, no');
debe(c1.telegram.length === 2 && c1.telegram[0].cuerpo.callback_query_id === 'm2' && c1.telegram[1].metodo === 'sendMessage'
  && /7777/.test(c1.telegram[1].cuerpo.text) && c1.telegram[1].cuerpo.chat_id === 7777,
  'auditoría contesta su botón y a /start le dice su número de chat; al texto suelto y a los botones del paquete, nada');
debe(estatico.aud_buzon.length === 2 && estatico.aud_buzon[1].hallazgo_id === 52 && estatico.aud_buzon[1].chat === '6660', 'el segundo [Revisado] también quedó en el buzón');
debe(JSON.stringify(estatico.paquete) === JSON.stringify(DEL_CIERRE.paquete) && JSON.stringify(estatico.chats) === JSON.stringify(DEL_CIERRE.chats)
  && JSON.stringify(Object.keys(estatico).sort()) === JSON.stringify(['aud_buzon', 'chats', 'paquete']),
  'lo que el flujo del cierre guarda en sus datos (el paquete, la página de cada chat) queda intacto: el buzón usa su propia llave, aud_buzon');
const solos = correrCode(integrado.nodes.find(n => n.name === FILTRO), [{ json: cb('s1', 'aud:revisado:1') }], ENV);
debe(Array.isArray(solos) && solos.length === 0, 'con solo un toque de auditoría el filtro devuelve vacío: la rama del cierre no corre');

console.log('\n-- La PC recoge el buzón --');
const buz = code(VALIDAR, desdePC([{ tipo: 'buzon' }], 'secreto-1'), ENV);
debe(buz[0].ok && buz[0].accion === 'buzon' && buz[0].revisados.length === 2 && buz[0].revisados[0].hallazgo_id === 41 && buz[0].revisados[1].hallazgo_id === 52,
  'la PC pide el buzón y recibe los dos toques');
const buz2 = code(VALIDAR, desdePC([{ tipo: 'buzon' }], 'secreto-1'), ENV);
debe(buz2[0].revisados.length === 0, 'el buzón queda vacío después de entregarlo');
const buzMalo = code(VALIDAR, desdePC([{ tipo: 'buzon' }], 'otro'), ENV);
debe(!buzMalo[0].ok, 'el buzón no se entrega sin el token');
debe(JSON.stringify(estatico.paquete) === JSON.stringify(DEL_CIERRE.paquete), 'y lo del cierre sigue intacto');

console.log('\n=== FLUJO DE AUDITORÍA: ' + (fallas ? fallas + ' FALLAS' : 'todo pasa') + ' ===');
process.exit(fallas ? 1 : 0);
