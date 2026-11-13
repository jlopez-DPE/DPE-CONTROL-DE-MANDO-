# -*- coding: utf-8 -*-
"""
banco_mensajes_auditoria.py - F3a: los textos del bot de auditoria (mensajes_auditoria.py), la lista de quien recibe
(destinatarios.py) y la tabla aud.mensaje (sql/06). Sin base salvo la ultima seccion, que solo mira el esquema.

    python banco_mensajes_auditoria.py
"""
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

import base as B
import destinatarios as D
import mensajes_auditoria as M

sys.stdout.reconfigure(errors="replace")
fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def lineas(m):
    return m["texto"].split("\n")


print("-- Los textos: dos líneas y el botón --")
h = {"hallazgo_id": 41, "codigo": "H46-0003", "regla": "R16", "tipo": "FACTURA REPETIDA EN EL SERVICIO", "almacen": 101, "tercero": "PLASTIFAR <SA>",
     "rec": "REC-20261110-1000-001", "detalle": "El servicio rechazó la factura F-1 de PLASTIFAR & CIA " + "x" * 400, "hecho": True}
m = M.bandera(h, url_rec="http://servicio/exp/abc")
debe(len(lineas(m)) == 2 and lineas(m)[0].startswith("🔴 <b>Factura repetida en el servicio</b>") and "PLASTIFAR &lt;SA&gt;" in lineas(m)[0]
     and "almacén 101" in lineas(m)[0], "bandera: qué pasó con el proveedor (escapado) y el almacén")
debe(lineas(m)[1].endswith("H46-0003") and "PLASTIFAR &amp; CIA" in lineas(m)[1] and len(lineas(m)[1]) < 280, "la segunda línea: el detalle recortado y el código")
debe([b.get("url") or b.get("accion") for b in m["botones"]] == ["http://servicio/exp/abc", "revisado"] and m["botones"][1]["datos"] == "41" and m["suena"],
     "botones: [Ver la recepción] con su enlace y [Revisado] (es un hecho); suena")
m2 = M.bandera(dict(h, hecho=False), url_rec=None)
debe(m2["botones"] == [], "sin enlace y sin ser un hecho: sin botones")

d = M.diferencias("REC-1", "GRUPO PPF", "101", 3, url_wms=None)
debe(lineas(d) == ["<b>Diferencias por decidir</b> · GRUPO PPF · 3 productos", "REC-1 · almacén 101"] and not d["suena"] and d["botones"] == [],
     "diferencias por decidir: una por REC, no suena; sin wms.url_diferencias no hay botón")
d1 = M.diferencias("REC-1", "GRUPO PPF", "101", 1, url_wms="https://wms/dif")
debe("1 producto" in d1["texto"] and "productos" not in d1["texto"] and d1["botones"] == [{"texto": "Abrir en el WMS", "url": "https://wms/dif"}],
     "un producto, en singular; con la dirección, [Abrir en el WMS]")
i = M.investigacion("INV-7", "VASO #7 PLASTICO", dt.date(2026, 11, 13), 202, rec="REC-9")
i2 = M.investigacion("INV-7", "VASO #7 PLASTICO", dt.date(2026, 11, 13), 202, rec="REC-9", vence_manana=True)
debe(lineas(i)[0] == "<b>Investigación</b> · VASO #7 PLASTICO · vence 13/11" and "vence mañana" in lineas(i2)[0] and not i["suena"],
     "investigación: al abrirse y el día anterior al vencimiento, sin sonido")
a = M.ajuste("AJ-3", "BANDEJA #1", -12.5, -12750.4, "faltante confirmado", "Pedro", rec="REC-9")
a2 = M.ajuste("AJ-3", "BANDEJA #1", -12.5, -12750.4, "faltante confirmado", "Pedro", rec="REC-9", recordatorio=True)
debe(lineas(a)[0] == "<b>Aprobar ajuste de RD$ 12,750</b> · BANDEJA #1" and "cantidad -12.5" in lineas(a)[1] and "lo propuso Pedro" in lineas(a)[1]
     and a["suena"] and lineas(a2)[0].startswith("<b>Recordatorio: Aprobar ajuste"), "aprobar ajuste (gerencia): el monto, el producto, la cantidad, quién; y el recordatorio")
e = M.entrada("REC-20261104-0923-001", "PLASTIFAR SA", dt.datetime(2026, 11, 4, 9, 24), 101, url_rec="http://x")
debe(lineas(e)[0] == "<b>Entrada pendiente en el SIC</b> · PLASTIFAR SA · recibida el 04/11 · almacén 101"
     and lineas(e)[1] == "Ponga <b>REC-20261104-0923-001</b> en Referencia de la entrada." and e["suena"],
     "entrada pendiente (compras): qué poner en la Referencia del SIC")
debe(all("RD$" not in x["texto"] for x in (d, i, e)), "a compras y en diferencias e investigaciones no van montos (el dinero, en gerencia)")

