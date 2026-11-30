# -*- coding: utf-8 -*-
# aplicar_tanda2_c6.py — Fase 0, tanda 2, paso C6 (30/11/2026): las trece funciones de la pantalla del conteo pasan a
# tener PUERTA (el nombre de siempre, con el token de primero y la sesión) y TRABAJO (privado, termina en «_»).
#
#   python aplicar_tanda2_c6.py <carpeta del WMS>            dice qué haría
#   python aplicar_tanda2_c6.py <carpeta del WMS> --aplicar  lo hace
#
# Cada cambio tiene que encontrar su texto UNA sola vez; si uno no lo encuentra, no se guarda nada. Solo toca el
# servidor (dos archivos .js). Las páginas se cambian a mano, que son tres sitios.
import io
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if len(sys.argv) < 2:
    sys.exit('uso: python aplicar_tanda2_c6.py <carpeta del WMS> [--aplicar]')
WMS = Path(sys.argv[1])
APLICAR = '--aplicar' in sys.argv

INVENTARIO = [
    # (texto de antes, texto de después)
    ('function obtenerDetalleConteo(conteoId) {', 'function obtenerDetalleConteo_(conteoId) {'),
    ('function registrarImpresionConteo(conteoId, responsable, usuarioId) {', 'function registrarImpresionConteo_(conteoId, responsable, usuarioId) {'),
    ('function guardarAvanceConteo(conteoId, updates) {', 'function guardarAvanceConteo_(conteoId, updates) {'),
    ('function agregarProductoExtraConteo(conteoId, prod) {', 'function agregarProductoExtraConteo_(conteoId, prod) {'),
    ('function calcularDiferencias(conteoId) {', 'function calcularDiferencias_(conteoId) {'),
    ('function guardarYFinalizar(conteoId, updates, cierreData, uid) {', 'function guardarYFinalizar_(conteoId, updates, cierreData, uid) {'),
    ('  const saveRes = guardarAvanceConteo(conteoId, updates);', '  const saveRes = guardarAvanceConteo_(conteoId, updates);'),
    ('  const diffRes = calcularDiferencias(conteoId);', '  const diffRes = calcularDiferencias_(conteoId);'),
    ('function cerrarConRecuento(conteoId, motivo, uid, itemsParaRecuento) {', 'function cerrarConRecuento_(conteoId, motivo, uid, itemsParaRecuento) {'),
    ('function cerrarConAjuste(conteoId, motivo, uid) {', 'function cerrarConAjuste_(conteoId, motivo, uid) {'),
    ('function guardarReferenciaSIC(conteoId, referenciaSic) {', 'function guardarReferenciaSIC_(conteoId, referenciaSic) {'),
    ('function cancelarConteo(conteoId, motivo, uid) {', 'function cancelarConteo_(conteoId, motivo, uid) {'),
    ('function getEstadoLogistico(conteoId) {', 'function getEstadoLogistico_(conteoId) {'),
]

PUERTAS_INVENTARIO = '''// ── Las puertas del conteo (Fase 0, tanda 2, C6; 30/11/2026) ─────────────────────────────────────────────────────────
// Las once funciones de este archivo que llama la pantalla del conteo. Cada una pide la sesión (el token lo pone el
// envoltorio del navegador, de primero) y llama a su trabajo, que termina en «_». Donde la página mandaba el usuario, ese
// puesto se conserva y SE IGNORA: el usuario es el de la sesión. Por eso «solo el usuario 1 cancela» ya no depende de lo
// que diga el navegador. Las otras funciones del servidor llaman a los trabajos, no a estas puertas.

function obtenerDetalleConteo(token, conteoId) {
  _sesion_(token);
  return obtenerDetalleConteo_(conteoId);
}

function getEstadoLogistico(token, conteoId) {
  _sesion_(token);
  return getEstadoLogistico_(conteoId);
}

function registrarImpresionConteo(token, conteoId, responsable, usuarioIgnorado) {
  const s = _sesion_(token);
  return registrarImpresionConteo_(conteoId, responsable, s.id);
}

// Guardar un renglón es lo que más se llama en todo el WMS. La respuesta dice cuánto tardó cada parte en el servidor
// (ms.sesion: comprobar la sesión; ms.trabajo: guardar), para poder medirlo sin adivinar.
function guardarAvanceConteo(token, conteoId, updates) {
  const t0 = Date.now();
  _sesion_(token);
  const t1 = Date.now();
  const r = guardarAvanceConteo_(conteoId, updates);
  if (r && typeof r === 'object') r.ms = { sesion: t1 - t0, trabajo: Date.now() - t1 };
  return r;
}

function agregarProductoExtraConteo(token, conteoId, prod) {
  _sesion_(token);
  return agregarProductoExtraConteo_(conteoId, prod);
}

function calcularDiferencias(token, conteoId) {
  _sesion_(token);
  return calcularDiferencias_(conteoId);
}

function guardarYFinalizar(token, conteoId, updates, cierreData, usuarioIgnorado) {
  const s = _sesion_(token);
  return guardarYFinalizar_(conteoId, updates, cierreData, s.id);
}

function cerrarConRecuento(token, conteoId, motivo, usuarioIgnorado, itemsParaRecuento) {
  const s = _sesion_(token);
  return cerrarConRecuento_(conteoId, motivo, s.id, itemsParaRecuento);
}

function cerrarConAjuste(token, conteoId, motivo, usuarioIgnorado) {
  const s = _sesion_(token);
  return cerrarConAjuste_(conteoId, motivo, s.id);
}

function guardarReferenciaSIC(token, conteoId, referenciaSic) {
  _sesion_(token);
  return guardarReferenciaSIC_(conteoId, referenciaSic);
}

function cancelarConteo(token, conteoId, motivo, usuarioIgnorado) {
  const s = _sesion_(token);
  return cancelarConteo_(conteoId, motivo, s.id);
}

'''
# Las puertas van justo antes de la región 2 (la lectura del detalle), que es donde empieza lo del conteo.
ANCLA_INVENTARIO = '''/**
 * ============================================================================
 * #REGION 2: LECTURA DE DETALLE Y DEPENDENCIAS (READ)'''

