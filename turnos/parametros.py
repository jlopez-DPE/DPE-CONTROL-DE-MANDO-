# -*- coding: utf-8 -*-
"""
parametros.py - Los parámetros del estimador, leídos de turnos/parametros/.

    almacenes.json   lo edita el usuario: feriados, días sin recepción, redondeo y, por
                     almacén, apertura, cierre de recepción, almuerzo (`null` = no hay),
                     capacidad y el interruptor de la negativa automática (D13, D15).
    aperturas.json   lo escribe recalibrar.py: la apertura real por almacén y día de la
                     semana (mediana del primer «Atender», con 4 o más días). Si existe para
                     ese día, manda sobre la apertura de almacenes.json (16/10/2026).
    duraciones.json  cuánto dura una recepción (planificacion/etapa-02b/duraciones.py y,
                     después, recalibrar.py).
    llegadas.json    la ventana de días de la OC a la llegada, por proveedor
    citas.json       las citas por proveedor para la TV (C1): día habitual, franja y plazo real; lo escribe citas.py
                     (planificacion/etapa-01/tiempos_proveedor.py).

Se releen solos cuando cambia la fecha de modificación del archivo: no hay que
reiniciar el servicio. Un archivo mal escrito no tumba nada: se avisa y se
sigue con lo último que se leyó bien (o con nada, y el estimador queda apagado
para ese almacén).

    python turnos/parametros.py          valida y muestra lo que hay
"""
import json
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CARPETA = AQUI / "parametros"
# Corte 2, F3 (conteos.json): decisiones del visto bueno del 16/10/2026.
CONTEOS_POR_OMISION = {"umbral_menor_rd": 200.0, "menor_acumulada_rd": 200.0, "menor_acumulada_dias": 30.0, "tope_gerencia_rd": 5000.0, "recuento_misma_persona": False}
DIAS = {"D": 6, "L": 0, "M": 1, "X": 2, "J": 3, "V": 4, "S": 5}      # letra -> weekday() de Python
DIAS_COBERTURA_FERIADOS = 60
# 04/11/2026: los motivos del conduce de devolución si falta devoluciones.json (los mismos del archivo).
MOTIVOS_DEVOLUCION = [{"id": "averia_transporte", "texto": "Avería en el transporte", "averia": True}, {"id": "empaque", "texto": "Empaque roto o mojado", "averia": True},
                      {"id": "aplastado", "texto": "Producto aplastado o mal estibado", "averia": True}, {"id": "vencido", "texto": "Producto vencido o por vencer"},
                      {"id": "equivocado", "texto": "Producto equivocado (no es el de la OC)"}, {"id": "presentacion", "texto": "Presentación o medida distinta"},
                      {"id": "calidad", "texto": "Defecto de calidad"}, {"id": "de_mas", "texto": "Llegó de más (no se recibe)", "solo_sistema": True},
                      {"id": "rechazo_compras", "texto": "No esperado rechazado por Compras", "solo_sistema": True}, {"id": "otro", "texto": "Otro", "nota": True}]
RE_HORA = re.compile(r"^(\d{1,2}):(\d{2})$")


def hora(valor):
    """'07:30' -> time(7, 30); '' o None -> None. Lanza ValueError si no se entiende."""
    s = str(valor or "").strip()
    if not s:
        return None
    m = RE_HORA.match(s)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("hora no válida: «%s» (use HH:MM)" % s)
    return time(int(m.group(1)), int(m.group(2)))


