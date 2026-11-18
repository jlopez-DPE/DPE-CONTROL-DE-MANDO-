// armar_vista.js — Arma la vista del manual del WMS (fuente/View_Manual.html) con EL MOTOR DE LA COMERCIAL tal cual:
// los estilos y el motor se copian de Gestion Comercial/Vista_Manual.html; lo propio del WMS (cabecera con las cuatro
// ayudas, colores y contenido) sale de fuente/*.txt. Cada cambio sobre lo copiado se comprueba: si la vista de la
// Comercial cambia y un trozo ya no está, esto falla en vez de armar algo a medias.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const REF = 'C:/Users/Owner/Desktop/Gestion Comercial/Vista_Manual.html';
const F = path.join(__dirname, 'fuente');
const leer = (n) => fs.readFileSync(path.join(F, n), 'utf8').replace(/\r\n/g, '\n');
const ref = fs.readFileSync(REF, 'utf8').replace(/\r\n/g, '\n');

function trozo(desde, hasta, incluirHasta) {
  const a = ref.indexOf(desde), b = ref.indexOf(hasta, a + desde.length);
  if (a < 0 || b < 0) throw new Error('la vista de la Comercial ya no trae: ' + (a < 0 ? desde : hasta).slice(0, 60));
  return ref.slice(a, incluirHasta ? b + hasta.length : b);
}
function cambiar(texto, a, b) {
  if (texto.split(a).length !== 2) throw new Error('esperaba una vez (y hay ' + (texto.split(a).length - 1) + '): ' + a.slice(0, 70));
  return texto.replace(a, () => b);
}

// 1. Los estilos de la Comercial (dentro de la plantilla CSS), con tres ajustes para el WMS
let css = trozo('  const CSS = `\n', '`;\n\n  function _estilos()', false).slice('  const CSS = `\n'.length);
css = cambiar(css, 'linear-gradient(135deg, #1B1E45 0%, #262A63 55%, #2E6B27 100%)', 'linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%)');   // los colores del WMS
css = cambiar(css, 'scroll-margin-top: 80px; }   /* la barra superior de la app es fija */', 'scroll-margin-top: 12px; }   /* el WMS no tiene barra fija arriba */');
css = cambiar(css, 'max-height: calc(100vh - 24px);', 'max-height: calc(100vh - 80px);');   // el WMS deja 32 px de margen alrededor de la vista

// 2. _estilos, NOTA y FIG: iguales
const ayudas = trozo('  function _estilos() {', "  const FIG_PREVISTA = function(id) { return ''; };\n", true);

// 3. El motor: igual, salvo dónde se pinta, los ejemplos de la búsqueda y que el equipo se identifica por usuario
let motor = trozo('  // ------------------------------------------------------------------ puras (las prueba Node)', '\n})();\n', true);
motor = cambiar(motor, "document.getElementById('page-content')", "document.getElementById('manualContenido')");
motor = cambiar(motor, 'Prueba con otra: «meta», «cobro», «pedido», «cierre»…', 'Prueba con otra: «conteo», «paquete», «recepción», «diferencia»…');
motor = cambiar(motor, "escapeHtml(u.nombre || u.email) + '<div class=\"text-muted\" style=\"font-size:11.5px\">' + escapeHtml(u.email) + '</div>",
  "escapeHtml(u.nombre || u.id) + '<div class=\"text-muted\" style=\"font-size:11.5px\">Usuario ' + escapeHtml(u.id) + '</div>");

const vista = leer('cabecera.txt') +
  '  // ------------------------------------------------------------------ estilos (se inyectan una vez)\n' +
  '  const CSS = `\n' + leer('estilos_wms.txt') + css + '`;\n\n' +
  ayudas + '\n' +
  leer('contenido.txt') +
  motor + '</script>\n';
fs.writeFileSync(path.join(F, 'View_Manual.html'), vista);

// Comprobaciones: la vista es JavaScript válido y cada lección del servidor tiene su sección (y al revés)
new Function(vista.replace(/^<script>/, '').replace(/<\/script>\s*$/, '') + '\nreturn VistaManual;');
const servidor = leer('Controller_Manual.js');
const lecciones = eval('(' + /var MANUAL_LECCIONES = (\[[\s\S]*?\]);/.exec(servidor)[1] + ')').map((l) => l.id).sort();
const secciones = [...vista.matchAll(/data-sec="([^"]+)" data-leccion/g)].map((m) => m[1]).sort();
if (JSON.stringify(lecciones) !== JSON.stringify(secciones)) throw new Error('lecciones del servidor ' + lecciones + ' ≠ secciones de la vista ' + secciones);
const lineasMotor = motor.split('\n').length, lineasRef = ref.split('\n').length;
console.log('View_Manual.html armada: ' + Math.round(vista.length / 1024) + ' KB · ' + lecciones.length + ' lecciones · motor de la Comercial: ' + lineasMotor + ' líneas copiadas con 3 cambios (la vista de referencia tiene ' + lineasRef + ')');
