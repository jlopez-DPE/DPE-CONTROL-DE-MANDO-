// armar_auditoria.js - Arma avisos_auditoria.json (los nodos del bot de auditoría, etapa 6, F3) con el código de sus nodos Code,
// que vive legible en auditoria_validar.js, auditoria_toque.js y auditoria_filtro.js.
//   node cierre_semanal/n8n/armar_auditoria.js        escribe avisos_auditoria.json
// Después de tocar cualquiera de los tres .js hay que volver a correrlo: probar_flujo_auditoria.js falla si el JSON no está al día.
//
// UN BOT, UN DISPARADOR (decisión del 11/11/2026). El bot de auditoría es el mismo «Cierre Diario DPE», y Telegram le entrega sus
// novedades a un solo flujo. Por eso avisos_auditoria.json NO es un flujo aparte y NO trae disparador de Telegram: son los nodos que
// se PEGAN dentro del flujo del cierre (el que ya tiene el disparador y contesta los botones del paquete). Si se importara como
// flujo propio con su disparador, al activarlo le quitaría el bot al flujo del cierre y los botones del paquete dejarían de contestar.
//
// armar()            los 11 nodos que se pegan (sin disparador) y sus conexiones.
// armarIntegrado()   solo para la prueba y para el README: los mismos nodos ya cableados a un disparador y a una rama del cierre
//                    de mentira, como tienen que quedar en n8n. No se escribe a ningún archivo.
// El flujo no lleva tokens: salen de las variables de n8n (N8N_AUDITORIA_TOKEN, AUDITORIA_BOT_TOKEN).
const fs = require('fs');
const path = require('path');

const DISPARADOR = 'Telegram del bot (el disparador que YA TIENE el flujo del cierre)';
const RAMA_DEL_CIERRE = 'Buscar la sección (la rama del cierre, como está hoy)';
const FILTRO = 'Solo lo del cierre';
const TOQUE = 'Auditoría · Revisado o /start';

function codigo(nombre) {
  return fs.readFileSync(path.join(__dirname, nombre), 'utf8').replace(/\r\n/g, '\n').trimEnd();
}

const a = nombre => ({ node: nombre, type: 'main', index: 0 });

