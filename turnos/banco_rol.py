# -*- coding: utf-8 -*-
"""
banco_rol.py - El rol de prueba del usuario de desarrollo (rol_prueba.py, probar_rol.py; 03/11/2026).

    turnos\\.venv\\Scripts\\python turnos\\banco_rol.py

1. El archivo: poner, leer, quitar con «todo»; un rol desconocido se rechaza.
2. Con cada rol: el rol y las funciones del perfil, lo que puede hacer y qué avisos del 101 le llegan (con el Avisador de
   verdad y avisos.json de verdad: transición de auditoría encendida, así que lo del bot de auditoría va al ADMIN).
3. Sin reiniciar: el cambio de archivo se ve en la consulta siguiente; «todo» vuelve a todos los roles.
4. Solo el usuario de desarrollo, nunca los demás; en producción el servicio no lo lee; los bancos no ven el archivo real.

Usa Recepcion_pruebas con el prefijo p_brol_ y un archivo de rol temporal: no toca el rol que tengas puesto.
"""
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import identidad as I                                         # noqa: E402
import rol_prueba as RP                                       # noqa: E402
from almacen import Almacen                                   # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from eventos import Avisador                                  # noqa: E402
from parametros import Parametros                             # noqa: E402
from repositorio_av import RepoAvisos                         # noqa: E402
from repositorio_id import RepoIdentidad                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


tmp = Path(tempfile.mkdtemp(prefix="brol_"))
archivo = tmp / "rol_de_prueba.json"

print("1. El archivo")
debe(RP.leer(archivo) is None, "sin archivo, no hay rol de prueba")
v = RP.poner("compras", "2", archivo)
debe(v["rol"] == "compras" and RP.leer(archivo)["usuario"] == "2", "poner «compras» para el 2 y leerlo")
try:
    RP.poner("jefe", "2", archivo)
    debe(False, "un rol desconocido se rechaza")
except ValueError as e:
    debe("Rol desconocido" in str(e) and RP.leer(archivo)["rol"] == "compras", "un rol desconocido se rechaza y deja el que había")
RP.poner("todo", "2", archivo)
debe(not archivo.exists() and RP.leer(archivo) is None, "«todo» quita el archivo")

base = base_de_pruebas("brol")
preparar_esquema(base, reiniciar=True)
alm = Almacen(base)
ids = RepoIdentidad(base, dev_todas="2", rol_prueba=str(archivo), dev_usuarios=("2", ""))
ids.guardar_usuarios([{"id": "2", "nombre": "Raúl Patrón", "almacenes": "101", "rol": "ADMIN", "activo": True, "correo": "Raúl@prueba"},
                      {"id": "7", "nombre": "Clara Inventada", "almacenes": "101", "rol": "ALMACEN", "activo": True},
                      {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True}])
for uid, f, a in (("2", "auditor", ""), ("7", "encargado", "101"), ("20", "compras", "")):
    ids.asignar_funcion(uid, f, a, por="1")
# 06/11: como en la base real, el usuario de desarrollo tiene además «encargado» del 101 de antes de la regla (auditor y encargado a la
# vez ya no se puede asignar): entra directo, como dato viejo, y sale en la lista de lo que choca
with ids._con() as con:
    con.ejecutar("INSERT INTO {i}.funcion (usuario_id, funcion, almacenes, asignada_por, asignada_en, activa) VALUES ('2', 'encargado', '101', 'sistema', '2026-11-02T00:00:00-04:00', 1)")
debe([c["usuario_id"] for c in ids.funciones_en_conflicto()] == ["2"], "06/11: el usuario de desarrollo con auditor y encargado sale en la lista de lo que choca (no se quita solo)")
for uid in ("2", "7", "20"):
    ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], 1000 + int(uid), "tg" + uid)