def validar_almacenes(crudo):
    """
    (parámetros limpios, errores, faltantes). Los errores son de forma (el archivo no sirve);
    los faltantes son valores en blanco que el usuario todavía no dio (el estimador trabaja
    sin ellos y lo dice).
    """
    errores, faltantes = [], []
    limpio = {"feriados": set(), "dias_sin_recepcion": set(), "redondeo_min": 10, "almacenes": {}}
    if not isinstance(crudo, dict):
        return limpio, ["el archivo no es un objeto JSON"], faltantes
    for f in crudo.get("feriados") or []:
        try:
            limpio["feriados"].add(date.fromisoformat(str(f)))
        except ValueError:
            errores.append("feriado no válido: «%s» (use AAAA-MM-DD)" % f)
    for d in crudo.get("dias_sin_recepcion") or []:
        letra = str(d).strip().upper()[:1]
        if letra not in DIAS:
            errores.append("día no válido en dias_sin_recepcion: «%s» (use D L M X J V S)" % d)
        else:
            limpio["dias_sin_recepcion"].add(DIAS[letra])
    try:
        r = int(crudo.get("redondeo_min", 10))
        if not 1 <= r <= 60:
            raise ValueError
        limpio["redondeo_min"] = r
    except (TypeError, ValueError):
        errores.append("redondeo_min debe ser un entero entre 1 y 60")
    alms = crudo.get("almacenes") or {}
    if not isinstance(alms, dict) or not alms:
        errores.append("falta la sección «almacenes»")
        alms = {}
    for alm, a in alms.items():
        alm = str(alm).strip()
        if not isinstance(a, dict):
            errores.append("almacén %s: debe ser un objeto" % alm)
            continue
        p = {"apertura": None, "cierre": None, "almuerzo": None, "capacidad": 1, "negar_fuera_de_horario": False}
        for campo in ("apertura", "cierre"):
            try:
                p[campo] = hora(a.get(campo))
            except ValueError as e:
                errores.append("almacén %s, %s: %s" % (alm, campo, e))
            if p[campo] is None:
                faltantes.append("%s: %s" % (alm, campo))
        # Almuerzo: `null` (o lista vacía) es «no hay almuerzo», dicho a propósito (16/10/2026); la clave
        # ausente o las horas en blanco siguen siendo un faltante que se avisa.
        if "almuerzo" in a and (a["almuerzo"] is None or a["almuerzo"] == []):
            alm_ini, alm_fin, sin_almuerzo = "", "", True
        else:
            alm_ini, alm_fin = (list(a.get("almuerzo") or ["", ""]) + ["", ""])[:2]
            sin_almuerzo = False
        try:
            ini, fin = hora(alm_ini), hora(alm_fin)
            if ini and fin:
                if fin <= ini:
                    errores.append("almacén %s: el almuerzo termina antes de empezar" % alm)
                else:
                    p["almuerzo"] = (ini, fin)
            elif ini or fin:
                errores.append("almacén %s: el almuerzo necesita inicio y fin" % alm)
            elif not sin_almuerzo:
                faltantes.append("%s: almuerzo" % alm)
        except ValueError as e:
            errores.append("almacén %s, almuerzo: %s" % (alm, e))
        if p["apertura"] and p["cierre"] and p["cierre"] <= p["apertura"]:
            errores.append("almacén %s: el cierre no es posterior a la apertura" % alm)
        try:
            cap = int(a.get("capacidad") or 1)
            if not 1 <= cap <= 2:
                raise ValueError
            p["capacidad"] = cap
        except (TypeError, ValueError):
            errores.append("almacén %s: capacidad debe ser 1 o 2" % alm)
        p["negar_fuera_de_horario"] = bool(a.get("negar_fuera_de_horario", False))
        # Corte 3, C2: la ubicación del almacén [lat, lon] para la hora estimada de llegada del chofer; null si no se sabe.
        u = a.get("ubicacion")
        p["ubicacion"] = None
        if u is not None:
            try:
                lat, lon = float(u[0]), float(u[1])
                if -90 <= lat <= 90 and -180 <= lon <= 180 and len(u) == 2:
                    p["ubicacion"] = (lat, lon)
                else:
                    errores.append("almacén %s: ubicacion fuera de rango" % alm)
            except (TypeError, ValueError, IndexError):
                errores.append("almacén %s: ubicacion debe ser [latitud, longitud]" % alm)
        # Corte 2 (F2): dónde se atiende el turno de este almacén: en la cola del WMS (como el corte 1.1) o en la mini app.
        modo = str(a.get("atencion_en") or "wms").strip().lower()
        if modo not in ("wms", "miniapp"):
            errores.append("almacén %s: atencion_en debe ser wms o miniapp" % alm)
            modo = "wms"
        p["atencion_en"] = modo
        limpio["almacenes"][alm] = p
    return limpio, errores, faltantes


def cobertura_feriados(feriados):
    """Hasta qué fecha se considera completa la lista: el 31/12 del último año que aparece."""
    if not feriados:
        return None
    return date(max(f.year for f in feriados), 12, 31)


