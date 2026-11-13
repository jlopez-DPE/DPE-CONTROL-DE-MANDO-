// probar_flujo.js - Corre el nodo Code de avisos_recepcion.json fuera de n8n, con paquetes como los manda SalidaN8n.
//   node turnos/n8n/probar_flujo.js
// Comprueba la forma del flujo (nodos y conexiones) y lo que el nodo Code produce para enviar, editar, borrar, silenciar,
// adjuntar (sendDocument y correo con adjuntos), correo y token malo (etapa 5).
const fs = require('fs');
const path = require('path');

const flujo = JSON.parse(fs.readFileSync(path.join(__dirname, 'avisos_recepcion.json'), 'utf8'));
let fallas = 0;
function debe(cond, msg) { console.log((cond ? '  ok  ' : '  FALLO: ') + msg); if (!cond) fallas++; }

const nombres = flujo.nodes.map(n => n.name);
const esperados = ['Webhook del servicio', 'Validar token y elegir canal', '¿Token válido?', '¿Lleva adjuntos?', 'Bajar adjuntos', '¿Telegram o correo?', '¿Documento?',
  'Telegram (sendMessage / editMessageText / deleteMessage)', 'Telegram (sendDocument)', 'Correo', 'Responder con el ID del mensaje', 'Responder correo entregado', 'Rechazar (401)'];
