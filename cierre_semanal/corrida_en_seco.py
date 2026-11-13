# -*- coding: utf-8 -*-
"""
corrida_en_seco.py - Las reglas de recepcion sobre los datos reales de hoy, en una copia de la base del cierre, sin mandar
nada (etapa 6, F2; pedido del 10/11/2026: «que no se repita lo de los 94 criticos que eran 7»).

    python corrida_en_seco.py [--comparar-con <commit>] [--salida archivo.md]

QUE HACE

    1. Copia AuditoriaCierre en AuditoriaCierre_pruebas (BACKUP COPY_ONLY y RESTORE en esta PC). La base de verdad no se toca.
    2. En la copia, carga la recepcion de hoy (cargar_recepcion: las vistas aud del servicio, solo lectura). El SIC es el que
       la copia trae de la ultima vuelta del cierre.
    3. Con --comparar-con, corre las reglas de antes (reglas.py de ese commit) sobre la copia, en una transaccion que se deshace,
       y guarda sus veredictos de R01 a R15.
    4. Prende recepcion.reglas_activas en la copia y corre reglas.py entero (como a las 18:10: 5 semanas), confirmado en la copia.
    5. Compara R01 a R15 (estado, severidad y tipo de cada hallazgo, por su huella) con lo de antes y escribe la lista: cuantos
       hallazgos por regla nueva o ampliada, cuantos heredados y cuantos nuevos, y los 5 primeros de cada una con su detalle.

    No corre el pulso ni entrega.py: nada sale por n8n ni por Telegram.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
import base as B          # noqa: E402

COPIA = "AuditoriaCierre_pruebas"
RESPALDO = Path(r"C:\ProgramData\Recepcion\respaldos") / "AuditoriaCierre_para_pruebas.bak"
NUEVAS = ("R16", "R17", "R18", "R19", "R20", "R21", "R22", "R23", "R24", "R25", "R26")
AMPLIADAS = {"R04": ("ENTRADA DISTINTA DE LO RECIBIDO", "ENTRADA PENDIENTE", "ENTRADA PENDIENTE, VENCIDA"),
             "R08": ("NEGATIVO AL CONTAR",), "R12": ("REFERENCIA QUE NO EXISTE",)}
VIEJAS = tuple("R%02d" % i for i in range(1, 16))


def _lotes(cur, sql):
    cur.execute(sql)
    while cur.nextset():
        pass


def copiar():
    """AuditoriaCierre -> AuditoriaCierre_pruebas, por respaldo (los mensajes del BACKUP se consumen, si no SQL Server lo cancela)."""
    import pyodbc
    con = pyodbc.connect(B._cadena("master"), autocommit=True)
    cur = con.cursor()
    archivos = {r[0]: (r[1], r[2]) for r in cur.execute("""SELECT name, physical_name, type_desc FROM sys.master_files
                                                           WHERE database_id = DB_ID(?)""", B.BASE).fetchall()}
    _lotes(cur, "BACKUP DATABASE [%s] TO DISK = N'%s' WITH COPY_ONLY, INIT, FORMAT" % (B.BASE, RESPALDO))
    if cur.execute("SELECT DB_ID(?)", COPIA).fetchone()[0]:
        _lotes(cur, "ALTER DATABASE [%s] SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % COPIA)
    mover = ", ".join("MOVE N'%s' TO N'%s'" % (n, str(Path(f).with_name(Path(f).stem.replace(B.BASE, COPIA) + Path(f).suffix)))
                      for n, (f, _t) in archivos.items())
    _lotes(cur, "RESTORE DATABASE [%s] FROM DISK = N'%s' WITH REPLACE, %s" % (COPIA, RESPALDO, mover))
    _lotes(cur, "ALTER DATABASE [%s] SET MULTI_USER" % COPIA)
    con.close()
    try:
        RESPALDO.unlink()
    except OSError:
        pass


def en_la_copia(args, extra_env=None):
    """Un paso del cierre con AUDIT_DATABASE apuntando a la copia. Devuelve (codigo, salida)."""
    env = dict(os.environ, AUDIT_DATABASE=COPIA, PYTHONIOENCODING="utf-8", **(extra_env or {}))
    r = subprocess.run([sys.executable] + args, cwd=str(AQUI), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def foto(cur, reglas):
    return {r[0]: {"regla": r[1].strip(), "estado": r[2], "sev": r[3], "tipo": r[4] or "", "conteo": r[5] or "", "doc": r[6] or ""}
            for r in cur.execute("""SELECT huella, regla_id, estado, severidad_actual, tipo, conteo_wms, documento_erp FROM aud.hallazgo
                                    WHERE regla_id IN (%s)""" % ",".join("?" * len(reglas)), *reglas).fetchall()}


def main():
    p = argparse.ArgumentParser(description="Las reglas de recepcion en seco, en una copia del cierre")
    p.add_argument("--comparar-con", default=None, help="commit con el reglas.py de antes, para comparar R01 a R15")
    p.add_argument("--salida", default=str(RAIZ / "planificacion" / "etapa-06" / ("corrida-en-seco-%s.md" % dt.date.today().isoformat())))
    p.add_argument("--sin-copiar", action="store_true", help="usar la copia que ya existe")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    t0 = dt.datetime.now()
    if not a.sin_copiar:
        print("copiando %s en %s ..." % (B.BASE, COPIA))
        copiar()
    cod, sal = en_la_copia(["cargar_recepcion.py"])
    print("recepcion de hoy en la copia: codigo %d" % cod)
    print("\n".join("  " + l for l in sal.splitlines() if l.strip().startswith("aud.")))
    antes = None
    if a.comparar_con:
        carpeta = AQUI / "logs" / "reglas_de_antes"
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "reglas.py").write_bytes(subprocess.run(["git", "show", "%s:cierre_semanal/reglas.py" % a.comparar_con], cwd=str(RAIZ),
                                                          capture_output=True, check=True).stdout)
        cod, sal = en_la_copia([str(AQUI / "_reglas_en_transaccion.py"), str(carpeta), str(AQUI / "logs" / "veredictos_antes.json")])
        print("reglas de antes (%s), en una transaccion que se deshace: codigo %d" % (a.comparar_con, cod))
        if cod:
            print(sal[-2000:])
        antes = json.loads((AQUI / "logs" / "veredictos_antes.json").read_text(encoding="utf-8"))
    # Las reglas nuevas, prendidas solo en la copia.
    with B.conexion(COPIA) as con:
        cur = con.cursor()
        cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'recepcion.reglas_activas' AND vigente_hasta IS NULL")
        cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                       VALUES ('recepcion.reglas_activas', DATEADD(second, 1, SYSDATETIME()), '1', 'numero', 'corrida en seco (copia)')""")
    cod, sal_reglas = en_la_copia(["reglas.py", "--semanas", "5"])
    print("reglas de ahora, con las de recepcion prendidas, en la copia: codigo %d" % cod)
    if cod:
        print(sal_reglas[-3000:])
    with B.conexion(COPIA) as con:
        cur = con.cursor()
        despues = foto(cur, VIEJAS)
        informe = armar_informe(cur, antes, despues, sal_reglas, t0)
    Path(a.salida).write_text(informe, encoding="utf-8")
    print("\nla lista quedo en %s" % a.salida)
    return 0