def avisos_de(limpio, hoy):
    """Lo que hay que decir al arrancar y en la cola del WMS."""
    avisos = []
    fin = cobertura_feriados(limpio["feriados"])
    limite = hoy + timedelta(days=DIAS_COBERTURA_FERIADOS)
    if fin is None or fin < limite:
        avisos.append("La lista de feriados %s: cargue los de %d en turnos/parametros/almacenes.json."
                      % ("está vacía" if fin is None else "termina el %s y no cubre los próximos %d días" % (fin.strftime("%d/%m/%Y"), DIAS_COBERTURA_FERIADOS),
                         (fin.year + 1) if fin else hoy.year))
    return avisos


class _Archivo:
    """Un JSON que se relee cuando cambia en disco; conserva lo último válido si el nuevo falla."""

    def __init__(self, ruta, convertir, opcional=False):
        self.ruta = Path(ruta)
        self.convertir = convertir
        self.opcional = opcional
        self.mtime = None
        self.valor = None
        self.error = None

    def leer(self):
        try:
            m = self.ruta.stat().st_mtime
        except OSError:
            if self.valor is None and not self.opcional:
                self.error = "no existe " + self.ruta.name
            return self.valor
        if m == self.mtime:
            return self.valor
        try:
            crudo = json.loads(self.ruta.read_text(encoding="utf-8"))
            self.valor = self.convertir(crudo)
            self.error = None
        except (ValueError, OSError) as e:
            self.error = "%s: %s" % (self.ruta.name, e)
        self.mtime = m
        return self.valor


TZ = timezone(timedelta(hours=-4), "AST")      # la hora del almacén, como almacen.TZ
LETRA_DIA = {v: k for k, v in DIAS.items()}       # weekday() -> letra


def apertura_recalibrada(aperturas, alm, fecha):
    """
    La apertura real de ese almacén para el día de la semana de `fecha`, según aperturas.json
    (recalibrar.py: mediana del primer «Atender» cuando el día junta 4 o más registros), o None.
    """
    try:
        d = ((aperturas or {}).get("por_almacen") or {}).get(str(alm)) or {}
        h = (d.get(LETRA_DIA[fecha.weekday()]) or {}).get("hora")
        return hora(h) if h else None
    except (ValueError, AttributeError, KeyError):
        return None


