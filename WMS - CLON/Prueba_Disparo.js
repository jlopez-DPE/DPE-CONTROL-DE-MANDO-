/**
 * Prueba_Disparo.js — SOLO EN EL CLON, y solo mientras dure la prueba (Fase 0, tanda 1, cambio 8; 26/11/2026).
 *
 * LA PREGUNTA: ¿un disparador de tiempo puede llamar a una función privada (nombre terminado en «_»)?
 * Hace falta saberlo para la tanda 2: si puede, las funciones de disparador se renombran y el navegador deja de verlas;
 * si no, conservan su nombre y llevan la guardia _esDisparoReal_ (Guardias.js).
 *
 * CÓMO SE PRUEBA, sin que nadie tenga que hacer nada:
 *   1. La primera vez que el cargador del Centro de mando corre por su disparador llama a _f0PruebaDisparo_(), que crea
 *      UN disparador de una sola vez (a un minuto) apuntando a f0PruebaObjetivo_, que es privada.
 *   2. Si el disparador puede llamarla, f0PruebaObjetivo_ anota la hora y borra su disparador.
 *   3. Si a los 15 minutos no ha corrido, la siguiente pasada del cargador borra el disparador y lo anota.
 * El resultado sale en «Cifras para el cotejo» (cargador.prueba). No toca hojas, casos ni correos: solo una propiedad
 * del script (F0_PRUEBA_DISPARO) y su propio disparador.
 *
 * NO VA AL ORIGINAL. Leído el resultado se borran este archivo, su llamada en mandoCargarPublicacion, el dato en
 * _mandoDiagnostico_ y el renglón de JS_Mando.html. Ninguna función de aquí es pública: todas terminan en «_».
 */
var F0_PRUEBA_PROP = 'F0_PRUEBA_DISPARO';
var F0_PRUEBA_OBJETIVO = 'f0PruebaObjetivo_';
var F0_PRUEBA_ESPERA_MIN = 15;

function _f0PruebaLeer_() {
  try { return JSON.parse(PropertiesService.getScriptProperties().getProperty(F0_PRUEBA_PROP) || 'null'); } catch (err) { return null; }
}

function _f0PruebaGuardar_(r) {
  PropertiesService.getScriptProperties().setProperty(F0_PRUEBA_PROP, JSON.stringify(r));
}

/** Borra los disparadores de la prueba (los que apuntan al objetivo) y dice cuántos eran. No toca ningún otro. */
function _f0PruebaQuitarDisparador_() {
  var n = 0;
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === F0_PRUEBA_OBJETIVO) { ScriptApp.deleteTrigger(t); n++; }
  });
  return n;
}

/** La llama el cargador del Centro de mando en cada pasada de su disparador. El disparador de prueba se crea UNA vez. */
function _f0PruebaDisparo_() {
  var r = _f0PruebaLeer_(), ahora = _accesoAhora_();
  if (!r) {
    r = { pedido_ms: ahora, creado: '', corrio_ms: 0, sobre: '', fin: '' };
    try {
      ScriptApp.newTrigger(F0_PRUEBA_OBJETIVO).timeBased().after(60 * 1000).create();
      r.creado = 'sí';
    } catch (err) {
      r.creado = 'NO: ' + String(err && err.message || err).substring(0, 160);
      r.fin = 'no se pudo crear';
    }
    _f0PruebaGuardar_(r);
    return r;
  }
  if (!r.fin && r.creado === 'sí' && !r.corrio_ms && ahora - Number(r.pedido_ms) > F0_PRUEBA_ESPERA_MIN * 60000) {
    try { r.quitados = _f0PruebaQuitarDisparador_(); } catch (err) { r.quitados = -1; }
    r.fin = 'no corrió en ' + F0_PRUEBA_ESPERA_MIN + ' minutos';
    _f0PruebaGuardar_(r);
  }
  return r;
}

/** El objetivo: PRIVADA a propósito. Si el disparador puede llamarla, deja la hora y borra su propio disparador. */
function f0PruebaObjetivo_(e) {
  var r = _f0PruebaLeer_() || { pedido_ms: 0, creado: '?' };
  r.corrio_ms = _accesoAhora_();
  r.sobre = (typeof e) + ':' + String(e && e.authMode);
  r.fin = 'corrió';
  try { r.quitados = _f0PruebaQuitarDisparador_(); } catch (err) { r.quitados = -1; }
  _f0PruebaGuardar_(r);
}

/** Lo que sale en «Cifras para el cotejo»: sin horas sueltas, solo lo que contesta la pregunta. */
function _f0PruebaResumen_() {
  var r = _f0PruebaLeer_();
  if (!r) return { fin: 'todavía no empieza' };
  return { creado: r.creado, fin: r.fin || 'esperando', tardo_s: r.corrio_ms ? Math.round((Number(r.corrio_ms) - Number(r.pedido_ms)) / 1000) : null,
    sobre: r.sobre || '', quitados: r.quitados === undefined ? null : r.quitados,
    pedido: r.pedido_ms ? Utilities.formatDate(new Date(Number(r.pedido_ms)), SCRIPT_TIMEZONE, 'HH:mm:ss') : '' };
}