NOTIFICACIONES = [
    ('function enviarHojaConteoManual(conteoId, targetEmail) {', 'function enviarHojaConteoManual_(conteoId, targetEmail) {'),
    ('    const dataDiff = calcularDiferencias(currentId); ', '    const dataDiff = calcularDiferencias_(currentId); '),
    ('    const headerInfo = getHeaderInfoRapido(currentId); ', '    const headerInfo = getHeaderInfoRapido_(currentId); '),
    ('function getHeaderInfoRapido(id) {', 'function getHeaderInfoRapido_(id) {'),
]

PUERTAS_NOTIFICACIONES = '''// ── Las puertas del conteo que viven aquí (Fase 0, tanda 2, C6; 30/11/2026) ──────────────────────────────────────────
// Piden la sesión y llaman a su trabajo. construirHiloReportes_ (los correos de cierre) llama a los trabajos.

function enviarHojaConteoManual(token, conteoId, targetEmail) {
  _sesion_(token);
  return enviarHojaConteoManual_(conteoId, targetEmail);
}

function getHeaderInfoRapido(token, id) {
  _sesion_(token);
  return getHeaderInfoRapido_(id);
}

'''
ANCLA_NOTIFICACIONES = '// --- 3. ENVÍO MANUAL A USUARIO ---'


def aplicar(nombre, cambios, puertas, ancla):
    ruta = WMS / nombre
    t = io.open(ruta, encoding='utf-8', newline='').read()
    salto = '\r\n' if '\r\n' in t else '\n'
    mal = 0
    for viejo, nuevo in cambios:
        n = t.count(viejo)
        if n != 1:
            print('  MAL  %s: %d veces: %s' % (nombre, n, viejo[:70]))
            mal += 1
            continue
        t = t.replace(viejo, nuevo)
    ancla_archivo = ancla.replace('\n', salto)
    n = t.count(ancla_archivo)
    if n != 1:
        print('  MAL  %s: el ancla de las puertas aparece %d veces' % (nombre, n))
        mal += 1
    elif 'Las puertas del conteo' in t:
        print('  MAL  %s: las puertas ya estaban puestas' % nombre)
        mal += 1
    else:
        t = t.replace(ancla_archivo, puertas.replace('\n', salto) + ancla_archivo)
    print('  %s: %d cambios de nombre y %d puertas%s' % (nombre, len(cambios), puertas.count('\nfunction '), '' if not mal else ' · %d SIN APLICAR' % mal))
    return ruta, t, mal


resultados = [aplicar('Controller_Inventario.js', INVENTARIO, PUERTAS_INVENTARIO, ANCLA_INVENTARIO),
              aplicar('Controller_Notificaciones.js', NOTIFICACIONES, PUERTAS_NOTIFICACIONES, ANCLA_NOTIFICACIONES)]
if any(m for _, _, m in resultados):
    sys.exit('NO SE GUARDÓ NADA: hay cambios que no encontraron su texto.')
if not APLICAR:
    print('Todo encontrado. Con --aplicar se guarda.')
    sys.exit(0)
for ruta, t, _ in resultados:
    io.open(ruta, 'w', encoding='utf-8', newline='').write(t)
print('Guardado.')
