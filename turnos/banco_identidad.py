# -*- coding: utf-8 -*-
"""
banco_identidad.py - Identidad del corte 2 (F1): copia de usuarios, funciones, permisos, destinatarios,
códigos de vinculación, initData de Telegram, enlace de PC, sesiones y la bitácora de solo agregar.

    turnos\\.venv\\Scripts\\python turnos\\banco_identidad.py
"""
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pyodbc                                               # noqa: E402
import identidad as I                                       # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema   # noqa: E402
from repositorio_id import TZ, RepoIdentidad                # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 19, 9, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


print("1. Usuarios del WMS: normalización y copia")
debe(I.almacenes_de("101, 102, 202") == ["101", "102", "202"] and I.almacenes_de(101102) == ["101", "102"] and I.almacenes_de("") == [] and I.almacenes_de("203") == ["203"],
     "almacenes: con comas, pegados como número, vacío y uno solo")
u = I.normalizar_usuario({"id": " 7 ", "nombre": "Pedro P", "almacenes": 101102, "rol": "almacen", "activo": "TRUE", "correo": "p@x", "password": "no"})
debe(u == {"usuario_id": "7", "nombre": "Pedro P", "almacenes": "101,102", "rol": "ALMACEN", "activo": True, "correo": "p@x", "vistas": ""} and "password" not in u,
     "normalizar: recorta, mayúsculas en el rol, TRUE como texto, y la contraseña no entra")
base = base_de_pruebas("bident")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
repo = RepoIdentidad(base, reloj=reloj)
USUARIOS = [{"id": "1", "nombre": "Admin", "almacenes": "101,102,202,203", "rol": "ADMIN", "activo": True, "correo": "a@x"},
            {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True, "correo": ""},
            {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "ana@x"},
            {"id": "9", "nombre": "Carla", "almacenes": "202", "rol": "COMPRAS", "activo": True, "correo": "c@x"},
            {"id": "10", "nombre": "Gerente", "almacenes": "", "rol": "GERENCIA", "activo": True, "correo": "g@x"},
            {"id": "11", "nombre": "Auditora", "almacenes": "", "rol": "", "activo": True, "correo": "aud@x"}]      # 06/11: el auditor, aparte del almacén
r = repo.guardar_usuarios(USUARIOS)
debe(r == {"recibidos": 6, "nuevos": 6, "cambiados": 0, "desactivados": 0} and len(repo.usuarios()) == 6, "primera copia: 6 nuevos")
r = repo.guardar_usuarios([dict(x, rol="ADMIN") if x["id"] == "9" else x for x in USUARIOS if x["id"] != "10"])
debe(r["cambiados"] == 1 and r["desactivados"] == 1 and not repo.usuario("10")["activo"] and repo.usuario("9")["rol"] == "ADMIN", "segunda copia: uno cambió de rol, el que no vino quedó inactivo")
repo.guardar_usuarios(USUARIOS)
debe(repo.usuario("10")["activo"] and repo.usuario("9")["rol"] == "COMPRAS", "vuelve a venir: vuelve a estar activo con su rol")

print("\n2. Funciones, perfil y permisos")
repo.asignar_funcion("11", "auditor", "", por="1")
repo.asignar_funcion("9", "compras", "101,202", por="1")
repo.asignar_funcion("10", "aprobador_ajustes", "", por="1")
try:
    repo.asignar_funcion("8", "jefe", "", por="1")
    debe(False, "una función desconocida debió rechazarse")
except ValueError:
    debe(True, "una función desconocida se rechaza")
