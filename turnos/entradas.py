# -*- coding: utf-8 -*-
"""
entradas.py - La entrada del ERP ligada a la REC (corte 3, C4; plan de la etapa 4: 3.3, 4.2, 7 y 10).

    en = Entradas(almacen, parametros, sic, repo_rec, repo_id, avisador, puertas)
    en.revisar()        cada 10 minutos (hilo de tareas): lee del SIC (solo SELECT) las recepciones de compra «Completa»
                        que citan una REC recibida (ReferenciaID = id de la REC) o una de sus OC, y liga cada REC:
                          - por referencia: ReferenciaID es el id de la REC (lo que Compras teclea al registrar la entrada);
                          - por OC: una sola recepción del mismo proveedor, en la sucursal del almacén, con fecha ≥ la de
                            recibida, que no la reclame otra REC; con dos candidatas no se liga (queda para Compras).
                        Al ligar: la reserva de la OC termina (ajuste 8), la copia rec.entrada_erp va al WMS (columna P con
                        el número de la entrada, el paso de Logística cerrado, una fila del historial) y quien recibió lo
                        sabe. Si pasan N días hábiles (entradas.json: dias_habiles, 2) sin ligarse, Compras recibe la tarea
                        entrada.pendiente (recordatorio y escalamiento por avisos.json).

El cursor del plan (RecepcionID > cursor) no sirve: el RecepcionID lleva la sucursal (101…, 202…, 203…) y no crece
en un solo orden; se busca por candidatas (las referencias y las OC de las REC recibidas sin entrada), en las dos
bases (DPE y Optimar). Nada de aquí escribe en el ERP: la entrada la sigue registrando Compras.
"""
import html
import logging
import re
from datetime import timedelta

import mensajes as M
from estimador import siguiente_dia_habil

log = logging.getLogger("turnos.entradas")

RE_REC = re.compile(r"^REC-[0-9]{8}-[0-9]{4}-[0-9]{3}$")
RE_FECHA = re.compile(r"^[0-9]{8}$")
SUCURSALES = {"101": (101, 102), "102": (101, 102), "202": (202,), "203": (203,)}   # el 101 y el 102 son un solo almacén (el 102 vive en Optimar)
DIAS_HABILES_POR_OMISION = 2
MARGEN_DIAS = 7                                                                  # cuánto antes de la REC más vieja se mira el SIC


# ── reglas puras ─────────────────────────────────────────────────────────────
def referencia_normal(s):
    return re.sub(r"\s+", "", str(s or "")).upper()


def sucursales_de(almacen):
    return SUCURSALES.get(str(almacen), ())


def sql_entradas(base, referencias, ordenes, desde):
    """
    Las recepciones de compra Completa desde `desde` (YYYYMMDD) que citan alguna referencia o alguna OC de la lista.
    Sin CTE ni comentarios (reglas del SIC); solo literales validados. None si no hay nada que buscar.
    """
    refs = sorted({referencia_normal(r) for r in referencias or [] if RE_REC.match(referencia_normal(r))})
    ords = sorted({int(str(o).strip()) for o in ordenes or [] if str(o).strip().isdigit()})
    if not refs and not ords:
        return None
    if not RE_FECHA.match(str(desde or "")):
        raise ValueError("desde debe ser YYYYMMDD")
    cond = []
    if refs:
        cond.append("rm.ReferenciaID IN (%s)" % ", ".join("'%s'" % r for r in refs))
    if ords:
        cond.append("rm.OrdenID IN (%s)" % ", ".join(str(o) for o in ords))
    return ("SELECT rm.RecepcionID, CONVERT(varchar(10), rm.Fecha, 120) AS Fecha, rm.OrdenID, rm.ProveedorID, rm.SucursalID, rm.ReferenciaID, rm.FacturaID, rm.Estado "
            "FROM %s.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) WHERE rm.Estado = 'Completa' AND rm.Fecha >= '%s' AND (%s) ORDER BY rm.RecepcionID"
            % (base, desde, " OR ".join(cond)))


def normalizar(fila, base):
    """Una fila del SIC -> {id, base, fecha, orden, proveedor_id, sucursal, referencia, factura}."""
    return {"id": int(fila["RecepcionID"]), "base": base, "fecha": str(fila.get("Fecha") or "")[:10], "orden": str(fila.get("OrdenID") or "").strip(),
            "proveedor_id": str(fila.get("ProveedorID") or "").strip(), "sucursal": int(fila.get("SucursalID") or 0),
            "referencia": referencia_normal(fila.get("ReferenciaID")), "factura": str(fila.get("FacturaID") or "").strip()}


