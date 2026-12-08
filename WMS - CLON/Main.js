/**
 * ============================================================================
 * WMS UNIFIED V10.1 - PUNTO DE ENTRADA (Main.gs)
 * ============================================================================
 */

function doGet(e) {
  // CLAVE: Debe ser createTemplateFromFile, NO createHtmlOutputFromFile
  const template = HtmlService.createTemplateFromFile('Index');

  const htmlOutput = template.evaluate();

  return htmlOutput
    .setTitle('WMS DPE Unified v10.1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, maximum-scale=1, user-scalable=0')
    .setSandboxMode(HtmlService.SandboxMode.IFRAME);
}

// Lo que lleva aligerar la página en esta carga, en milisegundos. La dirección pidió medirlo mientras dure el parche
// (30/11/2026): Index.html lo deja en la página (WMS_ALIGERAR_MS) y la consola de la prueba lo dice.
var _ALIGERAR_MS_ = 0;

function include(filename) {
  // CLAVE: Debe usar createTemplateFromFile().evaluate() para permitir recursividad
  // 30/11/2026: lo incluido se entrega aligerado (ver _aligerar_). La página entera no puede llegar a 1,048,576 bytes.
  const html = HtmlService.createTemplateFromFile(filename).evaluate().getContent();
  const t0 = Date.now();
  const ligero = _aligerar_(html);
  _ALIGERAR_MS_ += Date.now() - t0;
  return ligero;
}

/** Lo que llevó aligerar hasta aquí, en milisegundos (lo imprime Index.html al final de la página). */
function _aligerarMs_() {
  return _ALIGERAR_MS_;
}

// ══════════════════════════ MÓDULOS QUE SE CARGAN AL ABRIRLOS ══════════════════════════
// Decisión de la dirección del 30/11/2026: el Monitor (media página) no viaja con la página principal: se pide al
// servidor la primera vez que alguien lo abre. M2, M3 y M4 nacen igual. La función que los entrega pide sesión y solo
// sirve los archivos de esta lista FIJA: lo que la página mande como nombre nunca se usa para buscar un archivo.
//   módulo → los archivos que lo forman (cada uno puede incluir a otros con include()).
// 08/12/2026 (M2, pieza 4.1): el Centro de mando también, para que quepan los botones de M2. View_Mando incluye su estilo
// de la guía y sus dos guiones (JS_Mando_Guia y JS_Mando).
var MODULOS = { monitor: ['View_Monitor'], mando: ['View_Mando'] };

/** PUERTA. El marcado y los guiones de un módulo, para quien tiene sesión. */
function cargarModulo(token, nombre) {
  _sesion_(token);
  return cargarModulo_(nombre);
}

/** TRABAJO. {nombre, html} de un módulo de la lista; uno que no está en la lista se rechaza sin tocar ningún archivo. */
function cargarModulo_(nombre) {
  nombre = String(nombre == null ? '' : nombre);
  if (!Object.prototype.hasOwnProperty.call(MODULOS, nombre)) throw new Error('Ese módulo no existe.');
  var html = MODULOS[nombre].map(function (archivo) {
    return HtmlService.createTemplateFromFile(archivo).evaluate().getContent();
  }).join('\n');
  return { nombre: nombre, html: html };
}

/**
 * El mismo HTML con menos bytes y sin cambiar lo que hace ni lo que se ve.
 *
 * Por qué existe (30/11/2026): la página entera del WMS (Index con todo lo que incluye) llegó a 1,048,542 bytes, a 34 del
 * mebibyte (1,048,576), y dejó de arrancar en el navegador («Failed to execute 'write' on 'Document': Invalid or unexpected
 * token»; el último guion, Global_JS, no corría). Con 4,028 bytes menos (la versión anterior) cargaba. Google no documenta
 * un tope: es lo observado, y por eso la página se mantiene lejos de ahí. La prueba pruebas_wms/pagina.test.js vigila el
 * peso: si falla, hay que aligerar más ANTES de subir.
 *
 * Qué quita, y solo en el MARCADO (lo que está fuera de <script>, <style>, <pre> y <textarea>, que se entregan byte por
 * byte como están): los comentarios HTML, los espacios al final del renglón, la sangría y los renglones en blanco. Donde
 * había espacio en blanco sigue habiendo al menos un salto de línea, así que el navegador pinta lo mismo.
 *
 * Ante la duda no toca nada: si el texto no empieza por una etiqueta, si trae una de esas cuatro etiquetas sin su pareja,
 * o si algo falla, devuelve el texto tal como llegó.
 */
function _aligerar_(html) {
  try {
    var s = String(html);
    if (!/^\s*</.test(s)) return html;
    var protegido = /<(script|style|pre|textarea)\b[^>]*>[\s\S]*?<\/\1\s*>/gi;
    var suelta = /<\/?(?:script|style|pre|textarea)\b/i;
    var partes = [], ultimo = 0, m, marcado;
    while ((m = protegido.exec(s))) {
      marcado = s.slice(ultimo, m.index);
      if (suelta.test(marcado)) return html;
      partes.push(_aligerarMarcado_(marcado), m[0]);
      ultimo = m.index + m[0].length;
    }
    marcado = s.slice(ultimo);
    if (suelta.test(marcado)) return html;
    partes.push(_aligerarMarcado_(marcado));
    return partes.join('');
  } catch (e) {
    return html;
  }
}

/** Un trozo de marcado sin comentarios, sin espacios al final del renglón, sin sangría y sin renglones en blanco. */
function _aligerarMarcado_(marcado) {
  return marcado
    .replace(/<!--(?!\[)[\s\S]*?-->/g, '')
    .replace(/[ \t]+(?=\r?\n)/g, '')
    .replace(/\n[ \t]+/g, '\n')
    .replace(/(?:\r?\n){2,}/g, '\n');
}
