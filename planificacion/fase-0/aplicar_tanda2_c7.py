# -*- coding: utf-8 -*-
# aplicar_tanda2_c7.py — Fase 0, tanda 2, pasos C7, C8 y C10 (30/11/2026).
#
#   C7  Las 13 funciones del Monitor que faltaban pasan a tener PUERTA (el nombre de siempre, con el token de primero y la
#       sesión) y TRABAJO (privado, termina en «_»).
#   C8  Lo mismo con las dos comunes que la página pide al entrar (getFiltrosDisponibles y getProveedoresCache).
#   C10 Las dos falsas alarmas: formatMoney y _stripMoney del servidor pasan a ser privadas (el navegador tiene su propio
#       formatMoney; _stripMoney solo la llama el servidor).
#
#   python aplicar_tanda2_c7.py <carpeta del WMS>            dice qué haría
#   python aplicar_tanda2_c7.py <carpeta del WMS> --aplicar  lo hace
#
# El cambio de nombre es por identificador entero y solo en el servidor (.js): las páginas siguen llamando al nombre de
# siempre, que ahora es la puerta. Cada cuenta se compara con lo medido el 30/11/2026; si una no da, no se guarda nada.
import io
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if len(sys.argv) < 2:
    sys.exit('uso: python aplicar_tanda2_c7.py <carpeta del WMS> [--aplicar]')
WMS = Path(sys.argv[1])
APLICAR = '--aplicar' in sys.argv
ID = 'A-Za-z0-9_$'

# nombre -> cuántas menciones tiene en el servidor (definición + llamadas + comentarios), medido el 30/11/2026.
EN_JS = {
    'crearCiclicoDesdeConteosCierre': 2, 'buscarProductosSQL': 2, 'enviarKardexPDF': 1, 'getDashboardCalidad': 3,
    'getTrazabilidadJerarquica': 1, 'enviarReportePDF': 1, 'enviarSeguimientoPDF': 3, 'exportarExcelDevolucionesRetro': 1,
    'exportarExcelMovRetro': 1, 'exportarExcelNotasRetro': 1, 'exportarExcelSeguimientoDetalle': 2,
    'exportarExcelSeguimientoInventario': 1, 'exportarTablaExcel': 1,                                     # C7
    'getFiltrosDisponibles': 2, 'getProveedoresCache': 3,                                                 # C8
    'formatMoney': 14, '_stripMoney': 13,                                                                 # C10
}
# _stripMoney también se nombra en comentarios de una página: se cambia ahí para que no quede el nombre viejo en ningún lado.
EN_HTML = {'_stripMoney': 3}

PUERTAS = {
    'Controller_Monitor.js': '''
// ── Las puertas del Monitor (Fase 0, tanda 2, C7; 30/11/2026) ────────────────────────────────────────────────────────
// Piden la sesión (el token lo pone el envoltorio del navegador, de primero) y llaman a su trabajo, que termina en «_».
// Los disparadores y las otras funciones del servidor llaman a los trabajos, no a estas puertas.

function getTrazabilidadJerarquica(token, filtros) {
  _sesion_(token);
  return getTrazabilidadJerarquica_(filtros);
}

function getDashboardCalidad(token, filtros) {
  _sesion_(token);
  return getDashboardCalidad_(filtros);
}

function buscarProductosSQL(token, texto) {
  _sesion_(token);
  return buscarProductosSQL_(texto);
}

function enviarKardexPDF(token, dataReporte, emailDestino) {
  _sesion_(token);
  return enviarKardexPDF_(dataReporte, emailDestino);
}
''',
    'Controller_Reportes.js': '''
// ── Las puertas de los Excel y los PDF del Monitor (Fase 0, tanda 2, C7; 30/11/2026) ─────────────────────────────────
// Piden la sesión (el token lo pone el envoltorio del navegador, de primero) y llaman a su trabajo, que termina en «_».
// El envío automático del seguimiento (Controller_Automation) llama al trabajo.

function exportarExcelSeguimientoInventario(token, data) {
  _sesion_(token);
  return exportarExcelSeguimientoInventario_(data);
}

function exportarExcelSeguimientoDetalle(token, data) {
  _sesion_(token);
  return exportarExcelSeguimientoDetalle_(data);
}

function exportarTablaExcel(token, payload) {
  _sesion_(token);
  return exportarTablaExcel_(payload);
}

function exportarExcelDevolucionesRetro(token, data) {
  _sesion_(token);
  return exportarExcelDevolucionesRetro_(data);
}

function exportarExcelMovRetro(token, data) {
  _sesion_(token);
  return exportarExcelMovRetro_(data);
}

function exportarExcelNotasRetro(token, data) {
  _sesion_(token);
  return exportarExcelNotasRetro_(data);
}

function enviarReportePDF(token, payload, email) {
  _sesion_(token);
  return enviarReportePDF_(payload, email);
}

function enviarSeguimientoPDF(token, payload, email) {
  _sesion_(token);
  return enviarSeguimientoPDF_(payload, email);
}
''',
    'Controller_ConteosCierre.js': '''
// ── La puerta de «mandar a contar» (Fase 0, tanda 2, C7; 30/11/2026) ─────────────────────────────────────────────────
// Pide la sesión. El conteo queda a nombre de quien tiene la sesión: lo que mande la página en ese puesto se ignora.
// Como al crear un cíclico, cada almacén de lo marcado tiene que ser de la persona (el rol ADMIN los tiene todos). En la
// copia del WMS del 30/11/2026, de 1,262 conteos ninguno lo creó alguien que no tuviera ese almacén.
function crearCiclicoDesdeConteosCierre(token, items, usuarioIgnorado, nombre) {
  var s = _sesion_(token);
  if (s.rol !== 'ADMIN') {
    var ajenos = {};
    (Array.isArray(items) ? items : []).forEach(function (i) {
      var a = _ccTxt_(i && i.alm);
      if (a && s.almacenes.indexOf(a) < 0) ajenos[a] = 1;
    });
    var lista = Object.keys(ajenos).sort();
    if (lista.length) {
      return { success: false, msg: 'No tienes ' + (lista.length === 1 ? 'el almacén ' : 'los almacenes ') + lista.join(', ') +
               ' entre los tuyos: ese conteo lo crea quien lo tenga.' };
    }
  }
  return crearCiclicoDesdeConteosCierre_(items, s.id, nombre);
}
''',
    'Controller_Maestros.js': '''
// ── Las puertas de lo común (Fase 0, tanda 2, C8; 30/11/2026) ────────────────────────────────────────────────────────
// Las pide la página al entrar (initData), ya con la persona dentro. Piden la sesión y llaman a su trabajo.

function getFiltrosDisponibles(token) {
  _sesion_(token);
  return getFiltrosDisponibles_();
}

function getProveedoresCache(token) {
  _sesion_(token);
  return getProveedoresCache_();
}
''',
}