def ligar(recs, entradas, ya_ligadas=()):
    """
    recs: [{rec_id, almacen, proveedor_id, recibida_fecha (YYYY-MM-DD), ocs: [orden…]}] (las REC recibidas sin entrada).
    entradas: las filas normalizadas. ya_ligadas: [(base, id)] de entradas que ya tienen REC.
    Devuelve (ligas: [{rec_id, entrada, fuente}], ambiguas: [{rec_id, candidatas: [id…]}]).
    """
    usadas = {(b, int(i)) for b, i in ya_ligadas or ()}
    libres = [e for e in entradas or [] if (e["base"], e["id"]) not in usadas]
    por_ref = {}
    for e in libres:
        if e.get("referencia"):
            por_ref.setdefault(e["referencia"], []).append(e)
    ligas, pendientes, tomadas = [], [], set()
    for r in recs or []:
        cands = [e for e in por_ref.get(referencia_normal(r["rec_id"]), []) if (e["base"], e["id"]) not in tomadas]
        if cands:
            e = sorted(cands, key=lambda x: x["id"])[0]
            ligas.append({"rec_id": r["rec_id"], "entrada": e, "fuente": "referencia"})
            tomadas.add((e["base"], e["id"]))
        else:
            pendientes.append(r)
    cand_por_rec = {}
    for r in pendientes:
        ocs = {str(o).strip() for o in r.get("ocs") or []}
        cand_por_rec[r["rec_id"]] = [e for e in libres if (e["base"], e["id"]) not in tomadas and e["orden"] in ocs
                                     and e["proveedor_id"] == str(r.get("proveedor_id") or "").strip() and e["sucursal"] in sucursales_de(r["almacen"])
                                     and e["fecha"] >= str(r.get("recibida_fecha") or "")[:10]]
    reclamadas = {}
    for rid, cs in cand_por_rec.items():
        for e in cs:
            reclamadas.setdefault((e["base"], e["id"]), []).append(rid)
    ambiguas = []
    for r in pendientes:
        cs = cand_por_rec[r["rec_id"]]
        if len(cs) == 1 and len(reclamadas[(cs[0]["base"], cs[0]["id"])]) == 1:
            ligas.append({"rec_id": r["rec_id"], "entrada": cs[0], "fuente": "oc"})
        elif cs:
            ambiguas.append({"rec_id": r["rec_id"], "candidatas": [e["id"] for e in cs]})
    return ligas, ambiguas


def vence_aviso(recibida_en, dias_habiles, cfg):
    """El día en que, sin entrada ligada, Compras recibe la tarea: N días hábiles después de recibida (fines de semana y feriados no cuentan)."""
    d = recibida_en.date() if hasattr(recibida_en, "date") and not hasattr(recibida_en, "weekday") else recibida_en
    if hasattr(recibida_en, "hour"):
        d = recibida_en.date()
    for _ in range(max(0, int(dias_habiles or 0))):
        d = siguiente_dia_habil(d, cfg or {})
    return d


def _esc(s):
    return html.escape(str(s or ""))


def datos_entrada_erp(rec, entrada, fuente, momento_iso):
    """La copia rec.entrada_erp: la columna P del Header (lista como la que teclea Compras, con entryID), Q «Exportado ERP» y la fila del historial."""
    por = "referencia" if fuente == "referencia" else "OC"
    return {"rec_id": rec["rec_id"], "almacen": rec["almacen"],
            "entrada": {"id": entrada["id"], "base": entrada.get("base"), "fecha": entrada.get("fecha"), "factura": entrada.get("factura"), "orden": entrada.get("orden"),
                        "fuente": fuente, "referencia": entrada.get("referencia")},
            "entrada_erp_datos": [{"doc": "Entrada SIC", "entryID": str(entrada["id"]), "fileUrl": None, "fuente": "servicio de recepción: ligada por " + por,
                                   "base": entrada.get("base"), "fecha": entrada.get("fecha")}],
            "estado_logistica": "Exportado ERP",
            "historial": {"fecha": momento_iso, "referencia": rec.get("referencia") or "", "proveedor": rec.get("proveedor_nombre") or "General", "almacen": rec["almacen"],
                          "usuario": "servicio de recepción", "documentos": "Entrada ERP %s ligada por %s" % (entrada["id"], por)}}


