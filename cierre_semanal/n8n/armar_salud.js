// armar_salud.js - Arma salud_recepcion.json (el flujo de n8n de la salud, etapa 6, F5) con el código de sus nodos Code,
// que vive legible en salud_parametros.js, salud_juzgar.js, salud_mensajes.js y salud_anotar.js.
//   node cierre_semanal/n8n/armar_salud.js            escribe salud_recepcion.json
// Después de tocar cualquiera de los cuatro .js hay que volver a correrlo: probar_salud.js falla si el JSON no está al día.
// El flujo no lleva tokens ni claves: salen de las variables de n8n (N8N_SALUD_TOKEN, AUDITORIA_BOT_TOKEN, RECEPCION_API_CLAVE).
const fs = require('fs');
const path = require('path');

function codigo(nombre) {
  return fs.readFileSync(path.join(__dirname, nombre), 'utf8').replace(/\r\n/g, '\n').trimEnd();
}

function armar() {
  const telegram = {
    method: 'POST',
    url: '=https://api.telegram.org/bot{{ $env.AUDITORIA_BOT_TOKEN }}/{{ $json.metodo }}',
    sendBody: true, specifyBody: 'json', jsonBody: '={{ JSON.stringify($json.cuerpo) }}',
    options: { timeout: 20000, response: { response: { neverError: true } } },
  };
  const nodos = [
    { name: 'Latido de la PC', type: 'n8n-nodes-base.webhook', typeVersion: 1, position: [200, 300],
      parameters: { httpMethod: 'POST', path: 'salud-recepcion', responseMode: 'responseNode', options: { rawBody: false } } },
    { name: 'Cada 5 minutos', type: 'n8n-nodes-base.scheduleTrigger', typeVersion: 1, position: [200, 520],
      parameters: { rule: { interval: [{ field: 'minutes', minutesInterval: 5 }] } } },
    { name: 'Parámetros', type: 'n8n-nodes-base.code', typeVersion: 2, position: [420, 400],
      parameters: { jsCode: codigo('salud_parametros.js') } },
    { name: '¿Consulta directa?', type: 'n8n-nodes-base.if', typeVersion: 1, position: [640, 400],
      parameters: { conditions: { boolean: [{ value1: "={{ $json.P.modo === 'directo' && $json.body === undefined }}", value2: true }] } } },
    { name: 'Consultar /salud', type: 'n8n-nodes-base.httpRequest', typeVersion: 4, position: [860, 300], onError: 'continueRegularOutput',
      parameters: { method: 'GET', url: '={{ $json.P.url_salud }}', sendHeaders: true,
        headerParameters: { parameters: [{ name: 'X-Turnos-Clave', value: '={{ $env.RECEPCION_API_CLAVE }}' }] },
        options: { timeout: 10000, response: { response: { neverError: true } } } } },
    { name: 'Juzgar', type: 'n8n-nodes-base.code', typeVersion: 2, position: [1080, 400],
      parameters: { jsCode: codigo('salud_juzgar.js') } },
    { name: '¿Vino de la PC?', type: 'n8n-nodes-base.if', typeVersion: 1, position: [1300, 300],
      parameters: { conditions: { string: [{ value1: '={{ $json.origen }}', value2: 'latido' }] } } },
    { name: 'Responder a la PC', type: 'n8n-nodes-base.respondToWebhook', typeVersion: 1, position: [1520, 280],
      parameters: { respondWith: 'json',
        responseBody: '={{ JSON.stringify({ ok: $json.ok, acciones: ($json.acciones || []).length, error: $json.error || null }) }}',
        options: { responseCode: '={{ $json.ok ? 200 : 401 }}' } } },
    { name: 'Mensajes', type: 'n8n-nodes-base.code', typeVersion: 2, position: [1300, 520],
      parameters: { jsCode: codigo('salud_mensajes.js') } },
    { name: 'Telegram (sendMessage / editMessageText)', type: 'n8n-nodes-base.httpRequest', typeVersion: 4, position: [1520, 520], parameters: telegram },
    { name: 'Anotar los ID', type: 'n8n-nodes-base.code', typeVersion: 2, position: [1740, 520],
      parameters: { jsCode: codigo('salud_anotar.js') } },
  ];
  const a = nombre => ({ node: nombre, type: 'main', index: 0 });
  return {
    name: 'Salud de recepción y del cierre · el latido, el silencio y las alertas',
    nodes: nodos,
    connections: {
      'Latido de la PC': { main: [[a('Parámetros')]] },
      'Cada 5 minutos': { main: [[a('Parámetros')]] },
      'Parámetros': { main: [[a('¿Consulta directa?')]] },
      '¿Consulta directa?': { main: [[a('Consultar /salud')], [a('Juzgar')]] },
      'Consultar /salud': { main: [[a('Juzgar')]] },
      'Juzgar': { main: [[a('¿Vino de la PC?'), a('Mensajes')]] },
      '¿Vino de la PC?': { main: [[a('Responder a la PC')], []] },
      'Mensajes': { main: [[a('Telegram (sendMessage / editMessageText)')]] },
      'Telegram (sendMessage / editMessageText)': { main: [[a('Anotar los ID')]] },
    },
    settings: { executionOrder: 'v1' },
    staticData: null,
    pinData: {},
  };
}

module.exports = { armar };
if (require.main === module) {
  const destino = path.join(__dirname, 'salud_recepcion.json');
  fs.writeFileSync(destino, JSON.stringify(armar(), null, 2) + '\n', 'utf8');
  console.log('escrito: ' + destino);
}
