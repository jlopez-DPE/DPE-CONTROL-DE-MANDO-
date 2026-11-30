# -*- coding: utf-8 -*-
"""
banco_extraccion.py - El banco de la extraccion del WMS.

Lo que garantiza, corrida tras corrida y sobre los exports reales:

  1. La contrasena no sale nunca.
  2. Los codigos conservan sus ceros a la izquierda y las fechas no se tocan.
  3. La huella ignora la cola del punto flotante, pero no confunde dos numeros.
  4. Extraer dos veces el mismo origen no produce ni un solo cambio.
  5. La comparacion se hace por llave natural: reordenar la hoja no inventa cambios.
  6. Si el WMS cambia una columna de nombre, R00 se entera.

Correr:  python cierre_semanal/banco_extraccion.py
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import extraer_wms as E   # noqa: E402

fallas = []


def debe(condicion, mensaje):
    print(("  ok  " if condicion else "  FALLO: ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


print("1. La contrasena no sale")
cab = E.ESQUEMA["WMS_Usuarios"]
filas = [["7", "Ana Ejemplo", "secreta", "101", "ADMIN", "SI", "todo", "v@x.com"]]
emp = E._empacar("WMS_Usuarios", cab, filas)
debe("Password" not in emp[0]["valores"], "WMS_Usuarios sale sin la columna Password")
debe(len(emp[0]["valores"]) == 7, "quedan las otras 7 columnas")
debe("secreta" not in "".join(emp[0]["valores"].values()), "el valor tampoco viaja")

print("\n2. El texto se queda como vino")
cab2 = ["ArticuloID", "FechaCreacion", "Conteo_Unidades"]
emp2 = E._empacar("X", cab2, [["001004010075", "2026-09-19T14:54:00.000Z", "6.333"]])
v = emp2[0]["valores"]
debe(v["ArticuloID"] == "001004010075", "el codigo conserva los ceros: " + v["ArticuloID"])
debe(v["FechaCreacion"].endswith("Z"), "la fecha no se convierte: " + v["FechaCreacion"])

print("\n3. La huella y la cola del punto flotante")
debe(E._canon("246.6001100000002") == E._canon("246.60011000000023"),
     "246.6001100000002 y 246.60011000000023 son la misma fila")
debe(E._canon("6.333") != E._canon("6.334"), "6.333 y 6.334 siguen siendo distintas")
debe(E._canon("001004010075") == "001004010075", "un codigo sin punto no se toca")
debe(E._canon("2026-08-28T12:19:25.019Z") == "2026-08-28T12:19:25.019Z",
     "una fecha con punto tampoco")
debe(E._canon("-0.667") == "-0.667", "el signo y los decimales de verdad se respetan")
debe(E._canon("2025-12-31 11:09:05.222000") == E._canon("2025-12-31 11:09:05.222"),
     "la misma hora con seis o con tres decimales de segundo")
debe(E._canon("2026-07-17 11:14:26") == E._canon("2026-07-17T11:14:26.000"),
     "con T o con espacio, y con decimales en cero")
debe(E._canon("2026-07-17 11:14:26") != E._canon("2026-07-17 11:14:27"),
     "pero un segundo de diferencia sigue siendo diferencia")
debe(E._canon("2026-08-28T12:19:25.019Z") == "2026-08-28T12:19:25.019Z",
     "lo que trae zona horaria no se toca: ahi la escritura si cambia el instante")
debe(E._canon("True") == E._canon("TRUE") == E._canon("true"), "True, TRUE y true son lo mismo")
debe(E._canon("8:15") == E._canon("08:15:00") == "08:15:00",
     "la hora sola: el WMS la escribe 8:15 y Excel la escribia 08:15:00")
debe(E._canon("8:15") != E._canon("8:16"), "pero un minuto de diferencia sigue contando")
debe(E._canon("1633") == "1633", "un codigo de cuatro digitos no se confunde con una hora")
debe(E._canon("Activo") == "Activo", "una palabra cualquiera no se toca")

print("\n4. Extraer dos veces el mismo export no cambia nada")
reg = E._registro()["extracciones"]
porfuente = [e for e in reg if e["fuente"] == "export"]
debe(len(porfuente) >= 2, "hay al menos dos extracciones para comparar")
if len(porfuente) >= 2:
    mismos = {}
    for e in porfuente:
        mismos.setdefault(e["origen"], []).append(e["extraccion_id"])
    pares = [v for v in mismos.values() if len(v) >= 2]
    debe(bool(pares), "hay dos extracciones del mismo archivo")
    if pares:
        a, b = pares[0][0], pares[0][-1]
        d = E.comparar(a, b)
        movidas = {h: x for h, x in d.items() if x["nuevas"] or x["cambiadas"] or x["desaparecidas"]}
        debe(not movidas, "%s contra %s: ninguna hoja se movio" % (a, b))
        if movidas:
            print("      " + str(movidas))

print("\n5. La comparacion va por llave natural, no por posicion")
hoja = "WMS_Conteos_Header"
f1 = [{"fila_hoja": 2, "hash_fila": "h1", "valores": {"ConteoID": "CIC-1", "Estado": "Abierto"}},
      {"fila_hoja": 3, "hash_fila": "h2", "valores": {"ConteoID": "CIC-2", "Estado": "Cerrado"}}]
f2 = [{"fila_hoja": 2, "hash_fila": "h2", "valores": {"ConteoID": "CIC-2", "Estado": "Cerrado"}},
      {"fila_hoja": 3, "hash_fila": "h1", "valores": {"ConteoID": "CIC-1", "Estado": "Abierto"}}]
a, b = E._por_llave(hoja, f1), E._por_llave(hoja, f2)
debe(sorted(a) == sorted(b) == ["CIC-1", "CIC-2"], "las dos hojas se indexan por ConteoID")
debe(all(a[k]["hash_fila"] == b[k]["hash_fila"] for k in a),
     "ordenar la hoja al reves no inventa ni un cambio")
hl = "WMS_Logistica_Historial"
k1 = E._por_llave(hl, [{"fila_hoja": 2, "hash_fila": "h", "valores": {
    "Conteo ID": "REC-1", "Fecha Registro": "2025-12-31 11:17:39.312000"}}])
k2 = E._por_llave(hl, [{"fila_hoja": 2, "hash_fila": "h", "valores": {
    "Conteo ID": "REC-1", "Fecha Registro": "2025-12-31 11:17:39.312"}}])
debe(list(k1) == list(k2), "la llave con fecha no depende de como se escriban los decimales")

print("\n6. Si el WMS cambia una columna, R00 se entera")
buena = E.ESQUEMA["WMS_Conteos_Detalle"]
debe(not E._revisar("WMS_Conteos_Detalle", buena, [["x"] * 17]), "con las columnas de siempre, sin reparos")
mala = list(buena)
mala[9] = "Conteo_Unidad"
r = E._revisar("WMS_Conteos_Detalle", mala, [["x"] * 17])
debe(bool(r) and "Conteo_Unidades" in r[0], "renombrar Conteo_Unidades levanta el reparo")
debe(bool(E._revisar("WMS_Conteos_Header", E.ESQUEMA["WMS_Conteos_Header"], [])),
     "una hoja declarada que viene vacia tambien")
debe(not E._revisar("WMS_Cruces_Frecuentes", ["lo que sea"], [["x"]]),
     "las hojas que crea el Expediente no son un reparo")
sin_clave = [c for c in E.ESQUEMA["WMS_Usuarios"] if c != "Password"]
debe(not E._revisar("WMS_Usuarios", sin_clave, [["x"] * 7]),
     "si la fuente ya quito la contrasena, eso no es un reparo")
debe(bool(E._revisar("WMS_Usuarios", [c for c in sin_clave if c != "Rol"], [["x"] * 6])),
     "pero perder una columna de verdad si lo es")
# 25/11/2026 (Centro de mando, M1): la columna «Nivel» va al final de WMS_Usuarios, y las hojas que el WMS carga desde el
# cierre no vuelven en la copia.
con_nivel = sin_clave + ["CorreoAcceso", "EmpleadoSIC", "Nivel"]
debe(not E._revisar("WMS_Usuarios", con_nivel, [["x"] * len(con_nivel)]) and "Nivel" in E.AL_FINAL["WMS_Usuarios"],
     "la columna Nivel al final de WMS_Usuarios no es un reparo, y el cierre la tiene anotada")
en_medio = sin_clave[:3] + ["Nivel"] + sin_clave[3:]
debe(bool(E._revisar("WMS_Usuarios", en_medio, [["x"] * len(en_medio)])),
     "en medio si: las columnas dejan de cuadrar y la copia se rechaza")
debe({"WMS_Alertas", "WMS_KPI_Diario"} <= E.IGNORAR, "las hojas del Centro de mando son salida del cierre: se saltan")
import json       # noqa: E402
import tempfile   # noqa: E402
with tempfile.TemporaryDirectory() as _tmp:
    _copia = {"generado": "2026-11-25 10:23:00", "libro": "prueba", "libro_id": "x", "hojas": {}}
    for _hoja, _cols in E.ESQUEMA.items():
        _cols = [c for c in _cols if c != "Password"] + (["CorreoAcceso", "Nivel"] if _hoja == "WMS_Usuarios" else [])
        _copia["hojas"][_hoja] = {"columnas": _cols, "filas": [["x"] * len(_cols)], "total": 1}
    _copia["hojas"]["WMS_Alertas"] = {"columnas": ["CasoID", "Monto"], "filas": [["R04|1", "5"]], "total": 1}
    _copia["hojas"]["WMS_KPI_Diario"] = {"columnas": ["Fecha", "Valor"], "filas": [["2026-11-25", "1"]], "total": 1}
    # Las dos hojas del modulo de turnos (espejo del servicio de recepcion): hoy solo en el clon.
    _copia["hojas"]["WMS_Diferencias"] = {"columnas": ["DifID", "ConteoID", "Estado"], "filas": [["D1", "REC-1", "Abierta"]], "total": 1}
    _copia["hojas"]["WMS_OC_Enlaces"] = {"columnas": ["OrdenID", "AlmacenID", "URL"], "filas": [["1", "203", "un-enlace"]], "total": 1}
    # La hoja de auditoria del WMS (30/11/2026, Fase 0, bloque E): viaja en la copia de cada noche y el cierre la salta.
    _copia["hojas"]["WMS_Auditoria"] = {
        "columnas": ["Fecha", "UsuarioID", "Accion", "ConteoID", "DetalleID", "Campo", "Antes", "Despues", "Motivo", "CasoID"],
        "filas": [["2026-11-30 14:00:00", "7", "cantidad", "CIC-1", "d1", "Total_Convertido", "", "5", "un-motivo-de-prueba", ""]], "total": 1}
    _ruta = Path(_tmp) / "wms_instantanea_20261125_1023.json"
    _ruta.write_text(json.dumps(_copia), encoding="utf-8")
    _hojas, _meta = E.leer_instantanea(_ruta)
    _reparos = [(h, r) for h, (cab, filas) in _hojas.items() for r in E._revisar(h, cab, filas)]
    debe("WMS_Alertas" not in _hojas and "WMS_KPI_Diario" not in _hojas and not _reparos and set(_hojas) == set(E.ESQUEMA),
         "una copia del WMS con WMS_Alertas, WMS_KPI_Diario y la columna Nivel se lee sin ningun reparo%s" % ("" if not _reparos else " · %s" % _reparos[:2]))
    debe({"WMS_Diferencias", "WMS_OC_Enlaces"} <= E.IGNORAR and "WMS_Diferencias" not in _hojas and "WMS_OC_Enlaces" not in _hojas
         and "un-enlace" not in json.dumps(_hojas),
         "las hojas del modulo de turnos (WMS_Diferencias y WMS_OC_Enlaces) se saltan: su dueno es el servicio de recepcion, y los enlaces no entran a la base")
    debe("WMS_Auditoria" in E.IGNORAR and "WMS_Auditoria" not in _hojas and "un-motivo-de-prueba" not in json.dumps(_hojas),
         "la hoja de auditoria del WMS (WMS_Auditoria) viaja en la copia y el cierre la salta: no tumba la carga")

print("\n7. El exportador del WMS manda la hoja entera, por grande que sea")
# Controller_Exportador.js corrido en node contra un libro de mentira, y su
# salida leida por la misma funcion que lee la de Drive. Antes leia una sola
# pagina de 5,000 renglones: una hoja mas grande llegaba cortada y la
# extraccion la rechazaba entera (el detalle de conteos del clon ya tiene 4,511).
import gzip       # noqa: E402
import json       # noqa: E402
import subprocess  # noqa: E402
import tempfile   # noqa: E402
CONTROLADOR = RAIZ / "WMS - CLON" / "Controller_Exportador.js"
tam = {"WMS_Conteos_Detalle": 12345, "WMS_Conteos_Header": 5000, "WMS_Usuarios": 3}
libro_js = ",".join("hoja(%s, %s, %d)" % (json.dumps(h), json.dumps(E.ESQUEMA[h]), n) for h, n in tam.items())
with tempfile.TemporaryDirectory() as tmp:
    salida = Path(tmp) / "wms_instantanea_20990101_1900.json"
    guion = ("const fs=require('fs');global.SCRIPT_TIMEZONE='America/Santo_Domingo';"
             "global.Utilities={formatDate:(d)=>d.toISOString().slice(0,19).replace('T',' ')};"
             "function hoja(nombre,cab,n){return {getName:()=>nombre,getLastRow:()=>n+1,getLastColumn:()=>cab.length,"
             "getRange:(r,c,nr,nc)=>{const v=[];for(let i=0;i<nr;i++){const f=r+i;v.push(f===1?cab.slice(0,nc):cab.slice(0,nc).map(h=>h+'-'+f));}"
             "return {getValues:()=>v,getDisplayValues:()=>v};}};}"
             "global.SpreadsheetApp={getActiveSpreadsheet:()=>({getName:()=>'WMS - PRUEBA',getId:()=>'ID-PRUEBA',getSheets:()=>[%s]})};"
             # 30/11/2026: desde el bloque B de la Fase 0 (26/11) la funcion es privada y se llama exportarInstantanea_.
             "eval(fs.readFileSync(%s,'utf8'));fs.writeFileSync(%s,JSON.stringify(exportarInstantanea_()));"
             % (libro_js, json.dumps(str(CONTROLADOR)), json.dumps(str(salida))))
    res = subprocess.run(["node", "-e", guion], capture_output=True, text=True)
    debe(res.returncode == 0, "el exportador corre" + ("" if res.returncode == 0 else ": " + res.stderr[:300]))
    if res.returncode == 0:
        gz = Path(tmp) / (salida.name + ".gz")
        with gzip.open(gz, "wt", encoding="utf-8") as f:
            f.write(salida.read_text(encoding="utf-8"))
        hojas, meta = E.FUENTES["instantanea"](gz)
        for h, n in tam.items():
            cab_h, filas_h = hojas[h]
            debe(len(filas_h) == n == meta["totales_declarados"][h], "%s: %d renglones de %d, los que declara" % (h, len(filas_h), n))
        det = hojas["WMS_Conteos_Detalle"][1]
        debe(det[0][0].endswith("-2") and det[-1][0].endswith("-12346") and len({f[0] for f in det}) == len(det),
             "en orden, del renglon 2 al 12,346, ninguno repetido")
        debe("Password" not in hojas["WMS_Usuarios"][0], "y la contrasena sigue sin salir")
        debe(meta["libro"] == "WMS - PRUEBA", "la instantanea dice de que libro viene")

print("\n8. Una instantanea a medio bajar se salta")
import gzip as _gz, json as _js, tempfile as _tf   # noqa: E401,E402
import cargar as C   # noqa: E402
with _tf.TemporaryDirectory() as tmp:
    buena = Path(tmp) / "wms_instantanea_20261005_1000.json.gz"
    with _gz.open(buena, "wt", encoding="utf-8") as f:
        _js.dump({"generado": "2026-10-05 10:00:00", "libro": "WMS", "libro_id": "L1", "hojas": {}}, f)
    entera = buena.read_bytes()
    (Path(tmp) / "wms_instantanea_20261005_1015.json.gz").write_bytes(entera[:len(entera) // 2])   # la mas nueva, cortada
    vistas = [(a.name, cab["generado"]) for a, cab in C._instantaneas(tmp)]
    debe(vistas == [("wms_instantanea_20261005_1000.json.gz", "2026-10-05 10:00:00")],
         "la mas nueva, cortada a la mitad, se salta y se entrega la anterior entera")

print("\n" + ("BANCO DE EXTRACCION: %d FALLOS" % len(fallas) if fallas
             else "banco de extraccion: todo pasa"))
sys.exit(1 if fallas else 0)