print("\n-- Marcha blanca y la edición al cerrar --")
p = M.para_otro(e, "compras", "Casandra")
debe(lineas(p)[0] == "<i>(para Compras: Casandra)</i>" and lineas(p)[1:] == lineas(e) and p["botones"] == e["botones"],
     "en marcha blanca va al Admin y dice a quién le tocaba")
c = M.cerrado(p["texto"], "ligada · EN-12345", dt.datetime(2026, 11, 10, 11, 2))
debe(lineas(c) == [lineas(e)[0], "✓ ligada · EN-12345 · 11:02"] and c["botones"] == [] and not c["suena"],
     "al cerrar: la línea de qué pasó y «✓ … · 11:02», sin botones ni sonido")
cb = M.cerrado(m["texto"], "revisado por Raúl", dt.datetime(2026, 11, 10, 9, 5))
debe(lineas(cb)[0].startswith("<b>Factura repetida") and lineas(cb)[1] == "✓ revisado por Raúl · 09:05", "la bandera revisada pierde el 🔴")
debe(max(len(x["texto"]) for x in (m, d, i, a, e, p, c)) <= M.LARGO, "todos caben en un mensaje de Telegram")

print("\n-- destinatarios.json --")
tmp = Path(tempfile.mkdtemp(prefix="bdest_"))
ej = D.leer(Path(D.AQUI) / "parametros" / "destinatarios.ejemplo.json")
debe(not ej["errores"] and {p_["rol"] for p_ in ej["personas"]} == set(D.ROLES) and ej["fallas"] == ["100000001"], "el ejemplo versionado se lee sin errores: los tres roles y la lista de fallas")
(tmp / "d.json").write_text(json.dumps({"personas": [
    {"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551"},
    {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552"},
    {"nombre": "Casandra", "rol": "compras", "telegram": "5553", "almacenes": "101,202"},
    {"nombre": "Pablo", "rol": "compras", "telegram": "5554", "almacenes": [203]},
    {"nombre": "Toda", "rol": "compras", "telegram": "5555"},
    {"nombre": "Baja", "rol": "compras", "telegram": "5556", "activo": False},
    {"nombre": "Mal rol", "rol": "jefe", "telegram": "5557"},
    {"nombre": "Sin chat", "rol": "gerencial", "telegram": "@gerente"}], "fallas": ["5551", "x"]}), encoding="utf-8")
lst = D.leer(tmp / "d.json")
debe(len(lst["personas"]) == 6 and len(lst["errores"]) == 3 and any("jefe" in x for x in lst["errores"]) and any("@gerente" in x for x in lst["errores"])
     and lst["fallas"] == ["5551"], "un rol desconocido, un chat que no es número y una falla mal escrita quedan fuera y se dicen")
debe([p_["nombre"] for p_ in D.para(lst, "compras", 102)] == ["Casandra", "Toda"], "compras del 102: el 101 y el 102 son un edificio; sin almacenes recibe todo; la inactiva no")
debe([p_["nombre"] for p_ in D.para(lst, "compras", 203)] == ["Pablo", "Toda"] and [p_["nombre"] for p_ in D.para(lst, "admin_auditor")] == ["Raúl"],
     "compras del 203; el Admin")
sin = D.leer(tmp / "no_existe.json")
debe(sin["personas"] == [] and "no existe" in sin["errores"][0], "sin archivo: la lista vacía y el aviso de copiar el ejemplo")
debe(not (Path(D.AQUI) / ".." / ".gitignore").exists() or "cierre_semanal/parametros/destinatarios.json" in (Path(D.AQUI).parent / ".gitignore").read_text(encoding="utf-8"),
     "destinatarios.json está en el .gitignore (lleva chats)")

print("\n-- aud.mensaje y los parámetros (sql/06) --")
with B.conexion() as con:
    cur = con.cursor()
    cols = {r[0] for r in cur.execute("SELECT name FROM sys.columns WHERE object_id = OBJECT_ID('aud.mensaje')").fetchall()}
    debe({"clave", "tipo", "hallazgo_id", "rol", "destinatario", "chat", "para_rol", "mensaje_id", "texto", "suena", "estado", "enviado_ts", "cerrado_ts",
          "cierre_texto", "error"} <= cols, "aud.mensaje con lo que hace falta para editar o borrar cada mensaje")
    debe(cur.execute("SELECT OBJECT_ID('aud.revisado')").fetchone()[0] is not None, "aud.revisado, para el buzón de [Revisado]")
    activo = cur.execute("SELECT valor FROM ctl.parametro WHERE clave = 'auditoria.bot_activo' AND vigente_hasta IS NULL").fetchone()
    debe(activo and activo[0] == "0", "el bot nace apagado (auditoria.bot_activo = 0): no manda nada hasta el visto bueno")

print("\n=== MENSAJES DE AUDITORÍA: %s ===" % ("todo pasa" if not fallas else "%d FALLOS" % len(fallas)))
sys.exit(1 if fallas else 0)