def armar_informe(cur, antes, despues, sal_reglas, t0):
    L = ["# Corrida en seco de las reglas de recepción · %s" % dt.datetime.now().strftime("%d/%m/%Y %H:%M"), "",
         "En una copia de la base del cierre (`%s`). Lleva la recepción de hoy, leída del servicio en solo lectura, y el SIC de la"
         " última vuelta del cierre. Las reglas de recepción están prendidas solo en la copia. No se mandó nada." % COPIA, ""]
    serv = {r[0] for r in cur.execute("SELECT rec_id FROM mod.fct_rec_recepcion").fetchall()}
    # 022 (10/11/2026): lo de prueba de la recepción no se juzga. Cuánto hay de cada cosa, y cuánto de eso es prueba.
    prueba = []
    for tabla, que in (("mod.fct_rec_recepcion", "RECs"), ("mod.fct_rec_turno", "turnos"), ("mod.fct_rec_conteo", "conteos"),
                       ("mod.fct_rec_diferencia", "diferencias"), ("mod.fct_rec_ajuste", "ajustes"), ("mod.fct_rec_investigacion", "investigaciones")):
        tot, pr = cur.execute("SELECT COUNT(*), ISNULL(SUM(CAST(es_prueba AS int)), 0) FROM %s WHERE borrado_en_origen_ts IS NULL" % tabla).fetchone()
        prueba.append("%s %d de %d" % (que, pr, tot))
    ini = cur.execute("SELECT valor FROM mod.fct_rec_salud WHERE clave = 'piloto.inicio'").fetchone()
    L += ["**Lo de prueba (022), que las reglas no juzgan:** %s. `piloto.inicio`: %s." % (", ".join(prueba), ("«%s»" % ini[0]) if ini and ini[0] else "vacío (todo es prueba)"), ""]
    lb = {r[0].strip(): r[1] for r in cur.execute("SELECT regla_id, heredados FROM aud.linea_base").fetchall()}
    L += ["## Cuántos, por regla", "", "| Regla | Tipo | Hallazgos | Heredados (línea base) | Nuevos | Abiertos | Modo prueba |", "|---|---|---|---|---|---|---|"]
    primeros = {}
    for regla in list(NUEVAS) + list(AMPLIADAS):
        tipos = AMPLIADAS.get(regla)
        sql = """SELECT h.codigo_citable, h.tipo, h.severidad_actual, h.estado, h.es_heredado, h.modo_prueba, h.documento_erp, h.conteo_wms, h.articulo_id,
                        h.almacen_id, h.rd_impacto, (SELECT TOP 1 detalle FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.accion = 'nace')
                 FROM aud.hallazgo h WHERE h.regla_id = ?""" + ((" AND h.tipo IN (%s)" % ",".join("?" * len(tipos))) if tipos else "") + " ORDER BY h.hallazgo_id"
        filas = cur.execute(sql, regla, *(tipos or ())).fetchall()
        por_tipo = {}
        for f in filas:
            por_tipo.setdefault(f[1] or "", []).append(f)
        if not filas:
            L.append("| %s | — | 0 | 0 | 0 | 0 | 0 |" % regla)
        for tipo, fs in sorted(por_tipo.items()):
            her = sum(1 for f in fs if f[4])
            L.append("| %s | %s | %d | %d | %d | %d | %d |" % (regla, tipo, len(fs), her, len(fs) - her,
                                                              sum(1 for f in fs if f[3] in ("Abierta", "Reabierta", "En investigacion")),
                                                              sum(1 for f in fs if f[5])))
        primeros[regla] = filas[:5]
    L += ["", "Las líneas base que dejó esta corrida: " + ", ".join("%s %s" % (k, lb[k]) for k in sorted(lb) if k in NUEVAS or k in ("R04E", "R08N", "R12R"))
          + " (cuántos heredó cada una).", ""]
    L += ["## Los 5 primeros de cada regla", ""]
    for regla, fs in primeros.items():
        L.append("**%s**%s" % (regla, "" if fs else ": ninguno."))
        for f in fs:
            L.append("- %s · %s · %s%s%s · %s · %s" % (f[0], f[1], "crítico" if f[2] == "B" else "observación", " · heredado" if f[4] else "",
                                                       " · modo prueba" if f[5] else "", f[6] or f[7] or "", (f[11] or "").strip()))
        L.append("")
    L += ["## Las reglas de antes, sobre la misma copia", ""]
    if antes is None:
        L.append("(sin comparar: correr con --comparar-con <commit>)")
    else:
        cambian = []
        for h in set(antes) | set(despues):
            x, y = antes.get(h), despues.get(h)
            if x and y and (x["estado"], x["sev"], x["tipo"]) == (y["estado"], y["sev"], y["tipo"]):
                continue
            ref = (x or y)
            cambian.append((ref["regla"], ref["tipo"], ref["conteo"] or ref["doc"], x and "%s %s" % (x["estado"], x["sev"]), y and "%s %s" % (y["estado"], y["sev"]),
                            ref["conteo"] in serv or ref["doc"] in serv))
        del_servicio = [c for c in cambian if c[5]]
        otras = [c for c in cambian if not c[5]]
        L.append("R01 a R15: %d hallazgos con el código de antes y %d con el de ahora. Cambian %d: %d son tareas del WMS que son RECs del servicio "
                 "(desde F2 las juzga R04 ampliada) y %d de lo demás." % (len(antes), len(despues), len(cambian), len(del_servicio), len(otras)))
        for c in sorted(otras)[:20]:
            L.append("- %s %s %s: antes %s, ahora %s" % c[:5])
        for c in sorted(del_servicio)[:10]:
            L.append("- (REC del servicio) %s %s %s: antes %s, ahora %s" % c[:5])
        dobles = cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h JOIN mod.fct_rec_recepcion r ON r.rec_id = h.conteo_wms
                                WHERE h.regla_id = 'R04' AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
                                AND ISNULL(h.tipo, '') NOT IN ('REGISTRADA ANTES DE LLEGAR', 'ENTRADA DISTINTA DE LO RECIBIDO', 'ENTRADA PENDIENTE',
                                                               'ENTRADA PENDIENTE, VENCIDA')""").fetchone()[0]
        L.append("")
        L.append("Una REC del servicio con un hallazgo abierto de R04 por su tarea del WMS además del de la regla ampliada: %d." % dobles)
    L += ["", "## La bitácora de la corrida de reglas (lo de recepción)", "", "```"]
    L += [l for l in sal_reglas.splitlines() if l.startswith(("R04 (", "R08 (", "R12 (")) or l[:4] in NUEVAS]
    L += ["```", "", "Tardó %d s en total." % (dt.datetime.now() - t0).total_seconds()]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())