debe(esperados.every(n => nombres.includes(n)) && nombres.length === esperados.length, 'el flujo tiene los 13 nodos: Webhook → Code → IF token → IF adjuntos (→ Bajar) → IF canal → (IF documento → Telegram | sendDocument) | Correo → Respond');
const webhook = flujo.nodes.find(n => n.type === 'n8n-nodes-base.webhook');
debe(webhook.parameters.httpMethod === 'POST' && webhook.parameters.responseMode === 'responseNode', 'el webhook es POST y responde desde un nodo Respond (devuelve el ID del mensaje)');
debe(!nombres.some(n => /trigger/i.test(n)) && !flujo.nodes.some(n => n.type === 'n8n-nodes-base.telegramTrigger'), 'no hay Telegram Trigger: el único receptor de Telegram es el servicio');
debe(!flujo.nodes.some(n => n.type === 'n8n-nodes-base.wait'), 'no hay Wait: n8n no recuerda ni escala');
for (const [desde, c] of Object.entries(flujo.connections)) {
  for (const rama of c.main) for (const dest of rama) debe(nombres.includes(dest.node), 'conexión ' + desde + ' → ' + dest.node + ' apunta a un nodo que existe');
}
const textoFlujo = JSON.stringify(flujo);
debe(!/\d{6,}:[A-Za-z0-9_-]{30,}/.test(textoFlujo) && !/TURNOS_N8N_TOKEN\s*=\s*['"][^'"]+/.test(textoFlujo) && !/TURNOS_API_CLAVE\s*=\s*['"][^'"]+/.test(textoFlujo),
  'el flujo no lleva ningún token ni clave: salen de las variables de entorno de n8n');
const tgNodos = flujo.nodes.filter(n => n.type === 'n8n-nodes-base.httpRequest');
debe(tgNodos.length === 2 && tgNodos.every(n => n.parameters.options && n.parameters.options.response && n.parameters.options.response.response.neverError === true),
  'los dos nodos de Telegram devuelven el cuerpo aunque Telegram conteste 400 (neverError): el servicio decide si es definitivo');
const doc = flujo.nodes.find(n => n.name === 'Telegram (sendDocument)');
debe(doc.parameters.contentType === 'multipart-form-data' && doc.parameters.bodyParameters.parameters.some(p => p.parameterType === 'formBinaryData' && p.name === 'document' && p.inputDataFieldName === 'adj0'),
  'sendDocument va en multipart con el binario adj0 que dejó «Bajar adjuntos»');
const correo = flujo.nodes.find(n => n.name === 'Correo');
debe(/binarios/.test(correo.parameters.options.attachments), 'el correo adjunta los binarios que dejó «Bajar adjuntos»');
const bajar = flujo.nodes.find(n => n.name === 'Bajar adjuntos');
debe(/X-Turnos-Clave/.test(bajar.parameters.jsCode) && /TURNOS_API_CLAVE/.test(bajar.parameters.jsCode) && /prepareBinaryData/.test(bajar.parameters.jsCode),
  '«Bajar adjuntos» pide cada URL al servicio con la clave de la API y lo deja como binario');
const respondTg = flujo.nodes.find(n => n.name === 'Responder con el ID del mensaje');
debe(/definitivo/.test(respondTg.parameters.responseBody) && /error_code/.test(respondTg.parameters.responseBody), 'la respuesta a Telegram trae ok, mensaje_id, error_code y definitivo (400 y 403)');

// El nodo Code, tal cual, con $input y $env de mentira.
const codigo = flujo.nodes.find(n => n.name === 'Validar token y elegir canal').parameters.jsCode;
function correr(paquetes, token, esperado) {
  const items = paquetes.map(p => ({ json: { headers: { 'x-turnos-token': token }, body: p } }));
  const $input = { all: () => items, first: () => items[0] };
  const $env = { TURNOS_N8N_TOKEN: esperado };
  return new Function('$input', '$env', codigo)($input, $env).map(x => x.json);
}
const enviar = { tipo: 'enviar', aviso_id: 12, evento: 'conteo.asignar', canal: 'telegram', destinatario: { telegram_id: '5551' },
  texto: '<b>Contar el estante de PLASTIFAR</b>\n8 productos', html: null, botones: [{ texto: 'Tomar', accion: 'tomar', datos: 'REC-1' }, { texto: 'Ver', accion: null, datos: null, url: 'https://x/app/conteo/REC-1' }],
  mensaje_id: null, suena: true, adjuntos: [] };
const editar = { tipo: 'editar', aviso_id: 13, evento: 'conteo.asignar', canal: 'telegram', destinatario: { telegram_id: '5551' }, texto: '✓ Lo tomó usted · 10:45', botones: [], mensaje_id: '43', suena: false, adjuntos: [] };
const borrar = { tipo: 'borrar', aviso_id: 15, evento: 'conteo.asignar', canal: 'telegram', destinatario: { telegram_id: '8008' }, texto: '✓ Atendido.', botones: [], mensaje_id: '44', suena: false, adjuntos: [] };
const silencio = { ...enviar, aviso_id: 16, suena: false };
const documento = { ...enviar, aviso_id: 17, evento: 'conduce.devolucion', texto: '<b>Conduce de devolución · PLASTIFAR</b>\n2 productos vuelven en el camión', botones: [],
  adjuntos: [{ nombre: 'conduce_REC-1_1.pdf', tipo: 'documento', url: 'http://192.168.7.150:8080/api/v1/recs/REC-1/documentos/abc' }] };
const correoP = { tipo: 'enviar', aviso_id: 14, evento: 'etapa.finalizada', canal: 'correo', destinatario: { correo: 'compras@x' }, texto: 'Recepción finalizada\nlínea 2', html: '<table><tr><td>1</td></tr></table>', botones: [], suena: true,
  adjuntos: [{ nombre: 'factura.jpg', tipo: 'foto', url: 'http://192.168.7.150:8080/api/v1/recs/REC-1/fotos/f1' }, { nombre: 'conduce.pdf', tipo: 'documento', url: 'http://192.168.7.150:8080/api/v1/recs/REC-1/documentos/d1' }] };
const r = correr([enviar, editar, borrar, silencio, documento, correoP], 'secreto-123', 'secreto-123');
debe(r[0].ok && r[0].canal === 'telegram' && r[0].metodo === 'sendMessage' && r[0].cuerpo.chat_id === '5551' && r[0].cuerpo.parse_mode === 'HTML' && r[0].cuerpo.disable_notification === false && r[0].adjuntos.length === 0,
  'enviar → sendMessage con chat_id, texto HTML y con sonido');
debe(JSON.stringify(r[0].cuerpo.reply_markup.inline_keyboard) === JSON.stringify([[{ text: 'Tomar', callback_data: 'tomar:REC-1' }], [{ text: 'Ver', url: 'https://x/app/conteo/REC-1' }]]),
  'los botones salen como callback_data accion:datos (igual que salidas._botones_telegram) o como url');
debe(r[1].ok && r[1].metodo === 'editMessageText' && r[1].cuerpo.message_id === 43 && JSON.stringify(r[1].cuerpo.reply_markup) === '{"inline_keyboard":[]}', 'editar → editMessageText con message_id y teclado vacío (quita los botones)');
debe(r[2].ok && r[2].metodo === 'deleteMessage' && r[2].cuerpo.message_id === 44 && r[2].cuerpo.chat_id === '8008' && !('text' in r[2].cuerpo), 'borrar → deleteMessage con chat_id y message_id (etapa 5)');
debe(r[3].metodo === 'sendMessage' && r[3].cuerpo.disable_notification === true, 'suena: false → disable_notification: true');
debe(r[4].metodo === 'sendDocument' && r[4].adjuntos.length === 1 && r[4].cuerpo.caption.startsWith('<b>Conduce') && typeof r[4].cuerpo.reply_markup === 'string' && r[4].cuerpo.chat_id === '5551',
  'con adjuntos → sendDocument: el texto va de caption, el teclado como JSON, y los adjuntos pasan al nodo que los baja');
debe(r[5].ok && r[5].canal === 'correo' && r[5].correo === 'compras@x' && r[5].html.startsWith('<table') && r[5].asunto === 'Recepción · etapa finalizada' && r[5].adjuntos.length === 2,
  'correo → destinatario, asunto por el evento, el HTML propio y sus adjuntos');
const sinHtml = correr([{ ...correoP, html: null, adjuntos: [] }], 's', 's')[0];
debe(sinHtml.html === 'Recepción finalizada<br>línea 2' && sinHtml.adjuntos.length === 0, 'sin HTML propio, el texto pasa con <br>; sin adjuntos, lista vacía');
const malo = correr([enviar], 'otro', 'secreto-123');
debe(malo[0].ok === false && malo[0].error === 'token' && malo[0].aviso_id === 12, 'token malo → rechazo (el servicio recibe 401 y lo da por definitivo)');
const vacio = correr([enviar], 'secreto-123', '');
debe(vacio[0].ok === false && vacio[0].error === 'token', 'sin TURNOS_N8N_TOKEN configurado en n8n, nada pasa');
const raro = correr([{ ...enviar, canal: 'paloma' }], 's', 's')[0];
debe(raro.ok === false && raro.error === 'canal', 'un canal desconocido se rechaza');
const largo = correr([{ ...enviar, botones: [{ texto: 'X', accion: 'a'.repeat(40), datos: 'b'.repeat(40) }] }], 's', 's')[0];
debe(largo.cuerpo.reply_markup.inline_keyboard[0][0].callback_data.length === 64, 'callback_data se recorta a 64 (el tope de Telegram)');
const muchos = correr([{ ...documento, adjuntos: Array.from({ length: 14 }, (_, i) => ({ nombre: 'a' + i, tipo: 'foto', url: 'http://x/' + i })) }], 's', 's')[0];
debe(muchos.adjuntos.length === 10, 'los adjuntos se recortan a 10');

console.log(fallas ? ('FLUJO N8N: ' + fallas + ' fallas') : 'FLUJO N8N: todo en orden');
process.exit(fallas ? 1 : 0);
