// Lo que contestó Telegram (etapa 6, F5). Es el código del nodo «Anotar los ID» de salud_recepcion.json.
// Guarda el ID de cada mensaje que salió, para editarlo cuando la alerta se resuelva. Si una alerta no le llegó a nadie, se
// da por no abierta: el latido siguiente la vuelve a mandar. Lo mismo que anotar() de cierre_semanal/juez_salud.py.
function anotar(E, acciones, resultados) {
  const intentos = {};
  const orden = [];
  for (let i = 0; i < Math.min(acciones.length, resultados.length); i++) {
    const acc = acciones[i], res = resultados[i];
    if (acc.metodo !== 'sendMessage') continue;
    const k = acc.clave;
    if (!Object.prototype.hasOwnProperty.call(intentos, k)) { intentos[k] = 0; orden.push(k); }
    const a = (E.alertas || {})[k];
    if (a && res && res.ok && res.mensaje_id !== null && res.mensaje_id !== undefined && res.mensaje_id !== '') {
      a.mensajes.push([String(acc.chat), String(res.mensaje_id)]);
      intentos[k] += 1;
    }
  }
  for (const k of orden) {
    const a = (E.alertas || {})[k];
    if (!a || intentos[k]) continue;
    if (k === 'silencio') delete E.alertas[k];
    else { a.abierta = false; a.vistos = Math.max(0, a.vistos - 1); }
  }
  return E;
}

const datos = $getWorkflowStaticData('global');
if (!datos.salud) datos.salud = {};
const acciones = $('Mensajes').all().map(i => i.json);
const resultados = $input.all().map(i => {
  const r = i.json || {};
  return { ok: r.ok === true, mensaje_id: (r.result && r.result.message_id !== undefined && r.result.message_id !== null) ? String(r.result.message_id) : '' };
});
anotar(datos.salud, acciones, resultados);
return [{ json: { enviados: resultados.filter(r => r.ok).length, fallidos: resultados.filter(r => !r.ok).length } }];
