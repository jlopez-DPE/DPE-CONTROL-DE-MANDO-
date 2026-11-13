# -*- coding: utf-8 -*-
"""
sic_lectura.py - El servicio lee el SIC, solo SELECT (corte 2, F2; plan sección 8).

    sic = SIC.desde_env()                  SQL_SERVER, SQL_USER, SQL_PASSWORD, SQL_DRIVER, SQL_DATABASE,
                                           OPT_DATABASE: primero turnos/.env, si no el .env de la raíz (el del cierre)
    sic = SIC(consultar=funcion)           en los bancos: una función (sql) -> filas, sin base

Reglas: sin CTE ni comentarios «--», subconsultas en el FROM, fechas 'YYYYMMDD', WITH (NOLOCK), tiempo tope
por consulta. Las consultas son las de Turnos_Logica.js, traducidas una a una. Rechaza cualquier cosa que no
sea un SELECT.

Caché: el catálogo de masters 15 minutos; las OC de un proveedor 60 segundos.
"""
import os
import re
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
_PROHIBIDO = re.compile(r"\b(insert|update|delete|drop|truncate|alter|create|merge|exec|execute|grant)\b", re.IGNORECASE)
RE_BASE = re.compile(r"^[A-Za-z0-9_]+$")
RE_CODIGO = re.compile(r"^[A-Za-z0-9]{1,20}$")
CACHE_CATALOGO_SEG = 15 * 60
CACHE_OC_SEG = 60


def _ent(v):
    """Como parseInt del WMS: un entero o 0 (nunca texto dentro de la consulta)."""
    m = re.match(r"^\s*(\d+)", str("" if v is None else v))
    return int(m.group(1)) if m else 0