function armar() {
  const telegram = {
    method: 'POST',
    url: '=https://api.telegram.org/bot{{ $env.AUDITORIA_BOT_TOKEN }}/{{ $json.metodo }}',
    sendBody: true, specifyBody: 'json', jsonBody: '={{ JSON.stringify($json.cuerpo) }}',
    options: { timeout: 20000, response: { response: { neverError: true } } },
  };
  const nodos = [
    // ── Lo que manda la PC (su propio webhook; no depende del disparador de Telegram) ──
    { name: 'Auditoría · webhook de la PC', type: 'n8n-nodes-base.webhook', typeVersion: 1, position: [200, 1300], webhookId: 'avisos-auditoria',
      parameters: { httpMethod: 'POST', path: 'avisos-auditoria', responseMode: 'responseNode', options: { rawBody: false } } },
    { name: 'Auditoría · validar token y armar', type: 'n8n-nodes-base.code', typeVersion: 2, position: [420, 1300],
      parameters: { jsCode: codigo('auditoria_validar.js') } },
    { name: 'Auditoría · ¿token válido?', type: 'n8n-nodes-base.if', typeVersion: 1, position: [640, 1300],
      parameters: { conditions: { boolean: [{ value1: '={{ $json.ok }}', value2: true }] } } },
    { name: 'Auditoría · ¿Telegram o buzón?', type: 'n8n-nodes-base.if', typeVersion: 1, position: [860, 1240],
      parameters: { conditions: { string: [{ value1: '={{ $json.accion }}', value2: 'telegram' }] } } },
    { name: 'Auditoría · Telegram (enviar / editar / borrar)', type: 'n8n-nodes-base.httpRequest', typeVersion: 4, position: [1080, 1180], parameters: telegram },
    { name: 'Auditoría · responder con el ID del mensaje', type: 'n8n-nodes-base.respondToWebhook', typeVersion: 1, position: [1300, 1180],
      parameters: { respondWith: 'json',
        responseBody: "={{ JSON.stringify({ ok: $json.ok !== false, mensaje_id: String(($json.result && $json.result.message_id) || ''), error_code: $json.error_code || null, description: $json.description || null }) }}",
        options: {} } },
    { name: 'Auditoría · responder el buzón', type: 'n8n-nodes-base.respondToWebhook', typeVersion: 1, position: [1080, 1320],
      parameters: { respondWith: 'json', responseBody: '={{ JSON.stringify({ ok: true, revisados: $json.revisados || [] }) }}', options: {} } },
    { name: 'Auditoría · rechazar (401)', type: 'n8n-nodes-base.respondToWebhook', typeVersion: 1, position: [860, 1420],
      parameters: { respondWith: 'json', responseBody: '={{ JSON.stringify({ ok: false, error: $json.error }) }}', options: { responseCode: 401 } } },
    // ── Lo que llega de Telegram: estos dos cuelgan del disparador que ya tiene el flujo del cierre ──
    { name: TOQUE, type: 'n8n-nodes-base.code', typeVersion: 2, position: [420, 1620],
      parameters: { jsCode: codigo('auditoria_toque.js') } },
    { name: 'Auditoría · contestar el toque', type: 'n8n-nodes-base.httpRequest', typeVersion: 4, position: [640, 1620], parameters: telegram },
    // ── El filtro: entre el disparador y la rama que hoy contesta los botones del paquete ──
    { name: FILTRO, type: 'n8n-nodes-base.code', typeVersion: 2, position: [420, 1800],
      parameters: { jsCode: codigo('auditoria_filtro.js') } },
  ];
  return {
    name: 'Bot de auditoría · los nodos que se pegan en el flujo del cierre (sin disparador propio)',
    nodes: nodos,
    connections: {
      'Auditoría · webhook de la PC': { main: [[a('Auditoría · validar token y armar')]] },
      'Auditoría · validar token y armar': { main: [[a('Auditoría · ¿token válido?')]] },
      'Auditoría · ¿token válido?': { main: [[a('Auditoría · ¿Telegram o buzón?')], [a('Auditoría · rechazar (401)')]] },
      'Auditoría · ¿Telegram o buzón?': { main: [[a('Auditoría · Telegram (enviar / editar / borrar)')], [a('Auditoría · responder el buzón')]] },
      'Auditoría · Telegram (enviar / editar / borrar)': { main: [[a('Auditoría · responder con el ID del mensaje')]] },
      [TOQUE]: { main: [[a('Auditoría · contestar el toque')]] },
    },
    settings: { executionOrder: 'v1' },
    staticData: null,
    pinData: {},
  };
}

// Como tiene que quedar en n8n después de pegar: el disparador que ya existe va a los dos lados, y a la rama del cierre solo por el filtro.
function armarIntegrado() {
  const f = armar();
  f.name = 'Cierre Diario DPE · el flujo del cierre con los nodos de auditoría pegados (solo para la prueba)';
  f.nodes = f.nodes.concat([
    { name: DISPARADOR, type: 'n8n-nodes-base.telegramTrigger', typeVersion: 1, position: [200, 1700],
      parameters: { updates: ['message', 'callback_query'], additionalFields: {} } },
    { name: RAMA_DEL_CIERRE, type: 'n8n-nodes-base.noOp', typeVersion: 1, position: [640, 1800], parameters: {} },
  ]);
  f.connections[DISPARADOR] = { main: [[a(TOQUE), a(FILTRO)]] };
  f.connections[FILTRO] = { main: [[a(RAMA_DEL_CIERRE)]] };
  return f;
}

module.exports = { armar, armarIntegrado, DISPARADOR, RAMA_DEL_CIERRE, FILTRO, TOQUE };
if (require.main === module) {
  const destino = path.join(__dirname, 'avisos_auditoria.json');
  fs.writeFileSync(destino, JSON.stringify(armar(), null, 2) + '\n', 'utf8');
  console.log('escrito: ' + destino);
}
