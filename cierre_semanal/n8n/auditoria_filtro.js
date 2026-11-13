// Solo lo del cierre (un bot, un disparador: decisión del 11/11/2026). Es el código del nodo del mismo nombre.
// Va ENTRE el disparador de Telegram y el primer nodo de la rama que hoy contesta los botones del paquete del cierre.
// Deja pasar todo TAL CUAL (los mismos items, sin tocarlos), menos los toques de los botones de auditoría, que son los que traen
// callback_data «aud:…» y los contesta «Auditoría · Revisado o /start». Si no queda nada, la rama del cierre no corre.
// Así esa rama recibe exactamente lo mismo que recibía antes de pegar los nodos de auditoría.
return $input.all().filter(item => {
  const cq = (item.json || {}).callback_query;
  return !(cq && String(cq.data || '').startsWith('aud:'));
});