def _leer_env(ruta):
    v = {}
    if not Path(ruta).exists():
        return v
    for l in Path(ruta).read_text(encoding="utf-8").splitlines():
        l = l.strip()
        if not l or l.startswith("#") or "=" not in l:
            continue
        k, val = l.split("=", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        v[k.strip()] = val
    return v


class ErrorSIC(Exception):
    pass


class SIC:
    def __init__(self, cadena=None, dpe="dbSICdPlasticosEdison2020", opt="dbSICOptimar", timeout=30, consultar=None, reloj=None):
        if not RE_BASE.match(dpe or "") or not RE_BASE.match(opt or ""):
            raise ValueError("nombre de base no válido")
        self.cadena = cadena
        self.dpe, self.opt = dpe, opt
        self.timeout = timeout
        self._consultar = consultar
        self.reloj = reloj or time.time
        self._cache = {}
        self._lock = threading.Lock()
        self.medidas = []                       # (nombre, segundos) de las últimas consultas, para mirarlas
        self.ultima_ok = None                   # etapa 5 (E6): época de la última lectura buena y (época, texto) del último error, para /salud
        self.ultimo_error = None

    @staticmethod
    def valores_env(raiz_env=None, turnos_env=None, entorno=None):
        """
        Lo del SIC que hay configurado: el .env de la raiz, encima turnos/.env y encima el entorno (solo SQL_* y OPT_*).
        Una linea que turnos/.env deja vacia (como viene en .env.ejemplo) no cuenta: no tapa el valor del .env de la raiz ni,
        en las opcionales, el del codigo. Los tres parametros son para el banco.
        """
        v = dict(_leer_env(raiz_env or (RAIZ / ".env")))
        v.update({k: x for k, x in _leer_env(turnos_env or (AQUI / ".env")).items() if k.startswith(("SQL_", "OPT_")) and x != ""})
        v.update({k: x for k, x in (os.environ if entorno is None else entorno).items() if k.startswith(("SQL_", "OPT_"))})
        return v

    @classmethod
    def faltan_env(cls, valores=None):
        """
        [(variable, para que sirve)] de lo que falta para leer el SIC (11/11/2026). Sin el servidor, desde_env() devuelve None
        y el servicio seguia «sin SIC» sin decirlo: el conteo sin la existencia del sistema, las entradas sin ligar y las
        citas sin regenerar. correr.py lo exige al arrancar. Con SQL_USE_WINDOWS_AUTH no hacen falta usuario ni clave.
        """
        v = cls.valores_env() if valores is None else valores
        vacia = lambda k: not str(v.get(k) or "").strip()      # noqa: E731
        out = []
        if vacia("SQL_SERVER"):
            out.append(("SQL_SERVER", "el servidor del SIC (en el .env de la raíz o en turnos/.env): sin él no hay existencia del sistema para "
                                      "el conteo, las entradas no se ligan y las citas no se regeneran"))
        if str(v.get("SQL_USE_WINDOWS_AUTH", "")).strip().lower() not in ("1", "true", "si", "sí"):
            if vacia("SQL_USER"):
                out.append(("SQL_USER", "el usuario de solo lectura del SIC (o SQL_USE_WINDOWS_AUTH=1)"))
            if vacia("SQL_PASSWORD"):
                out.append(("SQL_PASSWORD", "la clave del usuario del SIC"))
        return out

    @classmethod
    def desde_env(cls, timeout=30):
        v = cls.valores_env()
        servidor = v.get("SQL_SERVER", "")
        if not servidor:
            return None
        partes = ["DRIVER={%s}" % v.get("SQL_DRIVER", "ODBC Driver 17 for SQL Server"), "SERVER=%s" % servidor,
                  "DATABASE=%s" % v.get("SQL_DATABASE", "dbSICdPlasticosEdison2020"), "TrustServerCertificate=yes", "ApplicationIntent=ReadOnly"]
        if str(v.get("SQL_USE_WINDOWS_AUTH", "")).strip().lower() in ("1", "true", "si", "sí") or not v.get("SQL_USER"):
            partes.append("Trusted_Connection=yes")
        else:
            partes += ["UID=%s" % v["SQL_USER"], "PWD=%s" % v.get("SQL_PASSWORD", "")]
        return cls(";".join(partes), v.get("SQL_DATABASE", "dbSICdPlasticosEdison2020"), v.get("OPT_DATABASE", "dbSICOptimar"), timeout)

    @property
    def disponible(self):
        return bool(self.cadena or self._consultar)

    # ── la consulta ────────────────────────────────────────────────────────
    def consultar(self, sql, nombre=""):
        """Solo lectura, con las marcas para /salud: la última lectura buena y el último error."""
        try:
            filas = self._consultar_sin_marcas(sql, nombre)
        except Exception as e:
            self.ultimo_error = (time.time(), str(e).splitlines()[0][:200])
            raise
        self.ultima_ok = time.time()
        return filas

    def _consultar_sin_marcas(self, sql, nombre=""):
        if _PROHIBIDO.search(sql):
            raise PermissionError("El servicio solo lee el SIC: la consulta trae una sentencia de escritura.")
        if "--" in sql or re.search(r"\bWITH\s+\w+\s+AS\s*\(", sql, re.IGNORECASE):
            raise ValueError("Consulta fuera de las reglas del SIC (CTE o comentario de línea).")
        t0 = time.time()
        if self._consultar is not None:
            filas = self._consultar(sql)
        else:
            if not self.cadena:
                raise ErrorSIC("El SIC no está configurado: faltan SQL_SERVER y compañía en turnos/.env (o en el .env de la raíz).")
            import pyodbc
            con = pyodbc.connect(self.cadena, readonly=True, timeout=self.timeout, autocommit=True)
            try:
                con.timeout = self.timeout
                cur = con.cursor()
                cur.execute(sql)
                cols = [c[0] for c in cur.description]
                filas = [dict(zip(cols, f)) for f in cur.fetchall()]
            finally:
                con.close()
        self.medidas = (self.medidas + [(nombre or sql[:40], round(time.time() - t0, 2))])[-20:]
        return filas

    def _cacheado(self, clave, segundos, fn):
        ahora = self.reloj()
        with self._lock:
            v = self._cache.get(clave)
            if v and ahora - v[0] < segundos:
                return v[1]
        r = fn()
        with self._lock:
            self._cache[clave] = (ahora, r)
        return r

    def olvidar(self, prefijo=None):
        with self._lock:
            for k in list(self._cache):
                if prefijo is None or k.startswith(prefijo):
                    del self._cache[k]

    # ── las consultas (de Turnos_Logica.js) ─────────────────────────────────
    def sql_ocs_proveedor(self, proveedor_id, sucursal):
        p, s, d = _ent(proveedor_id), _ent(sucursal), self.dpe
        return ("SELECT x.OrdenID, CONVERT(varchar(10), oc.Fecha, 120) AS Fecha, oc.ReferenciaID, x.ArticuloID, a.Nombre AS Descripcion, "
                "ISNULL(dep.MasterID, x.ArticuloID) AS MasterID, ISNULL(dep.Factor, 1) AS Factor, m.Nombre AS MasterNombre, "
                "ISNULL(med.Nombre, 'UNIDAD') AS UMB, x.Cantidad, x.Oferta, ISNULL(r.RecCantidad, 0) AS RecCantidad, ISNULL(r.RecOferta, 0) AS RecOferta "
                "FROM (SELECT d.OrdenID, d.ArticuloID, SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta "
                f"FROM {d}.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) INNER JOIN {d}.dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID "
                f"WHERE o.Estado = 'Abierta' AND o.ProveedorID = {p} AND d.SucursalID = {s} GROUP BY d.OrdenID, d.ArticuloID) x "
                f"INNER JOIN {d}.dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON oc.OrdenID = x.OrdenID "
                "LEFT JOIN (SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS RecCantidad, SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta "
                f"FROM {d}.dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) INNER JOIN {d}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID "
                f"INNER JOIN (SELECT o2.OrdenID FROM {d}.dbo.TsupOrdenesCompras o2 WITH (NOLOCK) WHERE o2.Estado = 'Abierta' AND o2.ProveedorID = {p}) ab ON ab.OrdenID = rm.OrdenID "
                "GROUP BY rm.OrdenID, rd.ArticuloID) r ON r.OrdenID = x.OrdenID AND r.ArticuloID = x.ArticuloID "
                f"LEFT JOIN {d}.dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = x.ArticuloID "
                f"LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM {d}.dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON dep.ArticuloID = x.ArticuloID "
                f"LEFT JOIN {d}.dbo.TinvArticulos m WITH (NOLOCK) ON m.ArticuloID = ISNULL(dep.MasterID, x.ArticuloID) "
                f"LEFT JOIN {d}.dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = m.MedidaID "
                "WHERE (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) > 0.01 "
                "ORDER BY oc.Fecha DESC, x.OrdenID, x.ArticuloID")

    def sql_proveedor(self, proveedor_id):
        return f"SELECT TOP 1 ProveedorID, Nombre, RNC, Telefonos, Direccion FROM {self.dpe}.dbo.TsupProveedores WITH (NOLOCK) WHERE ProveedorID = {_ent(proveedor_id)}"

    def sql_oc_detalle(self, orden):
        """El detalle completo de una OC, en el orden del SIC, para la OC impresa (corte 3, 28/10): cajas, ordenado y oferta por línea."""
        d, n = self.dpe, _ent(orden)
        return ("SELECT d.Registro, d.ArticuloID, a.Nombre AS Descripcion, ISNULL(med.Nombre, 'UNIDAD') AS UMB, d.Cantidad, ISNULL(d.CantidadOferta, 0) AS Oferta, "
                "ISNULL(d.Cajas, 0) AS Cajas, ISNULL(r.RecCantidad, 0) AS RecCantidad, ISNULL(r.RecOferta, 0) AS RecOferta, CONVERT(varchar(10), o.Fecha, 120) AS Fecha, o.SucursalID, o.Estado "
                f"FROM {d}.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) INNER JOIN {d}.dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID "
                f"LEFT JOIN {d}.dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = d.ArticuloID "
                f"LEFT JOIN {d}.dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = a.MedidaID "
                "LEFT JOIN (SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS RecCantidad, SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta "
                f"FROM {d}.dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) INNER JOIN {d}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID "
                f"WHERE rm.OrdenID = {n} GROUP BY rm.OrdenID, rd.ArticuloID) r ON r.OrdenID = d.OrdenID AND r.ArticuloID = d.ArticuloID "
                f"WHERE d.OrdenID = {n} ORDER BY d.Registro, d.RowID")

    def sql_catalogo(self):
        d = self.dpe
        return ("SELECT a.ArticuloID, a.Nombre, ISNULL(med.Nombre, 'UNIDAD') AS UMB, ISNULL(CAST(a.ProveedorID AS varchar(50)), '') AS ProveedorID, "
                "ISNULL(dep.MasterID, '') AS MasterID, ISNULL(dep.Factor, 1) AS Factor "
                f"FROM {d}.dbo.TinvArticulos a WITH (NOLOCK) "
                f"LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM {d}.dbo.TinvArticulosDependientes WITH (NOLOCK) "
                "WHERE MasterID IS NOT NULL AND MasterID <> ArticuloID GROUP BY ArticuloID) dep ON dep.ArticuloID = a.ArticuloID "
                f"LEFT JOIN {d}.dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = a.MedidaID "
                "WHERE a.Activo = 1 ORDER BY a.Nombre")

    # ── lo que usa el servicio ─────────────────────────────────────────────
    def proveedor(self, proveedor_id):
        filas = self.consultar(self.sql_proveedor(proveedor_id), "proveedor")
        if not filas:
            return None
        r = filas[0]
        return {"id": str(r.get("ProveedorID")).strip(), "nombre": re.sub(r"\s+", " ", str(r.get("Nombre") or "")).strip(), "rnc": str(r.get("RNC") or "").strip(),
                "telefonos": re.sub(r"\s+", " ", str(r.get("Telefonos") or "")).strip(), "direccion": re.sub(r"\s+", " ", str(r.get("Direccion") or "")).strip()}

    def oc_detalle(self, orden):
        """Las líneas de la OC tal como están en el SIC (todas, en su orden), para imprimirla. Caché 60 s."""
        def armar():
            salida = []
            for r in self.consultar(self.sql_oc_detalle(orden), "oc detalle " + str(orden)):
                salida.append({"registro": r.get("Registro"), "articulo": str(r.get("ArticuloID") or "").strip(), "descripcion": re.sub(r"\s+", " ", str(r.get("Descripcion") or "")).strip(),
                               "umb": str(r.get("UMB") or "").strip(), "cantidad": float(r.get("Cantidad") or 0), "oferta": float(r.get("Oferta") or 0), "cajas": float(r.get("Cajas") or 0),
                               "recibido": float(r.get("RecCantidad") or 0) + float(r.get("RecOferta") or 0),
                               "fecha": str(r.get("Fecha") or "")[:10], "sucursal": str(r.get("SucursalID") or "").strip(), "estado": str(r.get("Estado") or "").strip()})
            return salida
        return self._cacheado("ocdet|%s" % orden, CACHE_OC_SEG, armar)

    def sql_costos_oc(self, orden):
        """Etapa 5 (E3): el costo por artículo en la OC (TsupOrdenesComprasDetalle.Costo), para el RD$ de lo faltante y lo averiado del correo."""
        return ("SELECT d.ArticuloID, d.Costo, d.Cantidad FROM %s.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) WHERE d.OrdenID = %s ORDER BY d.Registro, d.RowID"
                % (self.dpe, _ent(orden)))

    def costos_oc(self, orden):
        """{articulo_id: costo} de la OC, solo SELECT (el primero por artículo). Caché 300 s."""
        def armar():
            out = {}
            for r in self.consultar(self.sql_costos_oc(orden), "costos oc " + str(orden)):
                aid = str(r.get("ArticuloID") or "").strip()
                if aid and r.get("Costo") is not None and aid not in out:
                    out[aid] = float(r["Costo"] or 0)
            return out
        return self._cacheado("occosto|%s" % orden, 300, armar)

    def ocs_proveedor(self, proveedor_id, almacen):
        """Las líneas de OC abierta con pendiente del proveedor en el almacén (recepcion.lineas_desde_sql). Caché 60 s."""
        from recepcion import lineas_desde_sql
        clave = "oc|%s|%s" % (proveedor_id, almacen)
        return self._cacheado(clave, CACHE_OC_SEG, lambda: lineas_desde_sql(self.consultar(self.sql_ocs_proveedor(proveedor_id, almacen), "ocs " + str(proveedor_id))))

    def catalogo(self):
        """{articulo_id: {descripcion, umb, proveedor_id, dependientes: [{articulo_id, factor}]}} solo masters activos. Caché 15 min."""
        def armar():
            filas = self.consultar(self.sql_catalogo(), "catalogo")
            masters, dependientes = {}, []
            for r in filas:
                aid = str(r.get("ArticuloID") or "").strip()
                mid = str(r.get("MasterID") or "").strip()
                if not mid:
                    masters[aid] = {"articulo_id": aid, "descripcion": str(r.get("Nombre") or "").strip(), "umb": str(r.get("UMB") or "").strip(),
                                    "proveedor_id": str(r.get("ProveedorID") or "").strip(), "dependientes": []}
                else:
                    dependientes.append((mid, aid, float(r.get("Factor") or 1), str(r.get("Nombre") or "").strip(), str(r.get("UMB") or "").strip()))
            for mid, aid, factor, nombre, umb in dependientes:
                if mid in masters:
                    masters[mid]["dependientes"].append({"articulo_id": aid, "factor": factor, "descripcion": nombre, "umb": umb})
            return masters
        return self._cacheado("catalogo", CACHE_CATALOGO_SEG, armar)

    def buscar_productos(self, q, limite=20):
        """Masters activos cuyo código o nombre contiene cada palabra de `q` (3 letras o más)."""
        palabras = [p for p in re.sub(r"\s+", " ", str(q or "")).strip().upper().split(" ") if p]
        if not palabras or len("".join(palabras)) < 3:
            return []
        salida = []
        for m in self.catalogo().values():
            texto = (m["articulo_id"] + " " + m["descripcion"]).upper()
            if all(p in texto for p in palabras):
                salida.append({"articulo_id": m["articulo_id"], "descripcion": m["descripcion"], "umb": m["umb"]})
                if len(salida) >= limite:
                    break
        salida.sort(key=lambda x: (not x["articulo_id"].upper().startswith(palabras[0]), x["descripcion"]))
        return salida

    # ── la foto del SIC para el conteo (corte 2, F3; plan 8) ─────────────────
    def familia(self, master):
        """El master y sus presentaciones con su factor, del catálogo; si no está, él solo."""
        m = self.catalogo().get(str(master))
        base = [{"articulo_id": str(master), "factor": 1.0, "descripcion": (m or {}).get("descripcion") or "", "umb": (m or {}).get("umb") or ""}]
        for d in (m or {}).get("dependientes") or []:
            base.append({"articulo_id": str(d["articulo_id"]), "factor": float(d.get("factor") or 1), "descripcion": d.get("descripcion") or "", "umb": d.get("umb") or ""})
        return base

    def sql_stock(self, codigos, lista_dpe=(101, 202, 203)):
        lista = ",".join("'%s'" % c for c in codigos)
        return ("SELECT ArticuloID, AlmacenID, Exist FROM %s.dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID IN (%s) AND ArticuloID IN (%s) "
                "UNION ALL SELECT ArticuloID, AlmacenID, Exist FROM %s.dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID = 102 AND ArticuloID IN (%s)"
                % (self.dpe, ",".join(str(int(a)) for a in lista_dpe), lista, self.opt, lista))

    def sql_costo_opt(self, codigos):
        lista = ",".join("'%s'" % c for c in codigos)
        return ("SELECT a.ArticuloID, a.CostoUltimo FROM %s.dbo.TinvArticulos a WITH (NOLOCK) WHERE a.ArticuloID IN (%s) "
                "AND EXISTS (SELECT 1 FROM %s.dbo.TsupLiquidacionMercanciasDetalle li WITH (NOLOCK) WHERE li.ArticuloID = a.ArticuloID)" % (self.opt, lista, self.opt))

    def sql_costo_dpe(self, codigos):
        return "SELECT a.ArticuloID, a.CostoUltimo FROM %s.dbo.TinvArticulos a WITH (NOLOCK) WHERE a.ArticuloID IN (%s)" % (self.dpe, ",".join("'%s'" % c for c in codigos))

    def stock_costo(self, masters, almacen):
        """
        La foto del SIC de cada master en el almacén: stock = Σ Exist/factor de la familia (101 = 101 + 102; el 102 vive en
        Optimar) y costo = el mayor CostoUltimo de la familia con existencia (Optimar si el artículo tiene liquidaciones allá;
        si no, DPE), como getStocksBatch del WMS, pero sin CTE ni COALESCE en el WHERE: la familia se expande aquí.
        Devuelve {master: {stock, costo, articulos}}. Medido el 19/10: tres consultas, 0.35 s para 4 masters.
        """
        alm = str(almacen)
        familias = {str(m): self.familia(m) for m in masters}
        factor, dueno = {}, {}
        for m, fam in familias.items():
            for p in fam:
                if RE_CODIGO.match(p["articulo_id"]):
                    factor[p["articulo_id"]] = p["factor"] or 1.0
                    dueno[p["articulo_id"]] = m
        salida = {m: {"stock": 0.0, "costo": 0.0, "articulos": [p["articulo_id"] for p in fam]} for m, fam in familias.items()}
        if not factor:
            return salida
        codigos = sorted(factor)
        almacenes = {"101": (101, 102), "102": (101, 102), "202": (202,), "203": (203,)}.get(alm, (101, 102))
        con_existencia = set()
        for r in self.consultar(self.sql_stock(codigos), "stock"):
            aid, alm_fila = str(r["ArticuloID"]).strip(), int(r["AlmacenID"])
            if aid not in dueno:
                continue
            con_existencia.add(aid)
            if alm_fila in almacenes:
                salida[dueno[aid]]["stock"] += float(r["Exist"] or 0) / (factor[aid] or 1.0)
        costos = {str(r["ArticuloID"]).strip(): float(r["CostoUltimo"] or 0) for r in self.consultar(self.sql_costo_dpe(codigos), "costo dpe")}
        for r in self.consultar(self.sql_costo_opt(codigos), "costo opt"):
            costos[str(r["ArticuloID"]).strip()] = float(r["CostoUltimo"] or 0)
        for m in salida:
            candidatos = [costos.get(a, 0.0) for a in salida[m]["articulos"] if a in con_existencia] or [costos.get(m, 0.0)]
            salida[m]["costo"] = round(max(candidatos), 6)
            salida[m]["stock"] = round(salida[m]["stock"], 4)
        return salida
