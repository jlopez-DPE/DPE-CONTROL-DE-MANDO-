// Auditoría · Revisado o /start (etapa 6, F3; un bot, un disparador: 11/11/2026). Es el código del nodo del mismo nombre.
// Cuelga del disparador de Telegram QUE YA TIENE el flujo del cierre (el bot «Cierre Diario DPE»), en paralelo con la rama del paquete.
// Solo atiende dos cosas y lo demás lo deja pasar sin contestar nada:
//   - los botones de auditoría, que son los que traen callback_data «aud:…». [Revisado] es «aud:revisado:<hallazgo>»: el toque queda
//     en el buzón (los datos del flujo, llave aud_buzon) y la PC lo recoge en cada vuelta con {tipo: 'buzon'};
//   - /start: contesta con el número de chat, para el alta en destinatarios.json.
// Los botones del paquete del cierre (compras, ventas, «Más», los almacenes…) no empiezan por «aud:»: aquí no se tocan.
const PREFIJO = 'aud:';
const salida = [];
const datos = $getWorkflowStaticData('global');
if (!Array.isArray(datos.aud_buzon)) datos.aud_buzon = [];
for (const item of $input.all()) {
  const u = item.json || {};
  const cq = u.callback_query;
  if (cq && String(cq.data || '').startsWith(PREFIJO)) {
    const m = /^aud:revisado:(\d+)$/.exec(String(cq.data));
    if (!m) {
      // Un botón de auditoría que este flujo no conoce (un mensaje viejo): se contesta el toque para que no se quede girando.
      salida.push({ json: { metodo: 'answerCallbackQuery', cuerpo: { callback_query_id: cq.id, text: 'Ese botón ya no está en uso.' } } });
      continue;
    }
    const de = cq.from || {};
    const nombre = [de.first_name, de.last_name].filter(Boolean).join(' ') || de.username || String(de.id || '');
    const chat = String((cq.message && cq.message.chat && cq.message.chat.id) || de.id || '');
    if (!datos.aud_buzon.some(x => x.callback_id === cq.id)) {
      datos.aud_buzon.push({ hallazgo_id: Number(m[1]), usuario: nombre, chat, ts: new Date().toISOString(), callback_id: cq.id });
      datos.aud_buzon = datos.aud_buzon.slice(-500);
    }
    salida.push({ json: { metodo: 'answerCallbackQuery', cuerpo: { callback_query_id: cq.id, text: 'Anotado: revisado. El mensaje se actualiza en la próxima vuelta.' } } });
    continue;
  }
  const m = u.message;
  if (m && /^\/start\b/.test(String(m.text || ''))) {
    const chat_id = m.chat && m.chat.id;
    salida.push({ json: { metodo: 'sendMessage', cuerpo: { chat_id, text: 'Su número de chat es ' + chat_id + '. Páselo al Admin para que lo agregue a destinatarios.json.' } } });
  }
}
return salida;
