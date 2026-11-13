// Cada acción del juicio, como un item para Telegram (etapa 6, F5). Es el código del nodo «Mensajes» de salud_recepcion.json.
// sendMessage con sonido para la alerta que se abre; editMessageText sobre el mismo mensaje cuando se resuelve.
// Si no hay acciones no sale ningún item y la rama se detiene sola.
const acciones = ($input.first().json || {}).acciones || [];
return acciones.map(a => ({ json: {
  metodo: a.metodo, clave: a.clave, chat: a.chat,
  cuerpo: a.metodo === 'editMessageText'
    ? { chat_id: a.chat, message_id: Number(a.mensaje_id), text: a.texto, parse_mode: 'HTML', disable_web_page_preview: true }
    : { chat_id: a.chat, text: a.texto, parse_mode: 'HTML', disable_notification: a.suena === false, disable_web_page_preview: true },
} }));