p7, p8, p9, p10, p1 = repo.perfil("7"), repo.perfil("11"), repo.perfil("9"), repo.perfil("10"), repo.perfil("1")
debe(p8["funciones"] == {"auditor": []} and p9["funciones"] == {"compras": ["101", "202"]} and p7["funciones"] == {}, "el perfil trae las funciones activas con sus almacenes")
debe(I.puede(p7, "atender", "101") and I.puede(p7, "contar", "102") and not I.puede(p7, "atender", "203"), "ALMACEN atiende y cuenta en sus almacenes, no en otros")
debe(not I.puede(p7, "aprobar_ajuste", "101") and I.puede(p10, "aprobar_ajuste", "203") and not I.puede(p8, "aprobar_ajuste", "101"), "aprobar ajustes: el aprobador sí, el almacenero y el auditor no")
debe(I.puede(p8, "investigar", "203") and not I.puede(p7, "investigar", "101"), "investigar: solo la función auditor (sin almacén = todos)")
debe(I.puede(p9, "autorizar_no_esperado", "101") and I.puede(p9, "autorizar_no_esperado", "203"), "COMPRAS autoriza en cualquier almacén por su rol")
debe(I.puede(p1, "administrar") and not I.puede(p7, "administrar") and I.puede(p1, "investigar", "101"), "ADMIN puede todo; nadie más administra")
repo.quitar_funcion("11", "auditor", por="1")
debe(repo.perfil("11")["funciones"] == {} and not I.puede(repo.perfil("11"), "investigar", "101"), "quitar la función la apaga")
repo.asignar_funcion("11", "auditor", "203", por="1")
debe(I.puede(repo.perfil("11"), "investigar", "203") and not I.puede(repo.perfil("11"), "investigar", "101"), "reasignada con almacén: solo ahí")

# 06/11: el auditor no es del almacén: ni rol ALMACEN ni encargado; ni encargado a quien ya es auditor
def rechazo(uid, funcion, almacenes=""):
    try:
        repo.asignar_funcion(uid, funcion, almacenes, por="1")
    except I.FuncionProhibida as e:
        return str(e)
    return ""


r_ana = rechazo("8", "auditor")
debe(r_ana.startswith("No se puede: Ana es del almacén (rol ALMACEN)") and "auditor" not in repo.perfil("8")["funciones"],
     "06/11: auditor a Ana (rol ALMACEN) se rechaza con un mensaje claro: «%s»" % r_ana)
repo.asignar_funcion("1", "encargado", "101", por="1")
r_enc = rechazo("1", "auditor")
debe(r_enc.startswith("No se puede: Admin es encargado") and "quítele antes la función encargado" in r_enc and set(repo.perfil("1")["funciones"]) == {"encargado"},
     "06/11: auditor a quien ya es encargado (el Admin, encargado del 101), tampoco: «%s»" % r_enc)
r_aud = rechazo("11", "encargado", "101")
debe(r_aud.startswith("No se puede: Auditora es auditor") and set(repo.perfil("11")["funciones"]) == {"auditor"},
     "06/11: y al revés: encargado a quien ya es auditor se rechaza: «%s»" % r_aud)
repo.quitar_funcion("1", "encargado", por="1")
debe(rechazo("1", "auditor") == "" and rechazo("1", "auditor", "101") == "" and repo.quitar_funcion("1", "auditor", por="1"),
     "quitada la de encargado, el Admin sí puede ser auditor (y reasignarla no choca consigo misma)")
debe(rechazo("7", "encargado", "101") == "" and repo.quitar_funcion("7", "encargado", por="1"), "encargado a Pedro (ALMACEN) sigue permitido")
debe(I.funcion_prohibida("auditor", {"nombre": "X", "rol": "GERENCIA"}, ["aprobador_ajustes"]) == "" and I.funcion_prohibida("compras", {"nombre": "X", "rol": "ALMACEN"}, ["encargado"]) == "",
     "las demás combinaciones no cambian (auditor con gerencia; compras a alguien del almacén)")
# lo que ya estaba en la base antes de la regla: se lista y no se borra
with repo._con() as con:
    con.ejecutar("INSERT INTO {i}.funcion (usuario_id, funcion, almacenes, asignada_por, asignada_en, activa) VALUES ('8', 'auditor', '', '1', '2026-11-01T00:00:00-04:00', 1)")
    con.ejecutar("INSERT INTO {i}.funcion (usuario_id, funcion, almacenes, asignada_por, asignada_en, activa) VALUES ('11', 'encargado', '101', '1', '2026-11-01T00:00:00-04:00', 1)")
cf = repo.funciones_en_conflicto()
debe(sorted((c["usuario_id"], c["motivo"]) for c in cf) == [("11", "auditor y también es encargado"), ("8", "auditor y tiene el rol ALMACEN")]
     and any("encargado (101)" in c["funciones"] for c in cf if c["usuario_id"] == "11"),
     "06/11: las funciones viejas que chocan se listan: la Auditora encargada del 101 y Ana auditora con rol ALMACEN (%s)" % cf)
