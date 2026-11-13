// Auditoría · validar token y armar (etapa 6, F3; el prefijo «aud:» es del 11/11/2026). Es el código del nodo del mismo nombre.
// Valida el token de la PC y arma lo que toca. No decide, no recuerda, no escala: todo eso vive en la PC (cierre_semanal/bot_auditoria.py).
// Entra {tipo: enviar|editar|borrar|buzon, chat, texto, botones: [{texto, url} | {texto, accion, datos}], suena, mensaje_id}.
// Sale {ok, accion: 'telegram', metodo, cuerpo} (sendMessage | editMessageText | deleteMessage), o {ok, accion: 'buzon', revisados}
// (lo que guardó la rama del disparador de Telegram al tocar [Revisado]; se vacía al entregarlo), o {ok: false, accion: 'rechazo', error}.
//
// UN BOT, UN DISPARADOR (decisión del 11/11/2026): el bot de auditoría es el mismo «Cierre Diario DPE», y este nodo vive DENTRO del
// flujo del cierre. Por eso todo botón de auditoría sale con callback_data «aud:<accion>:<datos>»: el filtro «Solo lo del cierre»
// aparta lo que empieza por «aud:» y la rama del paquete del cierre recibe exactamente lo mismo que antes.
// El buzón vive en los datos del flujo con su propia llave (aud_buzon): no toca lo que el flujo del cierre guarda ahí.
const PREFIJO = 'aud:';
const esperado = $env.N8N_AUDITORIA_TOKEN || '';
const salida = [];
for (const item of $input.all()) {
  const cab = item.json.headers || {};
  const p = item.json.body || {};
  const token = cab['x-cierre-token'] || cab['X-Cierre-Token'] || '';
  if (!esperado || token !== esperado) {
    salida.push({ json: { ok: false, accion: 'rechazo', error: 'token' } });
    continue;
  }
  if (p.tipo === 'buzon') {
    const datos = $getWorkflowStaticData('global');
    const revisados = Array.isArray(datos.aud_buzon) ? datos.aud_buzon : [];
    datos.aud_buzon = [];
    salida.push({ json: { ok: true, accion: 'buzon', revisados } });
    continue;
  }
  const chat_id = String(p.chat || '');
  if (!/^-?\d{3,20}$/.test(chat_id)) {
    salida.push({ json: { ok: false, accion: 'rechazo', error: 'chat' } });
    continue;
  }
  const teclado = (p.botones || []).map(b => [b.url
    ? { text: b.texto, url: b.url }
    : { text: b.texto, callback_data: (PREFIJO + String(b.accion || '') + ':' + String(b.datos || '')).replace(/:$/, '').slice(0, 64) }]);
  if (p.tipo === 'borrar') {
    salida.push({ json: { ok: true, accion: 'telegram', metodo: 'deleteMessage', cuerpo: { chat_id, message_id: Number(p.mensaje_id) } } });
    continue;
  }
  if (p.tipo === 'editar') {
    salida.push({ json: { ok: true, accion: 'telegram', metodo: 'editMessageText', cuerpo: { chat_id, message_id: Number(p.mensaje_id), text: p.texto || '', parse_mode: 'HTML', reply_markup: { inline_keyboard: teclado } } } });
    continue;
  }
  if (p.tipo === 'enviar') {
    salida.push({ json: { ok: true, accion: 'telegram', metodo: 'sendMessage', cuerpo: { chat_id, text: p.texto || '', parse_mode: 'HTML', reply_markup: { inline_keyboard: teclado }, disable_notification: p.suena === false, disable_web_page_preview: true } } });
    continue;
  }
  salida.push({ json: { ok: false, accion: 'rechazo', error: 'tipo' } });
}
return salida;