rav = RepoAvisos(base)
par = Parametros(None)
av = Avisador(ids, rav, par.plazos_aviso, None, puertas=["101", "202", "203"], calendario=par.calendario, config=par.avisos_config)
TIPOS = [                                                     # los de avisos.json que salen (ajuste.referencia y resumen.diario no tienen «para»)
    "viaje.en_camino", "turno.nuevo", "conteo.asignar", "llegada.lista", "llegada.confirmar", "salida.pendiente", "conteo.recuento", "diferencias.aviso",
    "jornada.manana", "jornada.cierre", "etapa.en_camino", "etapa.llego", "etapa.contando", "etapa.recibiendo", "etapa.finalizada", "etapa.excepcion",
    "no_esperado.autorizar", "conduce.devolucion", "diferencia.decidir", "ajuste.aprobar", "investigacion.asignada", "investigacion.vence",
    "diferencia.menor_acumulada", "entrada.pendiente", "devolucion.pendiente"]
n_ev = [0]


def le_llegan(uid="2"):
    """Los tipos de aviso del 101 que le llegan a uid por Telegram: se emite cada uno de verdad y se mira a quién se programó."""
    out = set()
    for t in TIPOS:
        n_ev[0] += 1
        eid, _n = av.emitir(t, "prueba", "x%d" % n_ev[0], "101", {"linea1": t, "linea2": "prueba"})
        if any(str(a["destinatario_id"]) == uid and a["clase"] == "aviso" for a in rav.avisos_de(eid)):
            out.add(t)
    return out


ALMACEN = {"viaje.en_camino", "turno.nuevo", "conteo.asignar", "llegada.lista", "conteo.recuento", "diferencias.aviso", "jornada.manana"}
ENCARGADO = {"llegada.confirmar", "salida.pendiente", "jornada.cierre", "conduce.devolucion", "devolucion.pendiente"}
ETAPAS = {"etapa.en_camino", "etapa.llego", "etapa.contando", "etapa.recibiendo", "etapa.finalizada"}
AUDITORIA = {"diferencia.decidir", "ajuste.aprobar", "investigacion.asignada", "investigacion.vence", "diferencia.menor_acumulada", "entrada.pendiente"}
ESPERADO = {
    "encargado": (ALMACEN | ENCARGADO, {"atender", "contar", "recontar", "llegada", "confirmar_llegada", "camion_salio", "cancelar_turnos_cierre", "devolver"}),
    "equipo": (ALMACEN, {"atender", "contar", "recontar", "llegada"}),
    "compras": (ETAPAS | {"etapa.excepcion", "no_esperado.autorizar", "conduce.devolucion"}, {"autorizar_no_esperado", "decidir_sobrante", "ver_oficina", "resumen"}),
    "contabilidad": (ETAPAS, {"ver_oficina", "resumen"}),
    "gerencial": (set(), {"aprobar_ajuste", "ver_oficina", "ver_expediente", "resumen"}),
    "auditor": (set(), {"decidir_diferencia", "investigar", "ver_expediente"}),
    "admin": (AUDITORIA, set(I.ACCIONES) - {"ver"}),
}

print("\n2. Con cada rol: el perfil, lo que puede y lo que le llega")
debe(ids.perfil("2")["todas_funciones"] and le_llegan() >= ALMACEN | ENCARGADO | ETAPAS | AUDITORIA, "sin rol de prueba: todas las funciones y le llega todo (lo de hoy)")
for rol, (avisos, acciones) in ESPERADO.items():
    RP.poner(rol, "2", archivo)
    p = ids.perfil("2")
    r = RP.ROLES[rol]
    debe(p["rol"] == r["rol"] and set(p["funciones"]) == set(r["funciones"]) and not p["todas_funciones"] and p["es_admin"] == (rol == "admin")
         and p["telegram_id"] and p["nombre"] == "Raúl Patrón",
         "%s: rol %s, funciones %s, sin todas las funciones; conserva su Telegram y su nombre" % (rol, r["rol"] or "(ninguno)", ", ".join(r["funciones"]) or "ninguna"))
    puede = {a for a in I.ACCIONES if a != "ver" and I.puede(p, a, "101")}
    debe(puede == acciones, "%s: puede %s%s" % (rol, ", ".join(sorted(puede)) or "nada", "" if puede == acciones else " (se esperaba %s)" % ", ".join(sorted(acciones))))
    llegan = le_llegan()
    debe(llegan == avisos, "%s: le llegan %d avisos%s" % (rol, len(llegan), (": " + ", ".join(sorted(llegan))) if len(llegan) <= 6 else "")
         + ("" if llegan == avisos else " — sobran %s, faltan %s" % (sorted(llegan - avisos), sorted(avisos - llegan))))