import correr  # noqa: E402
lineas = correr.avisos_funciones(repo)
debe(len(lineas) == 2 and all(l.startswith("AVISO: ") and "no se quita sola" in l for l in lineas) and any("Ana (#8, ALMACEN)" in l for l in lineas)
     and any("Auditora (#11, sin rol)" in l for l in lineas), "al arrancar salen dos AVISO, uno por persona (%s)" % lineas[0][:90])
debe("auditor" in repo.perfil("8")["funciones"] and "encargado" in repo.perfil("11")["funciones"], "y nada se borra solo: siguen ahí hasta que el Admin las quite")
repo.quitar_funcion("8", "auditor", por="1")
repo.quitar_funcion("11", "encargado", por="1")
debe(repo.funciones_en_conflicto() == [], "quitadas a mano, la lista queda vacía")
repo.guardar_usuarios([x for x in USUARIOS if x["id"] != "7"])
debe(repo.perfil("7")["activo"] is False and not I.puede(repo.perfil("7"), "atender", "101"), "un usuario que el WMS dejó de mandar no puede nada")
repo.guardar_usuarios(USUARIOS)

print("\n3. Destinatarios")
perfiles = repo.perfiles()
debe(I.destinatarios(perfiles, {"rol": "ALMACEN", "almacen": "101"}) == [], "sin vínculos de Telegram nadie recibe por Telegram")
debe([p["usuario_id"] for p in I.destinatarios(perfiles, {"rol": "ALMACEN", "almacen": "101", "canal": "correo"})] == ["8"], "por correo, solo el que tiene correo (Pedro no tiene)")

print("\n3b. Modo desarrollo: un usuario con todos los roles y funciones (28/10)")
repo_dev = RepoIdentidad(base, reloj=reloj, dev_todas="9")
pd = repo_dev.perfil("9")
debe(pd["todas_funciones"] and I.puede(pd, "atender", "101") and I.puede(pd, "investigar", "203") and I.puede(pd, "aprobar_ajuste", "101") and I.puede(pd, "administrar"),
     "con TURNOS_DEV_TODAS_FUNCIONES, Carla (COMPRAS del 202) atiende, investiga, aprueba y administra en cualquier almacén")
debe(not repo.perfil("9").get("todas_funciones") and not I.puede(repo.perfil("9"), "atender", "101"), "sin el ajuste, la misma Carla es la de siempre")
debe(not repo_dev.perfil("8").get("todas_funciones"), "el ajuste es para un solo usuario")
pdev = repo_dev.perfiles()
debe([p["usuario_id"] for p in I.destinatarios(pdev, {"rol": "ALMACEN", "almacen": "101", "canal": "correo"})] == ["8", "9"], "recibe los avisos de ALMACEN del 101 sin ser ALMACEN")
debe(sorted(p["usuario_id"] for p in I.destinatarios(pdev, {"funcion": "auditor", "canal": "correo"})) == ["11", "9"], "y los de la función auditor sin tenerla (la Auditora la tiene en el 203)")
debe([p["usuario_id"] for p in I.destinatarios(pdev, {"funcion": "auditor", "canal": "correo", "excluir": ["9"]})] == ["11"], "pero excluir sigue mandando (quien contó no recuenta)")
debe(I.destinatarios(pdev, {"funcion": "auditor"}) == [], "por Telegram solo si está vinculado, como todos")

