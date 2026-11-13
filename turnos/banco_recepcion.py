# -*- coding: utf-8 -*-
"""
banco_recepcion.py - La recepción como proceso del servicio (corte 2, F2a): las reglas puras con paridad
contra los casos de Node de turnosCalcularPendiente, la lectura del SIC con un SIC de mentira, y el
repositorio rec/copia sobre SQL Server.

    turnos\\.venv\\Scripts\\python turnos\\banco_recepcion.py

Usa Recepcion_pruebas con el prefijo p_brec_ (sus propias tablas, limpias en cada corrida).
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import recepcion as R                                                       # noqa: E402
from almacen import TZ                                                      # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema, version_esquema   # noqa: E402
from config import Config                                                   # noqa: E402
from repositorio_rec import RepoRecepcion                                   # noqa: E402
from sic_lectura import SIC, ErrorSIC                                       # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def oc(**o):
    base = {"orden": "10102337", "fecha": "2026-08-20", "referencia": "", "articuloId": "1652", "masterId": "1652", "factor": 1,
            "descripcion": "VASO #7", "cantidad": 0, "oferta": 0, "recCantidad": 0, "recOferta": 0}
    base.update(o)
    return base


def rec(**o):
    base = {"conteoId": "REC-1", "estado": "Abierto", "entradaERP": False, "estadoLogistica": "",
            "lineas": [{"masterId": "'1652", "esperado": 100, "recibido": None, "ordenes": [{"orden": "10102337"}]}]}
    base.update(o)
    return base


# ── 1. paridad con Node ───────────────────────────────────────────────────────
print("1. Lo pendiente: los mismos casos que pruebas_wms/turnos_logica.test.js")
f = R.pendiente_por_oc([oc(cantidad=100, recCantidad=30)], [])
debe(len(f) == 1 and f[0]["pendienteSIC"] == 70 and f[0]["pendiente"] == 70, "cantidad − entradas, por OC y master")
debe(R.pendiente_por_oc([oc(cantidad=100, oferta=10, recCantidad=100, recOferta=0)], [])[0]["pendiente"] == 10, "la oferta que no llegó sigue pendiente")
debe(R.pendiente_por_oc([oc(cantidad=100, oferta=10, recCantidad=100, recOferta=10)], [])[0]["pendiente"] == 0, "cantidad + oferta completas: nada pendiente")
debe(R.pendiente_por_oc([oc(cantidad=50, oferta=0, recCantidad=50, recOferta=5)], [])[0]["pendiente"] == 0, "oferta recibida de más no vuelve negativo el pendiente")
debe(R.pendiente_por_oc([oc(cantidad=100, oferta=10, recCantidad=60, recOferta=6)], [])[0]["pendiente"] == 44, "parcial: 60 + 6 de 100 + 10")
f = R.pendiente_por_oc([oc(articuloId="1653", masterId="1652", factor=12, cantidad=5), oc(articuloId="1652", masterId="1652", factor=1, cantidad=7)], [])
debe(len(f) == 1 and f[0]["pendiente"] == 67 and sorted(f[0]["articulos"]) == ["1652", "1653"], "factor: presentaciones al master")
lineas = [oc(cantidad=100)]
debe(R.pendiente_por_oc(lineas, [rec()])[0]["pendiente"] == 0, "REC abierta sin entrada: la misma OC no se ofrece dos veces")
parcial = rec(lineas=[{"masterId": "1652", "esperado": 100, "recibido": 40, "ordenes": [{"orden": "10102337"}]}])
debe(R.pendiente_por_oc(lineas, [parcial])[0]["pendiente"] == 60, "entrega parcial: se ofrece el resto")
debe(R.pendiente_por_oc(lineas, [rec(estado="Cancelado")])[0]["pendiente"] == 100, "REC cancelada: no descuenta")
debe(R.pendiente_por_oc(lineas, [rec(estado="Cancelado - No Cumplimiento")])[0]["pendiente"] == 100, "«Cancelado - No Cumplimiento» tampoco")
debe(R.pendiente_por_oc(lineas, [rec(entradaERP=True)])[0]["pendiente"] == 100, "con entrada: ya la descuenta el SIC")
debe(R.pendiente_por_oc(lineas, [rec(estadoLogistica="Exportado ERP")])[0]["pendiente"] == 100, "«Exportado ERP»: ídem")
f = R.pendiente_por_oc(lineas, [rec()])[0]
debe(f["recs"] == ["REC-1"] and f["reservado"] == 100, "la fila dice qué REC la reserva y cuánto")
lineas = [oc(orden="A", fecha="2026-07-01", cantidad=50), oc(orden="B", fecha="2026-09-01", cantidad=50)]
nueva = {"conteoId": "REC-2", "estado": "Abierto", "lineas": [{"masterId": "1652", "esperado": 30, "recibido": None, "ordenes": [{"orden": "B", "cantidad": 30}]}]}
debe([[x["orden"], x["pendiente"]] for x in R.pendiente_por_oc(lineas, [nueva])] == [["A", 50], ["B", 20]], "REC con cantidad por OC: tope exacto")
vieja = {"conteoId": "REC-3", "estado": "Finalizado", "lineas": [{"masterId": "1652", "esperado": 70, "recibido": None, "ordenes": [{"orden": "B"}, {"orden": "A"}]}]}
debe([[x["orden"], x["pendiente"]] for x in R.pendiente_por_oc(lineas, [vieja])] == [["A", 0], ["B", 30]], "REC vieja con varias OC: primero la A (más vieja)")
ajena = {"conteoId": "REC-4", "estado": "Abierto", "lineas": [{"masterId": "1652", "esperado": 10, "ordenes": [{"orden": "Z"}]}]}
debe([x["pendiente"] for x in R.pendiente_por_oc(lineas, [ajena])] == [50, 50], "una OC que no es de este proveedor no estorba")
debe(R.restar_meses("2026-10-14", 1) == "2026-09-14" and R.restar_meses("2026-10-14", 10) == "2025-12-14", "restar meses: un mes y cruzando el año")
debe(R.restar_meses("2026-03-31", 1) == "2026-02-28" and R.restar_meses("2024-03-31", 1) == "2024-02-29", "fin de mes y bisiesto")
filas = R.pendiente_por_oc([oc(orden="VIEJA", fecha="2020-01-09", cantidad=5), oc(orden="NUEVA", fecha="2026-10-01", cantidad=5),
                            oc(orden="MEDIA", fecha="2026-08-20", cantidad=5), oc(orden="SIN", fecha="2026-10-02", cantidad=5, recCantidad=5)], [])
r = R.ocs_desde(filas, R.restar_meses("2026-10-14", 1), "2026-10-14")
debe([o["orden"] for o in r["ocs"]] == ["NUEVA"] and r["masAntiguas"] == 2 and r["desde"] == "2026-09-14", "OC por mes: solo la de octubre; dos más antiguas")
r = R.ocs_desde(filas, R.restar_meses("2026-10-14", 2), "2026-10-14")
debe([o["orden"] for o in r["ocs"]] == ["NUEVA", "MEDIA"] and r["ocs"][1]["dias"] == 55, "dos meses: entra la de agosto, más recientes primero, con sus días")
filas_sql = R.lineas_desde_sql([{"OrdenID": 10102337, "Fecha": "2026-08-20", "ReferenciaID": None, "ArticuloID": "1653 ", "MasterID": "1652", "Factor": 12,
                                 "Descripcion": "VASO #7 CAJA", "MasterNombre": "VASO #7", "UMB": "UNIDAD ", "Cantidad": 5, "Oferta": None, "RecCantidad": 0, "RecOferta": 0}])
debe(filas_sql[0]["orden"] == "10102337" and filas_sql[0]["articuloId"] == "1653" and filas_sql[0]["umb"] == "UNIDAD" and filas_sql[0]["oferta"] == 0, "las filas del SIC se normalizan (texto, espacios, nulos)")

# ── 2. claves, referencia e IDs ──────────────────────────────────────────────
print("2. Clave de factura, referencia e IDs")
debe(R.clave_documento("0006231-2333") == "62312333" and R.clave_documento("FA-0458429") == "FA0458429" and R.clave_documento("a31-006168") == "A31006168",
     "clave del documento: letras y números, sin ceros al frente (los internos se quedan)")
debe(R.clave_factura("1-01-23456-7", "77", "F-0012") == "101234567|F0012", "RNC|documento")
debe(R.clave_factura("", "77", "F-0012") == "DPE:77|F0012" and R.clave_factura(None, " 77 ", "12") == "DPE:77|12", "sin RNC: DPE:proveedor|documento")
debe(R.referencia_rec("PLASTIFAR SA", "14/10") == "REC - PLASTIFAR SA - 14/10", "referencia: el formato que lee el cierre")
debe(R.referencia_rec("ACME - DIVISIÓN NORTE", "14/10").split(" - ")[1] == "ACME – DIVISIÓN NORTE", "un « - » dentro del nombre no parte la referencia")
m = datetime(2026, 10, 19, 9, 5, tzinfo=TZ)
debe(R.rec_id("REC", m, 7) == "REC-20261019-0905-007" and R.rec_id("RCT", m, 12) == "RCT-20261019-0905-012", "REC-yyyyMMdd-HHmm-NNN")

# ── 3. la atención: consolidar, repartir, armar ──────────────────────────────
print("3. Consolidar por master, repartir FIFO y armar la REC")
filas = R.pendiente_por_oc([oc(orden="A", fecha="2026-07-01", cantidad=50), oc(orden="B", fecha="2026-09-01", cantidad=30),
                            oc(orden="B", fecha="2026-09-01", articuloId="2000", masterId="2000", descripcion="PLATO", cantidad=12),
                            oc(orden="C", fecha="2026-05-01", articuloId="3000", masterId="3000", descripcion="BOLSA", cantidad=4, recCantidad=4)], [])
prods = R.consolidar(filas)
debe([p["master_id"] for p in prods] == ["2000", "1652"] and prods[1]["pendiente"] == 80, "un renglón por master (por nombre), sin los que ya no tienen pendiente")
debe([o["orden"] for o in prods[1]["ocs"]] == ["A", "B"], "las OC del master de la más vieja a la más nueva")
debe([p["master_id"] for p in R.consolidar(filas, "2026-08-01")] == ["2000", "1652"] and R.consolidar(filas, "2026-08-01")[1]["pendiente"] == 30, "con ventana: solo las OC desde la fecha")
c_inc = R.consolidar(filas, "2026-08-01", incluir=["A"])
debe(c_inc[1]["pendiente"] == 80 and [o["orden"] for o in c_inc[1]["ocs"]] == ["A", "B"], "04/11: la OC del chofer entra aunque sea más vieja que la ventana")
rep = R.repartir_fifo(60, prods[1]["ocs"])
debe([(x["orden"], x["cantidad"]) for x in rep] == [("A", 50), ("B", 10)], "60 esperadas: 50 a la A y 10 a la B")
rep = R.repartir_fifo(95, prods[1]["ocs"])
debe([(x["orden"], x["cantidad"]) for x in rep] == [("A", 50), ("B", 45)], "lo que sobra del pendiente va a la OC más nueva")
arm = R.armar_rec(prods, ["1652"], [])
debe(not arm["errores"] and len(arm["lineas"]) == 2, "armar: todas las líneas, marcadas o no")
l_plato, l_vaso = arm["lineas"]
debe(l_plato["vino"] is False and l_plato["comentario"] == "No vino" and l_vaso["vino"] and l_vaso["esperado"] == 80 and len(l_vaso["ocs"]) == 2, "lo no marcado queda como «no vino», sin borrarse")
arm = R.armar_rec(prods, [], [])
debe(arm["errores"] == ["Marque al menos un producto que traiga la factura."], "sin nada marcado no hay REC")
debe("no está entre los pendientes" in R.armar_rec(prods, ["9999"], [])["errores"][0], "marcar un master que no está pendiente es error")
catalogo = {"5000": {"descripcion": "CUCHARA", "umb": "PAQUETE"}, "1652": {"descripcion": "VASO #7", "umb": "UNIDAD"}}
arm = R.armar_rec(prods, ["2000"], [{"articulo_id": "5000"}, {"articulo_id": "1652"}, {"articulo_id": "5000"}], catalogo)
debe(not arm["errores"] and len(arm["lineas"]) == 3, "no esperados: se agregan al final, sin repetir")
ne = arm["lineas"][2]
debe(ne["no_esperado"] and ne["autorizacion"] == "pendiente" and ne["esperado"] == 0 and ne["descripcion"] == "CUCHARA" and ne["comentario"].startswith("No esperado"), "el no esperado queda retenido, con la ficha del catálogo")
debe(arm["lineas"][1]["vino"] is True, "un «no esperado» que sí está pendiente se vuelve marcado")
debe("catálogo" in R.armar_rec(prods, ["2000"], [{"articulo_id": "8888"}], catalogo)["errores"][0], "un código fuera del catálogo es error")
debe("no válido" in R.armar_rec(prods, ["2000"], [{"articulo_id": "x'; drop"}], catalogo)["errores"][0], "un código con caracteres raros es error")
t = R.transporte_datos({"id": "T1", "placa": "A1", "chofer": "Juan", "factura": "F-9", "placa_motivo": ""}, ["u1", ""], "10:05")
debe(t["docs"] == ["F-9"] and t["fotos"] == ["u1"] and t["turno"] == "T1" and t["llegada"] == "10:05", "Transporte_Datos: placa, chofer, docs, fotos, turno")
debe(R.tamano_rec(arm["lineas"]) == {"lineas": 3, "unidades": 92}, "tamaño de la REC: líneas y unidades marcadas")
debe(R.transicion("espera", "atender", "7")[:2] == (True, "atencion") and R.transicion("atencion", "atender", "7", "7")[:2] == (True, "atencion"), "transiciones: atender en espera, o volver a abrir el propio")
debe(R.transicion("atencion", "atender", "8", "7") == (False, "atencion", "Otro usuario está atendiendo este turno."), "atender el de otro: no")
debe(R.transicion("atencion", "crear_rec", "8", "7")[0] is False and R.transicion("espera", "crear_rec", "7")[2].startswith("Primero"), "la REC la crea quien lo atiende, y solo en atención")
debe(R.transicion("atencion", "soltar", "1", "7", es_admin=True)[1] == "espera" and not R.transicion("atencion", "soltar", "8", "7")[0], "soltar: el dueño o un ADMIN")
debe(R.transicion("atendido", "cancelar", "1", "7", es_admin=True)[2] == "Primero hay que cancelar su REC." and R.transicion("atendido", "cancelar", "1", es_admin=True, rec_cancelada=True)[1] == "cancelado",
     "cancelar un atendido: solo ADMIN y con la REC cancelada")
debe(not R.transicion("rechazado", "cancelar", "1", es_admin=True)[0] and not R.transicion("atendido", "cancelar", "7", "7")[0], "un turno cerrado no se cancela; un atendido no lo cancela el encargado")

# 04/11 (caso COMBOS): cómo está la OC que avisó o marcó el chofer
filas_ch = R.pendiente_por_oc([oc(orden="A", fecha="2026-10-01", cantidad=50), oc(orden="B", fecha="2026-10-02", cantidad=30),
                               oc(orden="K", fecha="2026-10-03", articuloId="2000", masterId="2000", descripcion="PLATO", cantidad=10),
                               oc(orden="L", fecha="2026-10-04", articuloId="3000", masterId="3000", descripcion="BOLSA", cantidad=5)],
                              [rec(conteoId="REC-R", estado="Recibida", lineas=[{"masterId": "1652", "esperado": 50, "recibido": 50, "ordenes": [{"orden": "A", "cantidad": 50}]}]),
                               rec(conteoId="REC-P", estado="Recibida", lineas=[{"masterId": "1652", "esperado": 30, "recibido": 10, "ordenes": [{"orden": "B", "cantidad": 30}]}]),
                               rec(conteoId="REC-Q", estado="Llegada en curso", lineas=[{"masterId": "1652", "esperado": 0, "recibido": None, "ordenes": [{"orden": "B", "cantidad": 30}]}]),
                               rec(conteoId="REC-K", estado="Llegada en curso", lineas=[{"masterId": "2000", "esperado": 0, "recibido": 10, "ordenes": [{"orden": "K", "cantidad": 10}]}])])
recs_oc = [{"rec_id": "REC-R", "estado": "Recibida", "orden_oc": "A", "turno_numero": 1, "creada_en": "2026-11-04 09:10:00-04:00", "recibida_en": "2026-11-04 09:24:00-04:00",
            "master_id": "1652", "descripcion": "COMBOS BUFFETTE "},
           {"rec_id": "REC-P", "estado": "Recibida", "orden_oc": "B", "turno_numero": 2, "creada_en": "2026-11-03 14:40:00-04:00", "recibida_en": "2026-11-03 15:05:00-04:00",
            "master_id": "1652", "descripcion": "VASO #7"},
           {"rec_id": "REC-Q", "estado": "Llegada en curso", "orden_oc": "B", "turno_numero": 4, "creada_en": "2026-11-04 11:14:00-04:00", "recibida_en": None,
            "master_id": "1652", "descripcion": "VASO #7"},
           {"rec_id": "REC-K", "estado": "Llegada en curso", "orden_oc": "K", "turno_numero": 5, "creada_en": "2026-11-04 11:30:00-04:00", "recibida_en": None,
            "master_id": "2000", "descripcion": "PLATO"}]
est = R.estado_ocs_chofer(["A", "B", "N", "L", "K", "A"], filas_ch, recs_oc, "2026-11-04")
debe([e["orden"] for e in est] == ["A", "B", "N", "L", "K"] and [e["estado"] for e in est] == ["completa", "parcial", "completa", "libre", "completa"],
     "las OC del chofer, sin repetir: completa, parcial, sin pendiente en el SIC, libre, contada entera por otra REC")
debe([a["texto"] for a in est[0]["avisos"]] == ["La OC A ya se recibió completa hoy a las 09:24 (turno 1). Si trae COMBOS BUFFETTE, agréguelo en el paso 3 o rechace el turno."],
     "completa: la hora, el turno (L1: sin el número de REC en el piso) y qué agregar en el paso 3")
debe(est[1]["pendiente"] == 20 and [(a["tipo"], a["texto"]) for a in est[1]["avisos"]] == [("parcial", "De la OC B ya se recibió una parte el 03/11 a las 15:05 (turno 2): aquí está lo que falta."),
                                                                                          ("en_curso", "El turno 4 también está recibiendo la OC B.")],
     "parcial: lo que falta, y la otra REC abierta como aviso informativo")
debe(est[2]["avisos"][0]["texto"].startswith("La OC N ya no tiene nada pendiente. Si trae algo de esa OC"), "sin pendiente en el SIC ni REC: completa, sin número de REC")
debe(est[3]["avisos"] == [] and est[3]["pendiente"] == 5, "libre: sin aviso, como siempre")
debe(est[4]["avisos"][0]["texto"] == "El turno 5 ya contó todo lo de la OC K. Si trae PLATO, agréguelo en el paso 3 o rechace el turno.",
     "otra REC abierta ya contó todo: lo dice, con su turno")
debe(R.estado_ocs_chofer([], filas_ch, recs_oc) == [], "sin OC del chofer, nada")

# ── 4. el SIC con un SIC de mentira ──────────────────────────────────────────
print("4. Lectura del SIC: guardia, consultas y caché")
consultas = []
FILAS_OC = [{"OrdenID": 10, "Fecha": "2026-10-01", "ReferenciaID": "", "ArticuloID": "1652", "MasterID": "1652", "Factor": 1, "Descripcion": "VASO #7",
             "MasterNombre": "VASO #7", "UMB": "UNIDAD", "Cantidad": 100, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0}]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "77", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1653", "Nombre": "VASO #7 CAJA 12", "UMB": "CAJA", "ProveedorID": "77", "MasterID": "1652", "Factor": 12},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]


def consultar_falso(sql):
    consultas.append(sql)
    if "TsupProveedores" in sql:
        return [{"ProveedorID": 77, "Nombre": "PLASTIFAR  SA ", "RNC": "101234567"}]
    if "TsupOrdenesComprasDetalle" in sql:
        return FILAS_OC
    if "TinvArticulos a" in sql:
        return CATALOGO
    return []


class RelojSIC:
    t = 1000.0

    def __call__(self):
        return self.t


reloj = RelojSIC()
sic = SIC(consultar=consultar_falso, reloj=reloj)
debe(sic.disponible, "con una función de consulta el SIC está disponible")
try:
    sic.consultar("UPDATE dbo.x SET a = 1")
    debe(False, "una escritura debió rechazarse")
except PermissionError:
    debe(True, "el guardia rechaza cualquier sentencia que no sea SELECT")
try:
    sic.consultar("WITH d AS (SELECT 1 AS a) SELECT a FROM d")
    debe(False, "un CTE debió rechazarse")
except ValueError:
    debe(True, "el guardia rechaza CTE y «--»")
sql = sic.sql_ocs_proveedor("77", "101")
debe("ProveedorID = 77" in sql and "SucursalID = 101" in sql and "--" not in sql and "WITH (NOLOCK)" in sql and sql.strip().upper().startswith("SELECT"), "la consulta de OC es la del WMS, con proveedor y sucursal como enteros")
debe("ProveedorID = 0" in sic.sql_ocs_proveedor("x; drop", "101") and "ProveedorID = 77" in sic.sql_ocs_proveedor("77; drop", "101"), "un proveedor que no es número se vuelve 0 (como parseInt)")
p = sic.proveedor(77)
debe({k: p[k] for k in ("id", "nombre", "rnc")} == {"id": "77", "nombre": "PLASTIFAR SA", "rnc": "101234567"} and "telefonos" in p and "direccion" in p, "proveedor: nombre sin dobles espacios, RNC; con teléfonos y dirección para la OC impresa (28/10)")
l = sic.ocs_proveedor(77, 101)
debe(len(l) == 1 and l[0]["orden"] == "10" and l[0]["cantidad"] == 100, "las OC del proveedor llegan como líneas normalizadas")
n = len(consultas)
sic.ocs_proveedor(77, 101)
debe(len(consultas) == n, "la segunda lectura en el minuto sale de la caché")
reloj.t += 61
sic.ocs_proveedor(77, 101)
debe(len(consultas) == n + 1, "pasado el minuto vuelve a consultar")
cat = sic.catalogo()
debe(set(cat) == {"1652", "5000"} and cat["1652"]["dependientes"][0]["articulo_id"] == "1653", "catálogo: solo masters, con sus presentaciones colgando")
debe(sic.buscar_productos("cu") == [], "buscar con menos de 3 letras no devuelve nada")
debe([x["articulo_id"] for x in sic.buscar_productos("vaso")] == ["1652"] and sic.buscar_productos("cuchara sop")[0]["umb"] == "PAQUETE", "buscar por nombre, todas las palabras")
debe([x["articulo_id"] for x in sic.buscar_productos("165")] == ["1652"], "buscar por código")
n = len(consultas)
sic.catalogo()
debe(len(consultas) == n, "el catálogo se guarda 15 minutos")
sic.olvidar("catalogo")
sic.catalogo()
debe(len(consultas) == n + 1, "olvidar(«catalogo») lo vuelve a leer")
vacio = SIC()
debe(not vacio.disponible, "sin cadena ni función no está disponible")
try:
    vacio.proveedor(1)
    debe(False, "debió avisar que no está configurado")
except ErrorSIC as e:
    debe("no está configurado" in str(e), "sin configurar: error claro, no un traceback de pyodbc")
try:
    SIC(dpe="db; drop")
    debe(False, "un nombre de base raro debió rechazarse")
except ValueError:
    debe(True, "el nombre de la base se valida")
debe(sic.medidas and sic.medidas[-1][0] == "catalogo", "cada consulta deja su medida (nombre, segundos)")

# ── 5. el repositorio ────────────────────────────────────────────────────────
print("5. Repositorio rec/copia sobre SQL Server")
cfg = Config()
base = base_de_pruebas("brec", cfg.base)
hechos = preparar_esquema(base, reiniciar=True)
# 023 (10/11/2026): sin piloto.inicio todo nace de prueba y una REC de prueba no bloquea la factura. Este banco prueba la
# operacion: el piloto empezo el 01/01/2026 y lo que crea nace de verdad.
with conectar(base) as con:
    con.ejecutar("INSERT INTO {t}.meta (clave, valor) VALUES ('piloto.inicio', '2026-01-01T00:00:00-04:00')")
debe("003_recepcion.sql" in hechos and "003_recepcion.sql" in version_esquema(base), "el 003 se aplica y queda anotado (%s)" % base.descripcion())


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 19, 10, 7, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


reloj = Reloj()
repo = RepoRecepcion(base, reloj)
prods = R.consolidar(R.pendiente_por_oc([oc(orden="A", fecha="2026-07-01", cantidad=50), oc(orden="B", fecha="2026-09-01", cantidad=30)], []))
arm = R.armar_rec(prods, ["1652"], [{"articulo_id": "5000"}], catalogo)
copias = []


def copia(rec_id, lineas, ahora):
    copias.append((rec_id, lineas))
    return {"rec_id": rec_id, "lineas": [l["linea_id"] for l in lineas]}


cab = {"turno_id": "T-1", "almacen": "101", "proveedor_id": "77", "proveedor_nombre": "PLASTIFAR SA", "proveedor_rnc": "101234567", "factura": "F-0012",
       "clave_factura": R.clave_factura("101234567", "77", "F-0012"), "referencia": lambda ddmm: R.referencia_rec("PLASTIFAR SA", ddmm), "creada_por": "U7",
       "placa": "A123456", "chofer": "Juan", "hora_llegada": reloj.t - timedelta(minutes=20)}
rid = repo.crear_rec(cab, arm["lineas"], copia)
debe(rid == "REC-20261019-1007-001", "el ID sale de la secuencia: %s" % rid)
debe(repo.crear_rec(dict(cab, turno_id="T-2", factura="F-0013", clave_factura="101234567|F0013"), arm["lineas"], copia) == "REC-20261019-1007-002", "el siguiente en el mismo minuto es 002")
try:
    repo.crear_rec(dict(cab, turno_id="T-3"), arm["lineas"], copia)
    debe(False, "la factura repetida debió rechazarse")
except ValueError as e:
    debe("ya está registrada" in str(e) and "REC-20261019-1007-001" in str(e), "la misma factura del mismo proveedor no entra dos veces")
debe(repo.existe_clave("101234567|F0012")["rec_id"] == rid, "existe_clave la encuentra (para avisar antes de crear)")
r = repo.rec(rid)
debe(r["estado"] == "Creada" and r["referencia"] == "REC - PLASTIFAR SA - 19/10" and r["turno_id"] == "T-1" and r["proveedor_rnc"] == "101234567", "la cabecera: estado Creada, referencia con la fecha, turno")
debe(len(r["lineas"]) == 2 and r["lineas"][0]["master_id"] == "1652" and r["lineas"][0]["esperado"] == 80 and [o["orden_oc"] for o in r["lineas"][0]["ocs"]] == ["A", "B"], "las líneas con sus OC (de la más vieja a la más nueva)")
debe(r["lineas"][0]["ocs"][0]["esperado"] == 50 and r["lineas"][0]["ocs"][1]["esperado"] == 30, "lo esperado por OC")
debe(r["lineas"][1]["no_esperado"] and r["lineas"][1]["autorizacion"] == "pendiente" and r["lineas"][1]["ocs"] == [], "el no esperado, retenido y sin OC")
debe(r["creada_en"].tzinfo is not None and r["creada_en"].isoformat() == "2026-10-19T10:07:00-04:00", "las fechas vuelven con zona")
debe(repo.por_turno("T-1")["rec_id"] == rid and repo.por_turno("T-9") is None, "por_turno")
debe(copias and copias[0][0] == rid and all(l.get("linea_id") for l in copias[0][1]), "la copia recibe el rec_id y las líneas ya con su linea_id")
cambios = repo.cambios_pendientes()
debe(len(cambios) == 2 and cambios[0]["tipo"] == "rec.crear" and cambios[0]["rec_id"] == rid and cambios[0]["datos"]["lineas"][0] == r["lineas"][0]["linea_id"], "el cambio rec.crear queda pendiente para el WMS, con los IDs de las líneas")
abiertas = repo.recs_abiertas_servicio("101")
debe(len(abiertas) == 2 and abiertas[0]["conteoId"] == rid and abiertas[0]["lineas"][0]["ordenes"] == [{"orden": "A", "cantidad": 50.0}, {"orden": "B", "cantidad": 30.0}], "las REC del servicio salen en la forma de pendiente_por_oc, con cantidad por OC")
debe(all(l["masterId"] != "5000" for a in abiertas for l in a["lineas"]), "el no esperado no reserva OC")
pend = R.pendiente_por_oc([oc(orden="A", fecha="2026-07-01", cantidad=50), oc(orden="B", fecha="2026-09-01", cantidad=30)], abiertas)
debe([x["pendiente"] for x in pend] == [0, 0], "con las dos REC del servicio ya no queda pendiente (la segunda no alcanza, pero no estorba)")
ocs_ab = [oc(orden="A", fecha="2026-07-01", cantidad=50), oc(orden="B", fecha="2026-09-01", cantidad=30)]
pend = R.pendiente_por_oc(ocs_ab, R.compartir_ocs(abiertas, ["A"]))
debe([x["pendiente"] for x in pend] == [50, 0] and pend[0]["recs"] == [] and pend[1]["recs"] == [rid],
     "04/11: para el camión que trae la OC A, las REC abiertas sin contar no la apartan; la B sigue apartada por lo esperado")
debe(R.compartir_ocs(abiertas, []) == abiertas and R.compartir_ocs(abiertas, ["Z"]) == abiertas, "sin OC del chofer (o con otra), todo como antes")
repo.guardar_llegada("REC-20261019-1007-002", {"1652": {"recibido": 60}}, "U7", reloj.t)
abiertas = repo.recs_abiertas_servicio("101")
pend = R.pendiente_por_oc(ocs_ab, R.compartir_ocs(abiertas, ["A"]))
debe([x["pendiente"] for x in pend] == [0, 0] and pend[0]["recs"] == ["REC-20261019-1007-002"],
     "la que ya contó 60 en la llegada aparta lo contado de la A (50, de la OC más vieja a la más nueva) aunque el chofer traiga la A")
de_oc = repo.recs_de_ocs("101", ["A", "Z"])
debe(sorted((x["rec_id"], x["orden_oc"], x["estado"]) for x in de_oc) == [(rid, "A", "Creada"), ("REC-20261019-1007-002", "A", "Llegada en curso")]
     and all(x["master_id"] == "1652" for x in de_oc) and repo.recs_de_ocs("101", []) == [] and repo.recs_de_ocs("202", ["A"]) == [],
     "recs_de_ocs: las REC del almacén con esa OC (sin el no esperado), para los avisos de «¿Qué trae?»")
debe(repo.guardar_rec_wms_abiertas("101", [{"conteoId": "REC-20261018-1500-001", "estado": "Abierto", "entradaERP": False, "estadoLogistica": "",
                                            "lineas": [{"masterId": "1652", "esperado": 20, "recibido": None, "ordenes": [{"orden": "A"}]}]}, {"conteoId": ""}]) == 1, "las REC manuales del WMS se guardan (sin las vacías)")
w = repo.rec_wms_abiertas("101")
debe(len(w) == 1 and w[0]["lineas"][0]["ordenes"] == [{"orden": "A"}] and not w[0]["entradaERP"], "y se leen en la misma forma")
pend = R.pendiente_por_oc([oc(orden="A", fecha="2026-07-01", cantidad=100)], abiertas + w)
debe(pend[0]["reservado"] == 100 and pend[0]["pendiente"] == 0 and len(pend[0]["recs"]) == 3, "pendiente por las dos vías: las del servicio y la manual del WMS descuentan juntas")
debe(repo.guardar_rec_wms_abiertas("101", []) == 0 and repo.rec_wms_abiertas("101") == [], "una sincronización sin REC manuales las quita")
fid = repo.agregar_foto(rid, "averia", "image/jpeg", b"\xff\xd8" + b"\x02" * 50, "U7", linea_id=r["lineas"][0]["linea_id"])
fotos = repo.fotos(rid)
debe(len(fotos) == 1 and fotos[0]["bytes"] == 52 and fotos[0]["uso"] == "averia" and "datos" not in fotos[0], "fotos: la lista no carga los bytes")
tipo, datos, sha = repo.foto(fid)
debe(tipo == "image/jpeg" and len(datos) == 52 and sha == fotos[0]["sha256"], "la foto vuelve entera con su hash")
debe(repo.marcar_aplicados([cambios[0]["seq"]], "wms") == 1 and [c["seq"] for c in repo.cambios_pendientes()] == [cambios[1]["seq"]], "marcar aplicados saca el cambio de la cola")
debe(repo.marcar_aplicados([cambios[0]["seq"]]) == 0, "marcar dos veces no hace nada")
reloj.t += timedelta(minutes=3)
debe(repo.cancelar(rid, "Factura equivocada", "U7") and repo.rec(rid)["estado"] == "Cancelada" and repo.rec(rid)["cancelada_motivo"] == "Factura equivocada", "cancelar")
debe(repo.cancelar(rid, "otra vez", "U7") is False, "cancelar dos veces no hace nada")
debe(repo.crear_rec(dict(cab, turno_id="T-4"), arm["lineas"], copia) == "REC-20261019-1010-001", "cancelada la primera, la factura puede volver a entrar (y el minuto nuevo reinicia la secuencia)")
debe(repo.por_turno("T-1") is None and [a["conteoId"] for a in repo.recs_abiertas_servicio("101")] == ["REC-20261019-1007-002", "REC-20261019-1010-001"], "la cancelada ya no reserva ni se ve por su turno")
tipos = [c["tipo"] for c in repo.cambios_de(rid)]
debe(tipos == ["rec.crear", "rec.cancelar"], "los cambios de la REC: crear y cancelar")
with conectar(base) as con:
    mov = con.todos("SELECT entidad, accion, de_estado, a_estado, actor_id FROM {b}.movimiento WHERE entidad = 'recepcion' AND entidad_id = ? ORDER BY mov_id", (rid,))
debe([(m["accion"], m["de_estado"], m["a_estado"], m["actor_id"]) for m in mov] == [("creada", None, "Creada", "U7"), ("cancelada", "Creada", "Cancelada", "U7")], "la bitácora guarda creada y cancelada")

print()
if fallas:
    print("BANCO DE RECEPCIÓN: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE RECEPCIÓN: todo en orden")