# ── el proceso ───────────────────────────────────────────────────────────────
class Entradas:
    def __init__(self, alm, par, sic, rec, ids, avisador, puertas=()):
        self.alm = alm
        self.par = par
        self.sic = sic
        self.rec = rec
        self.ids = ids
        self.avisador = avisador
        self.rav = avisador.av if avisador else None
        self.puertas = list(puertas or [])

    def dias_habiles(self):
        p = self.par.entradas() if self.par else {}
        return int((p or {}).get("dias_habiles") or DIAS_HABILES_POR_OMISION)

    def pendientes(self):
        return self.rec.recs_sin_entrada()

    def revisar(self, ahora=None):
        """Una vuelta: liga lo que el SIC ya tiene y avisa a Compras lo que venció. Devuelve lo que hizo."""
        ahora = ahora or self.alm.ahora()
        recs = self.rec.recs_sin_entrada()
        r = {"pendientes": len(recs), "ligadas": 0, "avisadas": 0, "ambiguas": 0, "sic": bool(self.sic and self.sic.disponible)}
        if not recs:
            self.alm.meta_poner("entrada_erp_revisado", ahora.isoformat(timespec="seconds"))
            return r
        ligadas = set()
        if self.sic and self.sic.disponible:
            desde = (min(x["recibida_en"] for x in recs) - timedelta(days=MARGEN_DIAS)).strftime("%Y%m%d")
            refs = [x["rec_id"] for x in recs]
            ords = sorted({o for x in recs for o in (x.get("ocs") or [])})
            entradas = []
            for base, nombre in ((self.sic.dpe, "DPE"), (self.sic.opt, "OPT")):
                sql = sql_entradas(base, refs, ords, desde)
                if not sql:
                    continue
                try:
                    entradas += [normalizar(f, nombre) for f in self.sic.consultar(sql, "entradas " + nombre)]
                except Exception as e:  # noqa: BLE001 — sin SIC esta vuelta, la siguiente lo intenta
                    log.exception("recepciones del SIC (%s)", nombre)
                    r["error"] = str(e).splitlines()[0][:160]
            recs_p = [dict(x, recibida_fecha=x["recibida_en"].date().isoformat()) for x in recs]
            ligas, ambiguas = ligar(recs_p, entradas, self.rec.entradas_ligadas())
            r["ambiguas"] = len(ambiguas)
            for lg in ligas:
                rec = next(x for x in recs if x["rec_id"] == lg["rec_id"])
                if self._ligar(rec, lg["entrada"], lg["fuente"], ahora):
                    ligadas.add(rec["rec_id"])
                    r["ligadas"] += 1
        dias = self.dias_habiles()
        for rec in recs:
            if rec["rec_id"] in ligadas or (rec.get("entrada_erp") or "pendiente") != "pendiente":
                continue
            cfg = self.par.almacen(rec["almacen"]) if self.par else None
            if ahora.date() >= vence_aviso(rec["recibida_en"], dias, cfg or {}):
                self._avisar(rec, dias, ahora)
                r["avisadas"] += 1
        self.alm.meta_poner("entrada_erp_revisado", ahora.isoformat(timespec="seconds"))
        return r

    def _ligar(self, rec, entrada, fuente, ahora):
        completa = self.rec.rec(rec["rec_id"]) or rec
        datos = datos_entrada_erp(completa, entrada, fuente, ahora.isoformat(timespec="seconds"))
        if not self.rec.ligar_entrada(rec["rec_id"], entrada, fuente, ahora, datos):
            return False
        edicion = "Entrada ERP %s ligada por %s." % (entrada["id"], "referencia" if fuente == "referencia" else "OC")
        if self.avisador and self.rav:
            for e in self.rav.eventos_abiertos(tipo="entrada.pendiente", entidad_id=rec["rec_id"]):
                try:
                    self.avisador.atender(e["evento_id"], "sistema", "ligar", edicion)
                except Exception:  # noqa: BLE001
                    log.exception("cierre del aviso entrada.pendiente de la %s", rec["rec_id"])
        # Etapa 5 (D5): la entrada ligada ya no avisa a nadie: se ve en la ficha de oficina y en el expediente.
        return True

    def _avisar(self, rec, dias, ahora):
        if self.avisador:
            try:
                self.avisador.emitir("entrada.pendiente", "recepcion", rec["rec_id"], rec["almacen"], M.entrada_pendiente(rec, dias),
                                     [{"texto": "Ver REC", "accion": "verrec", "datos": rec["rec_id"]}], regla={"rol": "COMPRAS", "funcion": "compras"},
                                     datos={"recibida_en": str(rec.get("recibida_en") or ""), "dias_habiles": dias})
            except Exception:  # noqa: BLE001
                log.exception("aviso entrada.pendiente de la %s", rec["rec_id"])
        self.rec.marcar_entrada_avisada(rec["rec_id"], ahora)