print("\n4. Códigos y vínculos")
c7 = repo.crear_codigo("7", por="1")
c8 = repo.crear_codigo("8", por="1")
debe(len(c7["codigo"]) == 6 and c7["codigo"].isdigit() and c7["vence_en"] == reloj.t + timedelta(minutes=15), "código de 6 dígitos que vence en 15 min")
est, v = repo.canjear_codigo(c7["codigo"], 5551, "Pedro (@pp)")
debe(est == "ok" and v["usuario_id"] == "7" and v["telegram_id"] == 5551 and repo.vinculo_por_telegram(5551)["usuario_id"] == "7", "canjear vincula el Telegram con el usuario")
debe(repo.canjear_codigo(c7["codigo"], 5552)[0] == "usado", "el mismo código no sirve dos veces")
debe(repo.canjear_codigo("000000", 5552)[0] in ("no_existe", "usado", "vencido") and repo.canjear_codigo("abc", 5552)[0] == "no_existe", "un código inexistente no vincula")
debe(repo.canjear_codigo(c8["codigo"], 5551)[0] == "telegram_ocupado", "un Telegram ya vinculado a otro usuario no toma un segundo")
reloj.mas(minutes=16)
debe(repo.canjear_codigo(c8["codigo"], 5558)[0] == "vencido", "a los 16 minutos el código venció")
c8b = repo.crear_codigo("8", por="1")
repo.guardar_usuarios([x for x in USUARIOS if x["id"] != "8"])
debe(repo.canjear_codigo(c8b["codigo"], 5558)[0] == "usuario_inactivo", "un usuario inactivo en el WMS no se vincula")
repo.guardar_usuarios(USUARIOS)
c8c = repo.crear_codigo("8", por="1")
debe(repo.canjear_codigo(c8b["codigo"], 5558)[0] == "vencido" and repo.canjear_codigo(c8c["codigo"], 5558)[0] == "ok", "un código nuevo invalida el anterior del mismo usuario")
c7b = repo.crear_codigo("7", por="1")
est, v2 = repo.canjear_codigo(c7b["codigo"], 7777, "Pedro nuevo tel")
debe(est == "ok" and v2["telegram_id"] == 7777 and repo.vinculo_por_telegram(5551) is None, "el mismo usuario con otro Telegram: relevo, el anterior se cierra")
debe(repo.canjear_codigo(repo.crear_codigo("11", por="1")["codigo"], 5560, "Auditora")[0] == "ok", "la Auditora vincula su Telegram")
perfiles = repo.perfiles()
debe([p["usuario_id"] for p in I.destinatarios(perfiles, {"rol": "ALMACEN", "almacen": "101"})] == ["7", "8"] and
     [p["usuario_id"] for p in I.destinatarios(perfiles, {"rol": "ALMACEN", "almacen": "101", "excluir": ["7"]})] == ["8"] and
     [p["usuario_id"] for p in I.destinatarios(perfiles, {"funcion": "auditor", "almacen": "203"})] == ["11"] and
     I.destinatarios(perfiles, {"funcion": "auditor", "almacen": "101"}) == [] and
     I.destinatarios(perfiles, {"funcion": "aprobador_ajustes", "almacen": "101"}) == [], "destinatarios: rol por almacén, excluir, función con almacén; el aprobador sin Telegram no recibe")
# 04/11: la oficina, por almacén. Carla es COMPRAS del 202; Gloria, COMPRAS sin almacenes en el WMS; Casa, COMPRAS del 101 con la
# función compras sin almacenes propios (cubre los del usuario); Gerencia no se filtra.
of = [I.perfil({"usuario_id": u, "nombre": u, "rol": r, "almacenes": a, "activo": True, "correo": u + "@x"}, fs)
      for u, r, a, fs in (("9", "COMPRAS", "202", []), ("30", "COMPRAS", "", []), ("31", "COMPRAS", "101,102", [{"funcion": "compras", "almacenes": ""}]),
                          ("32", "FINANZAS", "203", [{"funcion": "contabilidad", "almacenes": ""}]), ("33", "GERENCIA", "202", []))]
quien = lambda regla: [p["usuario_id"] for p in I.destinatarios(of, dict(regla, canal="correo"))]                  # noqa: E731
etapas = {"roles": ["COMPRAS", "FINANZAS"], "funciones": ["compras", "contabilidad"]}
debe(quien(dict(etapas, almacen="101")) == ["30", "31"] and quien(dict(etapas, almacen="202")) == ["9", "30"] and quien(dict(etapas, almacen="203")) == ["30", "32"],
     "04/11: un camión del 101 a Compras del 101 (y a quien no tiene almacenes), no a la del 202 ni a Contabilidad del 203")
debe(quien({"rol": "COMPRAS", "funcion": "compras", "almacen": "202"}) == ["9", "30"] and quien({"rol": "GERENCIA", "almacen": "101"}) == ["33"] and quien(etapas) == ["9", "30", "31", "32"],
     "la función compras sin almacenes cubre los del usuario (Casa, del 101, no recibe lo del 202); Gerencia no se filtra; sin almacén en el evento, todos")
debe(repo.desvincular("8", por="1") and repo.vinculo_por_usuario("8") is None and not repo.desvincular("8", por="1"), "desvincular corta el vínculo; dos veces no hace nada")