class Parametros:
    def __init__(self, carpeta=None):
        self.carpeta = Path(carpeta or CARPETA)
        self._almacenes = _Archivo(self.carpeta / "almacenes.json", self._convertir_almacenes)
        self._duraciones = _Archivo(self.carpeta / "duraciones.json", lambda c: c if isinstance(c, dict) else {})
        self._llegadas = _Archivo(self.carpeta / "llegadas.json", lambda c: c if isinstance(c, dict) else {})
        self._aperturas = _Archivo(self.carpeta / "aperturas.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._avisos = _Archivo(self.carpeta / "avisos.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._conteos = _Archivo(self.carpeta / "conteos.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._citas = _Archivo(self.carpeta / "citas.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._entradas = _Archivo(self.carpeta / "entradas.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._empresa = _Archivo(self.carpeta / "empresa.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._devoluciones = _Archivo(self.carpeta / "devoluciones.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self._piloto = _Archivo(self.carpeta / "piloto.json", lambda c: c if isinstance(c, dict) else {}, opcional=True)
        self.errores_almacenes, self.faltantes = [], []

    def plazos_aviso(self, tipo):
        """
        Lo que avisos.json dice de un tipo de evento (etapa 5): {bot, para, suena, canales, recordar_min, escalar_min,
        escalar_habiles_h, escalar_a, informativo}; los que el archivo no nombra toman `por_omision`.
        '_reintentos' devuelve {reintentos_min}. Sin archivo, sin plazos.
        """
        a = self._avisos.leer() or {}
        if tipo == "_reintentos":
            return {"reintentos_min": a.get("reintentos_min")} if a.get("reintentos_min") else None
        if not a:
            return None
        base = dict(a.get("por_omision") or {})
        base.update((a.get("eventos") or {}).get(tipo) or {})
        base.setdefault("bot", "recepcion")
        base.setdefault("suena", True)
        return base

    def avisos_config(self):
        """
        Lo general de avisos.json (etapa 5): transicion_auditoria, manana_hora, salida_pendiente_min, resumen_diario_hora. Etapa 6 (F0):
        auditoria_cubre (los tipos que ya cubre el bot de auditoría: el servicio los registra y no los manda) y agenda_hora.
        """
        a = self._avisos.leer() or {}
        cubre = a.get("auditoria_cubre") or []
        return {"transicion_auditoria": bool(a.get("transicion_auditoria", False)), "manana_hora": str(a.get("manana_hora") or "09:45"),
                "salida_pendiente_min": int(a.get("salida_pendiente_min") or 30), "resumen_diario_hora": str(a.get("resumen_diario_hora") or "18:30"),
                "auditoria_cubre": [str(x) for x in cubre] if isinstance(cubre, list) else [], "agenda_hora": str(a.get("agenda_hora") or "17:00")}

    def resumen_diario_hora(self):
        """F6: la hora del resumen diario (avisos.json: resumen_diario_hora); '18:30' si falta."""
        a = self._avisos.leer() or {}
        return str(a.get("resumen_diario_hora") or "18:30")

    def calendario(self, alm):
        """Lo que hace falta para contar horas hábiles de un almacén (etapa 5): apertura, cierre, dias_sin_recepcion (weekday) y feriados."""
        g = self.almacenes()
        p = g["almacenes"].get(str(alm)) or {}
        return {"apertura": p.get("apertura"), "cierre": p.get("cierre"), "dias_sin_recepcion": set(g.get("dias_sin_recepcion") or ()),
                "feriados": set(g.get("feriados") or ())}

    def _convertir_almacenes(self, crudo):
        limpio, errores, faltantes = validar_almacenes(crudo)
        if errores:
            raise ValueError("; ".join(errores))
        self.faltantes = faltantes
        return limpio

    def almacenes(self):
        v = self._almacenes.leer()
        return v or {"feriados": set(), "dias_sin_recepcion": set(), "redondeo_min": 10, "almacenes": {}}

    def almacen(self, alm, fecha=None):
        """
        Los parámetros de un almacén con las reglas generales, o None si no está en el archivo.
        Con `fecha`, la apertura es la real de ese día de la semana si la recalibración la tiene
        (aperturas.json); si no, la de almacenes.json, que queda como valor por omisión.
        """
        g = self.almacenes()
        p = g["almacenes"].get(str(alm))
        if not p:
            return None
        r = dict(p, feriados=g["feriados"], dias_sin_recepcion=g["dias_sin_recepcion"], redondeo_min=g["redondeo_min"],
                 apertura_fuente="almacenes.json" if p.get("apertura") else None)
        if fecha is not None:
            real = apertura_recalibrada(self.aperturas(), alm, fecha)
            if real:
                r.update(apertura=real, apertura_fuente="recalibrada")
        return r

    def aperturas(self):
        return self._aperturas.leer() or {}

    def atencion(self):
        """{almacén: "wms" | "miniapp"}: dónde se atienden los turnos de cada almacén (corte 2)."""
        return {alm: p.get("atencion_en", "wms") for alm, p in self.almacenes()["almacenes"].items()}

    def motivos_devolucion(self):
        """
        04/11/2026: los motivos del conduce de devolución (devoluciones.json): [{id, texto, averia, nota, solo_sistema}]. Sin el archivo,
        los mismos que trae el repositorio, para que la pantalla del encargado nunca quede sin lista.
        """
        lista = (self._devoluciones.leer() or {}).get("motivos") or MOTIVOS_DEVOLUCION
        out = []
        for m in lista:
            if isinstance(m, dict) and str(m.get("id") or "").strip() and str(m.get("texto") or "").strip():
                out.append({"id": str(m["id"]).strip()[:40], "texto": str(m["texto"]).strip()[:60], "averia": bool(m.get("averia")),
                            "nota": bool(m.get("nota")), "solo_sistema": bool(m.get("solo_sistema"))})
        return out or [dict(x) for x in MOTIVOS_DEVOLUCION]

    def empresa(self):
        """La cabecera de la empresa en la OC impresa (empresa.json): nombre, direccion, telefonos, correo, rnc."""
        e = {"nombre": "D PLASTICOS EDISON SRL", "direccion": "", "telefonos": "", "correo": "", "rnc": ""}
        for k, v in (self._empresa.leer() or {}).items():
            if k in e and v is not None:
                e[k] = str(v).strip()
        return e

    def entradas(self):
        """C4 (28/10): la entrada del ERP (entradas.json): dias_habiles (2) hasta avisar a Compras."""
        e = {"dias_habiles": 2}
        for k, v in (self._entradas.leer() or {}).items():
            if k in e and v is not None:
                e[k] = int(v)
        return e

    def conteos(self):
        """Los parámetros del conteo (corte 2, F3) con sus valores por omisión si el archivo falta o no los trae."""
        c = dict(CONTEOS_POR_OMISION)
        for k, v in (self._conteos.leer() or {}).items():
            if k in c and v is not None:
                c[k] = bool(v) if isinstance(c[k], bool) else float(v)
        return c

    def piloto(self):
        """
        El piloto (10/11/2026, 022): {inicio: datetime con -04:00 o None, fin: date o None, error: texto o None}.
        inicio vacío = todo es prueba; fin vacío = el piloto sigue (el Admin puede marcar una REC como prueba).
        Un valor que no se entiende cuenta como vacío y deja el error (la marca queda del lado seguro: prueba).
        """
        c = self._piloto.leer() or {}
        r = {"inicio": None, "fin": None, "error": None}
        crudo = str(c.get("inicio") or "").strip()
        if crudo:
            try:
                d = datetime.strptime(crudo, "%Y-%m-%d %H:%M") if len(crudo) > 10 else datetime.strptime(crudo, "%Y-%m-%d")
                r["inicio"] = d.replace(tzinfo=TZ)
            except ValueError:
                r["error"] = "piloto.json: inicio «%s» no es AAAA-MM-DD ni AAAA-MM-DD HH:MM; todo sigue siendo prueba" % crudo
        crudo = str(c.get("fin") or "").strip()
        if crudo:
            try:
                r["fin"] = datetime.strptime(crudo, "%Y-%m-%d").date()
            except ValueError:
                r["error"] = "piloto.json: fin «%s» no es AAAA-MM-DD; el piloto sigue" % crudo
        return r

    def duraciones(self):
        return self._duraciones.leer() or {}

    def llegadas(self):
        return self._llegadas.leer() or {}

    def citas(self):
        """C1 (28/10): las citas por proveedor (citas.json, lo escribe citas.py desde el SIC los lunes); vacío si no hay."""
        return self._citas.leer() or {}

    def ventanas(self):
        """
        Hasta cuántos días de edad una OC abierta es una llegada probable: el P90 general y el de cada
        proveedor con muestra (llegadas.json), por id. El WMS lo usa para mandar solo la mercancía de esas OC.
        """
        ll = self.llegadas()
        por = {}
        for nombre, d in (ll.get("por_proveedor") or {}).items():
            if d.get("id") is not None and d.get("P90") is not None:
                por[str(d["id"])] = max(1.0, float(d["P90"]))
        g = (ll.get("general") or {}).get("P90")
        return {"general": (max(1.0, float(g)) if g is not None else None), "por_proveedor": por}

    def faltan_archivos(self):
        """
        [(archivo, por que)] de los parametros obligatorios que no se pudieron leer NUNCA: no existen o no se entienden
        (11/11/2026). Sin almacenes.json no hay horarios ni feriados, y sin duraciones.json y llegadas.json no hay turno
        estimado: antes el servicio arrancaba igual con un «AVISO»; ahora correr.py no arranca. Un archivo que se daña con
        el servicio corriendo no lo tumba: sigue con lo ultimo que leyo bien y lo dice en la cola del WMS.
        """
        out = []
        for a in (self._almacenes, self._duraciones, self._llegadas):
            a.leer()
            if a.valor is None:
                out.append(("turnos/parametros/" + a.ruta.name, a.error or ("no existe " + a.ruta.name)))
        return out

    def transicion_incompleta(self):
        """
        Etapa 6 (F6): los avisos que `auditoria_cubre` nombra y todavía no se pueden dar por cubiertos, porque su relevo sale dentro
        de otro (`cubre_con`) que no está en la lista. No es un hueco: este bot los sigue mandando. Se dice al arrancar.
        """
        a = self._avisos.leer() or {}
        cubre = a.get("auditoria_cubre") or []
        cubre = set(str(x) for x in cubre) if isinstance(cubre, list) else set()
        out = []
        for tipo in sorted(cubre):
            con = ((a.get("eventos") or {}).get(tipo) or {}).get("cubre_con")
            if con and con not in cubre:
                out.append("avisos.json: «%s» está en auditoria_cubre, pero su relevo sale dentro de «%s», que no está: lo sigue mandando este bot "
                           "hasta que se agregue «%s»." % (tipo, con, con))
        return out

    def avisos(self, hoy=None):
        hoy = hoy or date.today()
        out = list(self.transicion_incompleta())
        self.almacenes()
        self.aperturas()
        for a in (self._almacenes, self._duraciones, self._llegadas, self._aperturas):
            if a.error:
                out.append("Parámetros: " + a.error)
        if self.faltantes:
            # Por campo, con sus almacenes, y qué consecuencia tiene cada falta.
            por_campo = {}
            for f in self.faltantes:
                alm, campo = [x.strip() for x in f.split(":", 1)]
                por_campo.setdefault(campo, []).append(alm)
            efectos = {"cierre": "Sin cierre, ningún turno se marca «fuera de horario»",
                       "almuerzo": "Sin almuerzo, la hora estimada no salta el mediodía",
                       "apertura": "Sin apertura, un turno de madrugada no se corre a la hora de abrir"}
            out.append("Faltan horarios en almacenes.json: %s. %s." % (
                "; ".join("%s (%s)" % (campo, ", ".join(alms)) for campo, alms in por_campo.items()),
                ". ".join(efectos[c] for c in por_campo if c in efectos)))
        out += avisos_de(self.almacenes(), hoy)
        piloto = self.piloto()
        if piloto["error"]:
            out.append(piloto["error"])
        elif not piloto["inicio"]:
            out.append("piloto.json sin inicio: todo lo que se registre es prueba y el cierre no lo juzga (022).")
        if not self.duraciones():
            out.append("No hay duraciones.json: el estimador no puede dar hora.")
        return out


def main():
    p = Parametros(sys.argv[1] if len(sys.argv) > 1 else None)
    g = p.almacenes()
    print("Carpeta:", p.carpeta)
    for a in (p._almacenes, p._duraciones, p._llegadas, p._aperturas):
        print(" ", a.ruta.name, "->", "error: " + a.error if a.error else ("ok" if a.ruta.exists() else "no existe (opcional)"))
    print("Feriados:", ", ".join(sorted(f.isoformat() for f in g["feriados"])) or "(ninguno)")
    print("Sin recepción (weekday):", sorted(g["dias_sin_recepcion"]), "· redondeo:", g["redondeo_min"], "min")
    for alm, a in sorted(g["almacenes"].items()):
        print("  %s: apertura %s · cierre %s · almuerzo %s · capacidad %d · negar fuera de horario: %s" % (
            alm, a["apertura"] or "—", a["cierre"] or "—",
            ("%s-%s" % (a["almuerzo"][0].strftime("%H:%M"), a["almuerzo"][1].strftime("%H:%M"))) if a["almuerzo"] else "—",
            a["capacidad"], "sí" if a["negar_fuera_de_horario"] else "no"))
    d = p.duraciones()
    if d:
        print("Duraciones: n=%s, mediana general %s min, modelo %s, %d proveedores con muestra" % (
            d.get("n"), (d.get("minutos_general") or {}).get("mediana"), d.get("modelo_recomendado"), len(d.get("por_proveedor") or {})))
    ap = (p.aperturas() or {}).get("por_almacen") or {}
    if ap:
        for alm, dias in sorted(ap.items()):
            print("Apertura real %s: %s" % (alm, ", ".join("%s %s (n=%s)" % (letra, v.get("hora"), v.get("n")) for letra, v in dias.items()) or "—"))
    else:
        print("Apertura real por día: todavía ninguna (la recalibración la calcula con 4 o más días); rige la de almacenes.json")
    for aviso in p.avisos():
        print("AVISO:", aviso)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
