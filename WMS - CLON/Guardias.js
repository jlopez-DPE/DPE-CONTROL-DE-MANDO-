/**
 * Guardias.js — quién puede correr una función que tiene que seguir siendo pública (Fase 0, primera tanda, 26/11/2026).
 *
 * En Apps Script, toda función de nivel superior cuyo nombre no termina en «_» se puede llamar desde el navegador con
 * google.script.run, con sesión o sin ella. Dos clases de funciones no pueden llevar el «_», porque alguien las busca por
 * su nombre:
 *   - las de un disparador: _esDisparoReal_(e, funcion) dice si la llamó su disparador de verdad;
 *   - las del menú del libro: _esMenuDelLibro_() dice si se corre desde el libro y no desde el web app.
 */

/**
 * ¿La llamó un disparador de verdad? Dos maneras, las mismas que usa el cargador del Centro de mando:
 *   1. Por la lista: el disparador que dice ser existe en el proyecto y apunta a `funcion`. Pide el permiso de disparadores.
 *   2. Por el sobre, si el proyecto no deja mirar sus disparadores (el WMS original declara sus permisos a mano y no trae
 *      ese): el sobre que Apps Script le arma a un disparador trae `authMode` como un valor suyo, un objeto que se escribe
 *      «FULL». El navegador solo puede mandar textos, números, listas y objetos simples: ninguno se escribe «FULL» siendo
 *      un objeto.
 */
function _esDisparoReal_(e, funcion) {
  if (!e || typeof e !== 'object' || !e.triggerUid) return false;
  var lista = null;
  try { lista = ScriptApp.getProjectTriggers(); } catch (err) { lista = null; }
  if (lista !== null) {
    return lista.some(function (t) {
      return String(t.getUniqueId()) === String(e.triggerUid) && (!funcion || t.getHandlerFunction() === funcion);
    });
  }
  try {
    var a = e.authMode;
    return !!a && typeof a === 'object' && !Array.isArray(a) && String(a) === 'FULL';
  } catch (err2) { return false; }
}

/** ¿Se corre desde el libro (su menú o su editor)? Desde el web app y desde un disparador no hay interfaz del libro: getUi() lanza. */
function _esMenuDelLibro_() {
  try { SpreadsheetApp.getUi(); return true; } catch (e) { return false; }
}