print("\n5. initData de Telegram")
TOKEN = "123456:ABC-prueba"
ahora_ts = int(time.time())
campos = {"query_id": "AAEx", "user": {"id": 7777, "first_name": "Pedro", "username": "pp", "language_code": "es"}, "auth_date": str(ahora_ts - 60)}
init = I.firmar_init_data(campos, TOKEN)
ok, datos, motivo = I.verificar_init_data(init, TOKEN, ahora_ts)
debe(ok and datos["user"]["id"] == 7777 and datos["query_id"] == "AAEx", "firma válida: devuelve el usuario (%s)" % motivo)
debe(I.verificar_init_data(init, "otro:token", ahora_ts)[2] == "firma inválida", "otro token: firma inválida")
debe(I.verificar_init_data(init.replace("Pedro", "Pedra"), TOKEN, ahora_ts)[2] == "firma inválida", "un byte cambiado: firma inválida")
debe(I.verificar_init_data(init, TOKEN, ahora_ts + 25 * 3600)[2] == "initData vencida", "más de 24 h: vencida")
debe(I.verificar_init_data(I.firmar_init_data({"auth_date": str(ahora_ts), "query_id": "x"}, TOKEN), TOKEN, ahora_ts)[2] == "sin usuario", "sin usuario: se rechaza")
debe(I.verificar_init_data(init, "", ahora_ts)[2] == "sin token del bot" and I.verificar_init_data("", TOKEN, ahora_ts)[2] == "sin firma", "sin token o sin datos: se rechaza")
debe(repo.perfil_por_telegram(7777)["usuario_id"] == "7" and repo.perfil_por_telegram(5551) is None, "del Telegram al perfil, solo con vínculo vivo")

print("\n6. Enlace de PC y sesiones")
tok = repo.crear_enlace_pc("7")
debe(len(tok) > 30 and repo.canjear_enlace_pc("malo") is None, "un token inventado no abre sesión")
s = repo.canjear_enlace_pc(tok, ip="192.168.4.9")
debe(s and s["origen"] == "pc" and s["vence_en"] == reloj.t + timedelta(hours=12), "el enlace abre una sesión de PC de 12 h")
debe(repo.canjear_enlace_pc(tok) is None, "el mismo enlace no abre una segunda")
tok2 = repo.crear_enlace_pc("7")
reloj.mas(minutes=11)
debe(repo.canjear_enlace_pc(tok2) is None, "a los 11 minutos el enlace venció")
debe(repo.sesion(s["sesion_id"])["usuario_id"] == "7", "la sesión vale y se renueva su última actividad")
st = repo.crear_sesion("7", "telegram")
debe(repo.sesion(st["sesion_id"]) is not None, "sesión nacida de Telegram vale mientras haya vínculo")
repo.desvincular("7", por="1")
debe(repo.sesion(st["sesion_id"]) is None and repo.sesion(s["sesion_id"]) is None, "desvincular cierra todas las sesiones del usuario")
s2 = repo.crear_sesion("8", "dev")
reloj.mas(hours=13)
debe(repo.sesion(s2["sesion_id"]) is None, "a las 13 h la sesión venció")
s3 = repo.crear_sesion("8", "dev")
debe(repo.cerrar_sesion(s3["sesion_id"]) and repo.sesion(s3["sesion_id"]) is None, "cerrar sesión")
debe(repo.crear_sesion("99", "dev") is None, "un usuario que no existe no tiene sesión")

print("\n7. Bitácora de solo agregar")
b = repo.bitacora("usuario", "7")
acciones = [x["accion"] for x in b]
debe("vinculado" in acciones and "desvinculado" in acciones and "sesion" in acciones and all(x["ts"].tzinfo is not None for x in b), "la bitácora del usuario 7 tiene sus movimientos, con hora con zona")
with conectar(base) as con:
    for sql in ("UPDATE {b}.movimiento SET accion = 'x' WHERE entidad_id = '7'", "DELETE FROM {b}.movimiento WHERE entidad_id = '7'"):
        try:
            con.ejecutar(sql)
            debe(False, "la bitácora aceptó " + sql.split()[0])
        except pyodbc.Error as e:
            debe("solo agregar" in str(e), "la bitácora rechaza " + sql.split()[0])
debe(len(repo.bitacora("usuario", "7")) == len(b), "y sigue igual")
repo.error("prueba", "detalle")
with conectar(base) as con:
    debe(con.escalar("SELECT COUNT(*) FROM {b}.error") == 1, "los errores se anotan en bit.error")

print()
if fallas:
    print("BANCO DE IDENTIDAD: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE IDENTIDAD: todo en orden")