print("\n3. Sin reiniciar, y de vuelta a todo")
RP.poner("equipo", "2", archivo)
debe(ids.perfil("2")["rol"] == "ALMACEN" and "encargado" not in ids.perfil("2")["funciones"], "el mismo repositorio ve el cambio a «equipo» en la consulta siguiente")
RP.poner("encargado", "2", archivo)
debe("encargado" in ids.perfil("2")["funciones"], "y el cambio a «encargado» (la llegada en dos pasos sin tocar a Pedro)")
RP.poner("todo", "2", archivo)
p = ids.perfil("2")
debe(p["todas_funciones"] and p["rol"] == "ADMIN" and set(p["funciones"]) == {"auditor", "encargado"}, "«todo»: vuelve a su rol del WMS con todas las funciones (TURNOS_DEV_TODAS_FUNCIONES)")

print("\n4. Solo el usuario de desarrollo, nunca en producción")
RP.poner("compras", "7", archivo)
debe(ids.perfil("7")["rol"] == "ALMACEN" and "encargado" in ids.perfil("7")["funciones"], "un archivo que nombra a otro usuario (Pedro) no le cambia nada: solo vale para el de desarrollo")
RP.poner("compras", "2", archivo)
p7 = [x for x in ids.perfiles() if x["usuario_id"] == "7"][0]
p2 = [x for x in ids.perfiles() if x["usuario_id"] == "2"][0]
debe(p2["rol"] == "COMPRAS" and p7["rol"] == "ALMACEN" and "encargado" in p7["funciones"], "perfiles() (los destinatarios): el 2 con su rol de prueba, Pedro igual que siempre")
debe(RepoIdentidad(base, dev_todas="2", rol_prueba=None, dev_usuarios=("2",)).perfil("2")["rol"] == "ADMIN", "sin archivo configurado (producción), el rol de prueba no se lee")
from servicio import crear_app                                # noqa: E402
cfg_p = Config(ruta_env=tmp / "no.env", usar_entorno=False, extra={"TURNOS_ENTORNO": "produccion", "TURNOS_ROL_PRUEBA": str(archivo), "TURNOS_DEV_TODAS_FUNCIONES": "2",
                                                                    "TURNOS_PARAMETROS_DIR": str(AQUI / "parametros"), "TURNOS_TELEGRAM_MODO": "apagado"})
app_p = crear_app(cfg_p, alm, Parametros(cfg_p.parametros_dir))
debe(app_p.extensions["turnos"]["ids"].rol_prueba is None and app_p.extensions["turnos"]["ids"].perfil("2")["rol"] == "ADMIN", "el servicio en producción no le pasa el archivo a la identidad: el 2 sigue ADMIN")
debe(Config(ruta_env=tmp / "no.env", usar_entorno=False).rol_prueba == "" and Config().rol_prueba.endswith("rol_de_prueba.json"),
     "los bancos (sin el .env real) no ven el archivo real; el servicio con el .env real, sí")
RP.poner("todo", "2", archivo)

print()
if fallas:
    print("BANCO DEL ROL DE PRUEBA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DEL ROL DE PRUEBA: todo en orden")