def leer(p):
    return io.open(p, encoding='utf-8', newline='').read()


def patron(n):
    return re.compile(r'(?<![%s])%s(?![%s])' % (ID, re.escape(n), ID))


js = {p.name: leer(p) for p in sorted(WMS.glob('*.js'))}
html = {p.name: leer(p) for p in sorted(WMS.glob('*.html'))}
mal = 0
for n, esperado in EN_JS.items():
    hay = sum(len(patron(n).findall(t)) for t in js.values())
    ya = sum(len(patron(n + '_').findall(t)) for t in list(js.values()) + list(html.values()))
    if hay != esperado or ya:
        print('  MAL  %s: %d menciones en el servidor (esperaba %d); %d de «%s_» que ya existían' % (n, hay, esperado, ya, n))
        mal += 1
for n, esperado in EN_HTML.items():
    hay = sum(len(patron(n).findall(t)) for t in html.values())
    if hay != esperado:
        print('  MAL  %s: %d menciones en las páginas (esperaba %d)' % (n, hay, esperado))
        mal += 1
for a in PUERTAS:
    if a not in js:
        print('  MAL  no encuentro %s' % a)
        mal += 1
    elif 'Fase 0, tanda 2, C7; 30/11/2026' in js[a] or 'Fase 0, tanda 2, C8; 30/11/2026' in js[a]:
        print('  MAL  %s: las puertas ya estaban puestas' % a)
        mal += 1
if mal:
    sys.exit('NO SE GUARDÓ NADA: %d cuentas no dan.' % mal)

cambiados = {}
for a, t in js.items():
    nuevo = t
    for n in EN_JS:
        nuevo = patron(n).sub(n + '_', nuevo)
    if a in PUERTAS:
        salto = '\r\n' if '\r\n' in nuevo else '\n'
        nuevo = nuevo.rstrip('\r\n') + salto + PUERTAS[a].replace('\n', salto)
    if nuevo != t:
        cambiados[a] = nuevo
for a, t in html.items():
    nuevo = t
    for n in EN_HTML:
        nuevo = patron(n).sub(n + '_', nuevo)
    if nuevo != t:
        cambiados[a] = nuevo

print('Archivos que cambian: %d → %s' % (len(cambiados), ', '.join(sorted(cambiados))))
print('Nombres que pasan a terminar en «_» en el servidor: %d (%d menciones); puertas nuevas: %d' % (
    len(EN_JS), sum(EN_JS.values()), sum(p.count('\nfunction ') for p in PUERTAS.values())))
if not APLICAR:
    print('Todo cuadra. Con --aplicar se guarda.')
    sys.exit(0)
for a, t in cambiados.items():
    io.open(WMS / a, 'w', encoding='utf-8', newline='').write(t)
print('Guardado.')
