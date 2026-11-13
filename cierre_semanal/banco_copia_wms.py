# -*- coding: utf-8 -*-
"""
banco_copia_wms.py - El banco del cierre (corte 2, plan 10 y ajuste 5 del visto bueno): una recepción completa hecha
en el servicio (REC, foto del SIC, conteo con diferencia, recuento, cierre con ajuste y su referencia) aplicada en hojas
de mentira con las mismas columnas que escribe el WMS, leída con las funciones del cierre sin modificarlas:
`cargar._txt/_dec/_momento/_cod`, `regla_r12.raiz_del_conteo` y `regla_r12.veredicto`.

    python cierre_semanal\\banco_copia_wms.py

Lo que comprueba: el origen «recepción» por la raíz, la cadena padre → hijo, contado / no contado, la diferencia, el
«Cerrado con Ajuste» con FechaCierre, el proveedor partido de la referencia, las OC de Metadata_Ordenes y, sobre todo,
que R12 da el mismo veredicto con FechaCierre llena que el que hoy da sin ella cuando el conteo se cierra el mismo día,
y el veredicto correcto cuando el cierre fue días después de la creación (que es para lo que la ponemos).
No toca ninguna base ni el SIC.
"""
import datetime as dt
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
sys.path.insert(0, str(RAIZ / "turnos"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cargar as CG                      # noqa: E402  (del cierre, sin modificar)
import regla_r12 as R12                  # noqa: E402
import conteos as C                      # noqa: E402  (las reglas del servicio: los datos de cada copia)
import diferencias as DF                 # noqa: E402
import recepcion as R                    # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


# Las hojas con sus encabezados reales (WMS_Setup.js), como las lee el cierre: dict por encabezado, valores como texto.
HEADER = ["ConteoID", "FechaCreacion", "TipoOrigen", "ReferenciaOrigen", "AlmacenID", "Estado", "UsuarioAsignado", "Prioridad", "FechaCierre", "MotivoCierre",
          "ReferenciaERP_Cierre", "HoraLlegada", "HoraSalida", "Transporte_Datos", "ConteoPadreID", "EntradaERP_Datos", "Estado_Logistica"]
DETALLE = ["DetalleID", "ConteoID", "ArticuloID", "Descripcion", "UMB_Principal", "Cantidad_Esperada", "Stock_Snapshot", "Costo_Snapshot", "Conteo_Cajas", "Conteo_Unidades",
           "Cantidad_Averiada", "Comentario_Linea", "Total_Convertido", "Factor_Caja", "Diferencia", "Metadata_Ordenes", "Cantidad_Recibida_Logistica"]


class Hojas:
    """Las dos pestañas como filas posicionales (lo que escribe el WMS) y su lectura como dicts (lo que lee el cierre)."""

    def __init__(self):
        self.header, self.detalle = [], []

    def _fila_h(self, cid):
        for f in self.header:
            if f[0] == cid:
                return f
        return None

    def aplicar(self, tipo, d):
        """El espejo en Python de _turnosAplicarCopia_ del WMS: mismas columnas, por posición (G=7, H=8, J=10, M=13, O=15…)."""
        if tipo == "rec.crear":
            self.header.append([d["rec_id"], d["creada_en"][:10], "Recepcion", d["referencia"], d["almacen"], "Abierto", d["creada_por"], "Alta", "", "", "", "", "",
                                json.dumps(d["transporte"]), "", "", ""])
            for l in d["lineas"]:
                self.detalle.append([l["detalle_id"], d["rec_id"], "'" + l["master_id"], l["descripcion"], l["umb"], l["esperado"], "", "", "", "", 0, l["comentario"], "", 1, 0,
                                     json.dumps(l["ordenes"]), ""])
        elif tipo == "rct.crear":
            self.header.append([d["conteo_id"], d["creada_en"][:10], "Recuento", d["referencia"], d["almacen"], "Abierto", d["creada_por"], "Alta", "", "", "", "", "", "", d["padre_id"], "", ""])
            for l in d["lineas"]:
                self.detalle.append([l["detalle_id"], d["conteo_id"], "'" + l["master_id"], l["descripcion"], l["umb"], 0, "", "", "", "", 0, "", "", 1, 0, "[]", ""])
        elif tipo in ("conteo.foto_sic", "conteo.capturado"):
            por = {f[0]: f for f in self.detalle if f[1] == d["conteo_id"]}
            for l in d["lineas"]:
                f = por.get(l["detalle_id"])
                if not f:
                    continue
                if tipo == "conteo.foto_sic":
                    f[6], f[7] = l["stock"], l["costo"]
                else:
                    f[9], f[12], f[14] = l["contado"], l["total"], l["diferencia"]
            h = self._fila_h(d["conteo_id"])
            if tipo == "conteo.foto_sic":
                if h[5] in ("Abierto", "Alta", ""):
                    h[5] = d["estado_wms"]
            else:
                cab = d["header"]
                h[5] = cab["estado_wms"]
                if cab.get("fecha_cierre"):
                    h[8] = cab["fecha_cierre"][:10]
                h[9] = cab.get("motivo_cierre") or ""
        elif tipo in ("conteo.cerrado_ajuste", "conteo.referencia_sic", "conteo.investigacion"):
            h = self._fila_h(d["conteo_id"])
            if d.get("estado_wms"):
                h[5] = d["estado_wms"]
            if d.get("fecha_cierre"):
                h[8] = d["fecha_cierre"][:10]
            if "motivo_cierre" in d:
                h[9] = d["motivo_cierre"] or ""
            if "referencia_sic" in d:
                h[10] = d["referencia_sic"] or ""
        else:
            raise ValueError(tipo)

    def como_lee_el_cierre(self):
        """Lo que entrega extraer_wms: dicts por encabezado con todo como texto (una instantánea de Sheets)."""
        cab = {f[0]: dict(zip(HEADER, [str(v) for v in f])) for f in self.header}
        det = {}
        for f in self.detalle:
            det.setdefault(f[1], []).append(dict(zip(DETALLE, [str(v) for v in f])))
        return cab, det


# ── la recepción completa, con los datos que de verdad produce el servicio ───
CREADA = "2026-10-19T10:07:00-04:00"
turno = {"id": "t-1", "wms_id": "w-1", "almacen": "101", "numero": 1, "fecha": "2026-10-19", "placa": "L421883", "chofer": "Juan", "factura": "A-100", "placa_motivo": ""}
prov = {"id": "8", "nombre": "PLASTIFAR SA", "rnc": "101592761"}
lineas = [{"linea_id": "L1", "master_id": "1652", "descripcion": "VASO #7", "umb": "UNIDAD", "articulos": ["1652"], "esperado": 500, "vino": True, "no_esperado": False, "autorizacion": "", "comentario": "", "orden": 1,
           "ocs": [{"orden": "10102001", "fecha": "2026-10-15", "pendiente_sic": 500, "cantidad": 500}]},
          {"linea_id": "L2", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE", "articulos": ["1248"], "esperado": 300, "vino": True, "no_esperado": False, "autorizacion": "", "comentario": "", "orden": 2,
           "ocs": [{"orden": "10102002", "fecha": "2026-10-12", "pendiente_sic": 300, "cantidad": 300}]},
          {"linea_id": "L3", "master_id": "2000", "descripcion": "PLATO #9", "umb": "UNIDAD", "articulos": ["2000"], "esperado": 12, "vino": False, "no_esperado": False, "autorizacion": "", "comentario": "No vino", "orden": 3,
           "ocs": [{"orden": "10100001", "fecha": "2020-01-10", "pendiente_sic": 12, "cantidad": 12}]}]
hojas = Hojas()
hojas.aplicar("rec.crear", R.datos_rec_crear("REC-20261019-1007-001", "REC - PLASTIFAR SA - 19/10", turno, lineas, R.transporte_datos(turno, [], "2026-10-19 10:00"), prov, "101592761|A100", "7", CREADA))
conteo = {"conteo_id": "REC-20261019-1007-001", "rec_id": "REC-20261019-1007-001", "almacen": "101", "tipo": "existencia", "numero": 1}
cl = [{"detalle_id": "L1", "master_id": "1652", "descripcion": "VASO #7", "umb": "UNIDAD", "stock_foto": 53, "costo_foto": 48.47, "fisico_total": 51},
      {"detalle_id": "L2", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE", "stock_foto": 30, "costo_foto": 1022.35, "fisico_total": 24}]
hojas.aplicar("conteo.foto_sic", C.datos_foto_sic(conteo, cl, "2026-10-19T10:20:00-04:00"))
evaluadas, resumen = C.evaluar(cl, 200)
resultado = C.resultado_finalizar(conteo, resumen)
hojas.aplicar("conteo.capturado", C.datos_capturado(conteo, evaluadas, resumen, resultado, "2026-10-19T10:40:00-04:00", 1))
rct = {"conteo_id": "RCT-20261019-1040-001", "rec_id": conteo["rec_id"], "padre_id": conteo["conteo_id"], "almacen": "101", "creado_por": "8"}
hojas.aplicar("rct.crear", C.datos_rct_crear(rct, [{"detalle_id": "R1", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE"}], "2026-10-19T10:40:00-04:00"))
rct_c = {"conteo_id": "RCT-20261019-1040-001", "rec_id": conteo["rec_id"], "almacen": "101", "tipo": "recuento", "numero": 2}
rl = [{"detalle_id": "R1", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE", "stock_foto": 30, "costo_foto": 1022.35, "fisico_total": 24}]
hojas.aplicar("conteo.foto_sic", C.datos_foto_sic(rct_c, rl, "2026-10-19T11:00:00-04:00"))
ev2, res2 = C.evaluar(rl, 200)
hojas.aplicar("conteo.capturado", C.datos_capturado(rct_c, ev2, res2, C.resultado_finalizar(rct_c, res2), "2026-10-19T11:20:00-04:00"))
# La decisión llega tres días después: ajuste aprobado por gerencia el jueves 22, referencia el mismo día.
hojas.aplicar("conteo.cerrado_ajuste", DF.datos_header("RCT-20261019-1040-001", "Cerrado con Ajuste", "2026-10-22T09:00:00-04:00", "Compra recibida sin entrada en el SIC"))
hojas.aplicar("conteo.referencia_sic", DF.datos_header("RCT-20261019-1040-001", referencia_sic="AJ-2026-200"))

cab, det = hojas.como_lee_el_cierre()
REC, RCT = "REC-20261019-1007-001", "RCT-20261019-1040-001"

print("1. Lo que el cierre lee de las hojas (cargar.py y regla_r12.py, sin modificarlos)")
debe(R12.raiz_del_conteo(RCT, cab) == REC and R12.raiz_del_conteo(REC, cab) == REC, "la raíz del recuento es la REC (ConteoPadreID)")
origen = "recepcion" if "recep" in CG._txt(cab[R12.raiz_del_conteo(RCT, cab)].get("TipoOrigen")).lower() else "conteo"
debe(origen == "recepcion", "el origen del recuento es «recepción», por la raíz")
debe(CG._txt(cab[REC]["ReferenciaOrigen"]).split(" - ")[1] == "PLASTIFAR SA", "el proveedor sale de partir la referencia")
tr = json.loads(cab[REC]["Transporte_Datos"])
debe(tr["placa"] == "L421883" and tr["docs"] == ["A-100"] and isinstance(tr["fotos"], list), "Transporte_Datos trae placa, docs y fotos")
debe([CG._cod(x["ArticuloID"]) for x in det[REC]] == ["1652", "1248", "2000"], "los masters del Detalle sin el apóstrofo (_cod)")
ords = json.loads(det[REC][0]["Metadata_Ordenes"])
debe(ords[0]["orden"] == "10102001" and "cantidad" in ords[0], "Metadata_Ordenes trae {orden} (la cantidad extra se ignora)")
contado = lambda x: 1 if (CG._txt(x.get("Conteo_Unidades")) or CG._txt(x.get("Conteo_Cajas"))) else 0   # noqa: E731
debe([contado(x) for x in det[REC]] == [1, 1, 0], "contado: VASO y BANDEJA sí; «no vino» (esperado 0, sin conteo) no")
debe([CG._dec(x["Stock_Snapshot"]) for x in det[REC][:2]] == [53, 30] and [CG._dec(x["Total_Convertido"]) for x in det[REC][:2]] == [51, 24], "teórico (foto) y físico (total convertido)")
debe([float(CG._dec(x["Diferencia"])) for x in det[REC][:2]] == [-2.0, -6.0], "la diferencia por renglón")
debe(CG._txt(cab[REC]["Estado"]) == "Cerrado" and cab[REC]["MotivoCierre"].startswith("Reenvío 1/3") and CG._txt(cab[REC]["HoraLlegada"]) == "", "el padre: Cerrado con el reenvío; la col. L vacía (el contador vive en el servicio)")
debe(CG._momento(cab[REC]["FechaCierre"]) is not None, "el padre lleva FechaCierre")
debe(CG._txt(cab[RCT]["Estado"]) == "Cerrado con Ajuste" and CG._txt(cab[RCT]["ReferenciaERP_Cierre"]) == "AJ-2026-200" and CG._txt(cab[RCT]["MotivoCierre"]) == "Compra recibida sin entrada en el SIC",
     "el hijo: Cerrado con Ajuste, con motivo y referencia")
reemplazo = {}
for cid, h in cab.items():
    padre = CG._txt(h.get("ConteoPadreID"))
    if padre:
        reemplazo[padre] = cid
debe(reemplazo == {REC: RCT}, "REEMPLAZADO_POR: el padre lo reemplaza el hijo")
momento_hijo = CG._momento(cab[RCT]["FechaCierre"]) or CG._momento(cab[RCT]["FechaCreacion"])
debe(momento_hijo.date() == dt.date(2026, 10, 22), "el momento del hijo es su FechaCierre (22/10), no su creación (19/10)")

print("\n2. R12: el mismo veredicto con FechaCierre llena (ajuste 5 del visto bueno)")
dif = float(CG._dec(det[RCT][0]["Diferencia"]))
f_cierre = R12._fecha(cab[RCT]["FechaCierre"]) or R12._fecha(cab[RCT]["FechaCreacion"])
f_creacion = R12._fecha(cab[RCT]["FechaCreacion"])
debe(dif == -6.0 and f_cierre == dt.date(2026, 10, 22) and f_creacion == dt.date(2026, 10, 19), "la diferencia −6 y las dos fechas")
# Un ajuste del ERP que saca 6 el lunes 26: a 2 días hábiles del cierre (22 → 26), a 5 de la creación (19 → 26).
ajustes = [{"fecha": dt.date(2026, 10, 26), "clase": 17, "doc": "AJ-2026-200", "cant": -6.0}]
debe(R12.veredicto(dif, f_cierre, ajustes)[0] == "AL DIA", "con FechaCierre: el ajuste del lunes está AL DIA (2 días hábiles)")
debe(R12.veredicto(dif, f_creacion, ajustes)[0] == "REFLEJADO TARDE", "sin ella (la creación como cierre, como hoy lo deja el WMS) saldría REFLEJADO TARDE: por eso la copia la pone")
debe(R12.veredicto(dif, f_cierre, [])[0] == "SIN REFLEJO", "sin ajuste en el ERP: SIN REFLEJO")
debe(R12.veredicto(dif, f_cierre, [{"fecha": dt.date(2026, 10, 23), "clase": 17, "doc": "x", "cant": -1.0}])[0] == "SIN REFLEJO (hay otros ajustes)", "un ajuste de otra magnitud no lo refleja")
debe(R12.veredicto(0.0, f_cierre, ajustes) == (None, None), "un renglón que cuadra no se mira")
# Cuando el conteo se cierra el mismo día que se crea (lo normal en el WMS de hoy), llena o vacía da lo mismo.
mismo_dia = dt.date(2026, 10, 19)
aj2 = [{"fecha": dt.date(2026, 10, 21), "clase": 17, "doc": "y", "cant": -6.0}]
debe(R12.veredicto(dif, mismo_dia, aj2)[0] == R12.veredicto(dif, f_creacion, aj2)[0] == "AL DIA", "creado y cerrado el mismo día: el mismo veredicto con la fecha llena o vacía")
debe(R12.edificio("101") == R12.edificio("102") == "SEDE", "el 101 y el 102 son el mismo edificio para el ajuste")

print()
if fallas:
    print("BANCO DE LA COPIA AL WMS (cierre): %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE LA COPIA AL WMS (cierre): todo en orden")
