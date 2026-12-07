# -*- coding: utf-8 -*-
"""
extraer_wms.py - La extraccion del WMS hacia la capa `stg` del cierre semanal.

QUE HACE

    Lee las hojas del WMS y las deja tal como vinieron: todo texto, sin
    convertir codigos ni fechas. La conversion ocurre despues, al pasar a
    `mod`, y una sola vez. Cada corrida se registra con sus conteos de filas,
    su huella y su hora, que es lo que la regla R00 necesita para decir si la
    semana se puede dictaminar.

DE DONDE LEE

    La fuente es intercambiable, porque hoy el WMS se exporta a mano y manana
    se leera solo:

        export  - el .xlsx que alguien baja del WMS (funciona hoy)
        sheets  - la API de Google Sheets (pendiente de credenciales)
        instantanea - el JSON que arma el propio WMS y deja en Drive
        webapp  - una Web App del WMS con token (el dominio no lo permite hoy)

    Lo que cambia es de donde salen las filas. Todo lo demas -validacion,
    huellas, registro, comparacion- es el mismo camino, asi que el dia que se
    enchufe la fuente automatica no hay que reescribir nada.

LO QUE NUNCA SALE

    La columna Password de WMS_Usuarios no se copia. No hace falta para
    ninguna regla y no tiene por que existir dos veces.

NADA SE BORRA

    Cada extraccion vive en su propia carpeta. Comparar dos extracciones dice
    que se agrego, que cambio y que desaparecio del origen, que es justo lo
    que el ERP no avisa.
"""
import argparse
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "data" / "stg" / "wms"
REGISTRO = DESTINO / "registro.json"

# Las columnas que el diccionario declara para cada hoja. Si el WMS cambia una
# columna de nombre o de orden, R00 tiene que enterarse el mismo dia.
ESQUEMA = {
    "WMS_Conteos_Header": [
        "ConteoID", "FechaCreacion", "TipoOrigen", "ReferenciaOrigen", "AlmacenID", "Estado",
        "UsuarioAsignado", "Prioridad", "FechaCierre", "MotivoCierre", "ReferenciaERP_Cierre",
        "HoraLlegada", "HoraSalida", "Transporte_Datos", "ConteoPadreID", "EntradaERP_Datos",
        "Estado_Logistica"],
    "WMS_Conteos_Detalle": [
        "DetalleID", "ConteoID", "ArticuloID", "Descripcion", "UMB_Principal", "Cantidad_Esperada",
        "Stock_Snapshot", "Costo_Snapshot", "Conteo_Cajas", "Conteo_Unidades", "Cantidad_Averiada",
        "Comentario_Linea", "Total_Convertido", "Factor_Caja", "Diferencia", "Metadata_Ordenes",
        "Cantidad_Recibida_Logistica"],
    "WMS_Logistica_Historial": [
        "Fecha Registro", "Conteo ID", "Referencia", "Proveedor", "Almacén", "Usuario",
        "Placa Vehículo", "Nombre Chofer", "Hora Llegada", "Hora Salida", "Documentos",
        "Total Esperado", "Total Recibido", "Diferencia Global", "Total Averías", "URLs Fotos"],
    "WMS_Maestro_Productos": [
        "ArticuloID", "Nombre", "Linea", "Clase", "SubClase", "ProveedorID", "Activo",
        "EsDependiente", "MasterID", "UMB"],
    "WMS_Maestro_Proveedores": ["ProveedorID", "Nombre"],
    "WMS_Usuarios": [
        "UsuarioID", "NombreCompleto", "Password", "Almacenes", "Rol", "Activo", "PermisosVista",
        "EmailNotificacion"],
}
# La llave natural de cada hoja. Comparar por numero de fila no sirve: basta que
# alguien ordene la hoja para que todo parezca cambiado. Sin llave declarada se
# compara por posicion, que es lo unico que queda.
LLAVES = {
    "WMS_Conteos_Header": ["ConteoID"],
    "WMS_Conteos_Detalle": ["DetalleID"],
    "WMS_Logistica_Historial": ["Conteo ID", "Fecha Registro"],
    "WMS_Maestro_Productos": ["ArticuloID"],
    "WMS_Maestro_Proveedores": ["ProveedorID"],
    "WMS_Usuarios": ["UsuarioID"],
    "WMS_Config": ["Clave"],
    "WMS_Recepcion_Llegada": ["TurnoID"],
}
# Hojas que pueden faltar o venir vacias sin que eso sea un problema: las dos del
# Expediente las crea el propio modulo cuando hacen falta, y WMS_Config la crea la
# instalacion pero ningun controlador la lee (solo aparece en Setup_Clon y
# WMS_Setup), asi que vacia es su estado normal y no puede bloquear una semana.
# WMS_Recepcion_Llegada son los turnos de llegada de proveedores (etapa 2): se
# declara antes de que exista en el WMS, para que el dia que aparezca no detenga
# la carga. Ninguna regla la lee todavia.
OPCIONALES = {"WMS_Cruces_Frecuentes", "WMS_Expediente_Acciones", "WMS_Config",
              "WMS_Recepcion_Llegada"}
# Lo que no se copia nunca, por hoja.
PROHIBIDAS = {"WMS_Usuarios": {"Password"}}
# Cache del propio WMS: no es dato, es un sobrante de pantalla.
# WMS_Usuarios_Cambios (24/11/2026): la bitácora de la pestaña «Usuarios y roles» (quién cambió el rol, las pantallas o
# el correo de quién). Es administración, no inventario: ninguna regla la lee. Desde el 23/11 a las 15:43 llegaba en la
# instantánea, sin declarar, y la carga rechazaba la instantánea entera (el WMS quedó congelado en el cierre).
# WMS_Alertas y WMS_KPI_Diario (25/11/2026, Centro de mando M1): las llena el WMS con lo que este mismo cierre le publica
# (centro_mando.json). Son salida del cierre: copiarlas de vuelta seria darle la vuelta al circulo. El exportador del WMS ya
# las deja fuera (EXPORT_HOJAS_FUERA); si alguna vez llegan, aqui se saltan en vez de rechazar la instantanea entera.
# WMS_Diferencias y WMS_OC_Enlaces (25/11/2026): las llena el modulo de turnos del WMS con lo que le manda el servicio de
# recepcion (el WMS solo las ensena). Hoy existen en el clon y no en el original. El dueno de esos datos es el servicio, y
# el cierre ya lo lee de ahi (fuente RECEPCION: las diferencias, los ajustes, las investigaciones): la copia del WMS seria
# un duplicado. WMS_OC_Enlaces ademas no es inventario: son los enlaces de entrada de cada orden de compra, que no tienen
# por que guardarse en la base del cierre. Sin esto, el dia que el modulo suba al original la instantanea entera se rechaza.
# WMS_Auditoria (30/11/2026, Fase 0, bloque E): quien cambio que en el WMS (una fila por cada cambio de verdad, con el
# antes y el despues). Decision de la direccion del 26/11/2026: SI viaja en la copia de cada noche (es su respaldo) y el
# cierre la ignora desde el mismo cambio que la crea, para que no tumbe la carga. Se leera cuando M4 necesite los
# patrones por persona; ese dia se declara en ESQUEMA y sale de aqui.
# WMS_Mando_Areas, WMS_Mando_Config y WMS_Mando_SIC (02/12/2026, Centro de mando M2, bloque 1): las tres hojas de «Quien
# responde» (el dueño de cada area por almacen, la escalera y las firmas, y que usuario del SIC es cada persona). Viajan en
# la copia de cada noche, que es su respaldo, pero el cierre NO las lee de ahi: las lee de mando_wms.json, que el WMS deja
# cada 5 minutos en la carpeta del Centro de mando (mando.py, leer_tabla), porque la copia es de una vez al dia y del WMS
# original, y la tabla tiene que valer en la revision siguiente y para el WMS de cada carpeta. Se declaran aqui en el mismo
# cambio que las crea, para que el dia que lleguen no tumben la carga.
# WMS_Mando_Extra (03/12/2026, rediseño R1): lo que el formato 3 del Centro de mando trae de mas (los 12 meses, los
# sensibles y las dos agendas), en trozos. Lo escribe el cargador del WMS con lo que el propio cierre publico: no es dato
# del WMS. La copia de la noche no la trae (EXPORT_HOJAS_FUERA); se declara aqui por si una copia vieja o a mano la trae.
# WMS_Mando_Buzon (02/12/2026, M2, bloque 2): las acciones sobre los casos (recontar, firmar...). Viaja en la copia, que es
# su respaldo; el cierre la lee de mando_buzon.json (m2_buzon.py, leer_buzon), por la misma razon que las tres de arriba.
IGNORAR = {"WMS_Dashboard_Cache", "WMS_Usuarios_Cambios", "WMS_Alertas", "WMS_KPI_Diario", "WMS_Diferencias", "WMS_OC_Enlaces",
           "WMS_Auditoria", "WMS_Mando_Areas", "WMS_Mando_Config", "WMS_Mando_SIC", "WMS_Mando_Extra", "WMS_Mando_Buzon"}
# Columnas que el WMS agrego AL FINAL de una hoja declarada. No se exigen (una copia vieja no las trae) y no cambian la
# revision: _revisar solo mira que las declaradas vengan primero y en su orden. Estan aqui para que conste que el cierre
# las conoce: una columna nueva se anota aqui en el mismo cambio que la crea, y siempre va al final (en medio, o con otro
# nombre, las columnas dejan de cuadrar y la instantanea entera se rechaza).
#   Nivel (25/11/2026): el nivel de cada usuario en el Centro de mando (1 a 6, o vacio).
AL_FINAL = {"WMS_Usuarios": ["VerMoneda", "VerIA", "CorreoAcceso", "EmpleadoSIC", "Nivel"]}


# Una fecha con hora, sin zona horaria: '2026-07-17 11:14:26' o con decimales de
# segundo. Si trae Z o un desfase, no entra aqui a proposito.
_RX_MOMENTO = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:\.(\d+))?$")
# Una hora sola (HoraLlegada, HoraSalida). El WMS la devuelve como se ve en la
# celda -'8:15'- y el export de Excel la daba como '08:15:00': el mismo momento.
_RX_HORA = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def _huella(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _celda(v):
    """Todo texto, tal como vino. Sin NaN, sin convertir, sin recortar ceros."""
    if v is None:
        return ""
    if isinstance(v, float) and pd.isna(v):
        return ""
    return str(v)


def _canon(v):
    """
    La forma canonica de un valor, solo para la huella.

    Tres cosas se escriben distinto segun quien serialice, y ninguna cambia el
    valor. La fila se guarda tal como vino; esto solo decide si dos filas son la
    misma:

      1. La cola del punto flotante: 246.6001100000002 y 246.60011000000023.
         Comparando el texto crudo salian 844 renglones «cambiados» sin que
         nadie los hubiera tocado.
      2. Los decimales de segundo: Excel escribe 11:09:05.222000 y Apps Script
         11:09:05.222. Las 940 cabeceras del primer cambio de fuente.
      3. Los booleanos: True y TRUE.

    Lo que lleva zona horaria (una Z o un desfase) NO se toca: ahi la diferencia
    de escritura si puede ser diferencia de instante. Y sin punto decimal tampoco,
    asi los codigos conservan sus ceros a la izquierda.
    """
    s = v.strip()
    if not s:
        return s
    if s.lower() in ("true", "false"):
        return s.lower()
    h = _RX_HORA.match(s)
    if h:
        return "%02d:%02d:%02d" % (int(h.group(1)), int(h.group(2)), int(h.group(3) or 0))
    m = _RX_MOMENTO.match(s)
    if m:
        mili = (m.group(3) or "").ljust(3, "0")[:3].rstrip("0")
        return m.group(1) + " " + m.group(2) + ("." + mili if mili else "")
    if "." not in s:
        return s
    try:
        f = float(s)
    except ValueError:
        return s
    return ("%.6f" % f).rstrip("0").rstrip(".")


def leer_export(archivo):
    """Fuente `export`: el .xlsx que alguien baja del WMS."""
    libro = pd.ExcelFile(archivo)
    hojas = {}
    for nombre in libro.sheet_names:
        if nombre in IGNORAR:
            continue
        df = pd.read_excel(archivo, sheet_name=nombre, header=None, dtype=str)
        if df.empty:
            hojas[nombre] = ([], [])
            continue
        cabecera = [_celda(v) for v in df.iloc[0].tolist()]
        filas = [[_celda(v) for v in fila] for fila in df.iloc[1:].values.tolist()]
        hojas[nombre] = (cabecera, filas)
    return hojas, {}


def leer_instantanea(archivo):
    """
    Fuente `instantanea`: el JSON que arma el propio WMS.

    Lo produce `Controller_Exportador.gs` y lo deja en Drive. Es la version fiel:
    las fechas salen con un patron fijo, los numeros con todos sus digitos y los
    codigos con sus ceros, sin pasar por Excel. Trae ademas el total de filas
    por hoja, asi que se puede comprobar que no llego a medias.
    """
    # Sin archivo, o con una carpeta (la que Drive sincroniza): la mas reciente.
    carpeta = Path(archivo) if archivo else (RAIZ / "data" / "input")
    if carpeta.is_dir():
        candidatos = sorted(carpeta.glob("wms_instantanea_*.json*"))
        if not candidatos:
            raise SystemExit("No hay ninguna wms_instantanea_*.json(.gz) en " + str(carpeta))
        archivo = candidatos[-1]
    archivo = Path(archivo)
    abrir = gzip.open if archivo.suffix == ".gz" else open
    with abrir(archivo, "rt", encoding="utf-8") as f:
        datos = json.load(f)
    hojas, totales = {}, {}
    for nombre, d in datos.get("hojas", {}).items():
        if nombre in IGNORAR:            # 24/11/2026: antes solo el export las saltaba; la instantánea las traía y fallaba
            continue
        hojas[nombre] = ([_celda(c) for c in d.get("columnas", [])],
                         [[_celda(v) for v in fila] for fila in d.get("filas", [])])
        totales[nombre] = d.get("total")
    return hojas, {"generado_en_origen": datos.get("generado", ""), "libro": datos.get("libro", ""),
                   "libro_id": datos.get("libro_id", ""),
                   "totales_declarados": totales}


def leer_sheets(_):
    raise NotImplementedError(
        "La fuente `sheets` necesita credenciales de la API de Google. "
        "Mientras tanto: --fuente export o --fuente instantanea")


def leer_webapp(_):
    raise NotImplementedError(
        "La fuente `webapp` necesita que el dominio permita aplicaciones web con acceso "
        "«cualquier persona»; hoy el administrador lo tiene desactivado. "
        "Mientras tanto: --fuente instantanea")


FUENTES = {"export": leer_export, "instantanea": leer_instantanea,
           "sheets": leer_sheets, "webapp": leer_webapp}


def _revisar(hoja, cabecera, filas):
    """Las tres comprobaciones que alimentan R00. Devuelve la lista de reparos."""
    reparos = []
    esperadas = ESQUEMA.get(hoja)
    if esperadas is not None:
        # Una columna que nunca se copia puede venir o no venir: el export la trae
        # y la instantanea ya la dejo fuera en el WMS. Las demas tienen que estar,
        # en su sitio.
        esperadas = [c for c in esperadas
                     if c not in PROHIBIDAS.get(hoja, set()) or c in cabecera]
    if esperadas is None:
        if hoja not in OPCIONALES:
            reparos.append("hoja no declarada en el diccionario")
    elif cabecera[:len(esperadas)] != esperadas:
        faltan = [c for c in esperadas if c not in cabecera]
        sobran = [c for c in cabecera if c and c not in esperadas]
        reparos.append("las columnas no cuadran" +
                       (" · faltan: " + ", ".join(faltan) if faltan else "") +
                       (" · sobran: " + ", ".join(sobran) if sobran else ""))
    anchos = {len(f) for f in filas}
    if len(anchos) > 1:
        reparos.append("filas de distinto ancho: " + ", ".join(str(a) for a in sorted(anchos)))
    if esperadas and not filas:
        reparos.append("la hoja vino vacia")
    return reparos


def _empacar(hoja, cabecera, filas):
    """Cada fila como diccionario de texto, con su numero de fila y su huella."""
    quitar = PROHIBIDAS.get(hoja, set())
    indices = [i for i, c in enumerate(cabecera) if c and c not in quitar]
    salida = []
    for n, fila in enumerate(filas, start=2):
        valores = {cabecera[i]: (fila[i] if i < len(fila) else "") for i in indices}
        if not any(v.strip() for v in valores.values()):
            continue
        salida.append({"fila_hoja": n,
                       "hash_fila": _huella("\u001f".join(_canon(valores[cabecera[i]]) for i in indices)),
                       "valores": valores})
    return salida


def _registro():
    if REGISTRO.exists():
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    return {"extracciones": []}


def extraer(fuente="export", origen=None, etiqueta="", frescura=0):
    inicio = datetime.now()
    if fuente == "export" and origen is None:
        candidatos = sorted((RAIZ / "data" / "input").glob("WMS_export*.xlsx"))
        if not candidatos:
            raise SystemExit("No hay ningun WMS_export*.xlsx en data/input")
        origen = candidatos[-1]
    hojas, meta = FUENTES[fuente](origen)
    declarados = meta.get("totales_declarados") or {}

    extraccion_id = inicio.strftime("%Y%m%dT%H%M%S")
    carpeta = DESTINO / extraccion_id
    carpeta.mkdir(parents=True, exist_ok=True)

    detalle, reparos_todos, huellas = {}, [], []
    for hoja, (cabecera, filas) in sorted(hojas.items()):
        reparos = _revisar(hoja, cabecera, filas)
        # La instantanea declara cuantas filas tenia la hoja: si llegaron menos,
        # vino a medias y R00 no puede dar la semana por completa.
        if declarados.get(hoja) is not None and declarados[hoja] != len(filas):
            reparos.append("llegaron %d filas de las %d que declara el WMS" % (
                len(filas), declarados[hoja]))
        empacadas = _empacar(hoja, cabecera, filas)
        ruta = carpeta / (hoja + ".jsonl.gz")
        with gzip.open(ruta, "wt", encoding="utf-8") as f:
            for r in empacadas:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        huella = _huella("".join(r["hash_fila"] for r in empacadas))
        huellas.append(huella)
        guardadas = len(empacadas[0]["valores"]) if empacadas else \
            len([c for c in cabecera if c and c not in PROHIBIDAS.get(hoja, set())])
        detalle[hoja] = {"filas_leidas": len(filas), "filas_cargadas": len(empacadas),
                         "columnas_origen": len([c for c in cabecera if c]),
                         "columnas_guardadas": guardadas, "huella": huella,
                         "reparos": reparos, "archivo": ruta.name}
        reparos_todos += [hoja + ": " + r for r in reparos]

    faltantes = [h for h in ESQUEMA if h not in hojas]
    if faltantes:
        reparos_todos += ["falta la hoja " + h for h in faltantes]

    # Una instantanea vieja es una instantanea que no llego: el disparador del WMS
    # no corrio, o Drive no la bajo. Corriendo de noche sin nadie mirando, esto es
    # lo unico que distingue «no hay novedad» de «el canal esta roto».
    if frescura and meta.get("generado_en_origen"):
        try:
            nacio = datetime.fromisoformat(meta["generado_en_origen"][:19].replace(" ", "T"))
            horas = (inicio - nacio).total_seconds() / 3600.0
            if horas > frescura:
                reparos_todos.append(
                    "la instantanea es de hace %.0f horas (%s) y el tope son %d" % (
                        horas, meta["generado_en_origen"], frescura))
        except ValueError:
            reparos_todos.append("no se entiende la hora de la instantanea: " +
                                 str(meta["generado_en_origen"]))

    lote = {"extraccion_id": extraccion_id, "fuente": fuente, "origen": str(origen),
            "generado_en_origen": meta.get("generado_en_origen", ""),
            "libro": meta.get("libro", ""), "libro_id": meta.get("libro_id", ""),
            "etiqueta": etiqueta, "inicio_ts": inicio.isoformat(timespec="seconds"),
            "fin_ts": datetime.now().isoformat(timespec="seconds"),
            "estado": "error" if reparos_todos else "ok",
            "reparos": reparos_todos, "huella_lote": _huella("".join(sorted(huellas))),
            "hojas": detalle}
    reg = _registro()
    reg["extracciones"].append(lote)
    REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return lote


def cargar(extraccion_id, hoja):
    """
    Las filas guardadas, con la huella recalculada con la regla de hoy.

    La huella que quedo escrita es la que valia el dia de la extraccion. Si la
    regla cambia -como cambio al descubrir la cola del punto flotante-, dos
    extracciones viejas compararian mal. Los valores crudos estan ahi, asi que
    la huella se rehace al leer y la comparacion siempre es contra la misma vara.
    """
    ruta = DESTINO / extraccion_id / (hoja + ".jsonl.gz")
    if not ruta.exists():
        return {}
    filas = {}
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        for r in map(json.loads, f):
            r["hash_fila"] = _huella("\u001f".join(_canon(v) for v in r["valores"].values()))
            filas[str(r["fila_hoja"])] = r
    return filas


def _por_llave(hoja, filas):
    """Las filas indexadas por su llave natural, o por posicion si no tiene."""
    llave = LLAVES.get(hoja)
    salida, repetidas = {}, {}
    for r in filas:
        if llave:
            # La llave tambien pasa por la forma canonica: si no, una fecha escrita
            # con seis decimales en vez de tres convierte 378 filas en 378
            # desapariciones y 407 nacimientos, que fue lo que paso al estrenar la
            # instantanea.
            k = "|".join(_canon(r["valores"].get(c, "")) for c in llave)
            if not k.replace("|", ""):
                k = "fila:%d" % r["fila_hoja"]
        else:
            k = "fila:%d" % r["fila_hoja"]
        if k in salida:
            repetidas[k] = repetidas.get(k, 1) + 1
            k = "%s#%d" % (k, repetidas[k])
        salida[k] = r
    return salida


def comparar(anterior, actual):
    """Que se agrego, que cambio y que desaparecio del origen entre dos extracciones."""
    reg = {e["extraccion_id"]: e for e in _registro()["extracciones"]}
    hojas = sorted(set(reg[anterior]["hojas"]) | set(reg[actual]["hojas"]))
    salida = {}
    if reg[anterior]["fuente"] != reg[actual]["fuente"]:
        salida["_aviso"] = ("las dos extracciones vienen de fuentes distintas (%s y %s): "
                            "las fechas y los booleanos se escriben distinto en cada camino, "
                            "asi que el cambio de fuente empieza una linea base nueva" % (
                                reg[anterior]["fuente"], reg[actual]["fuente"]))
    for hoja in hojas:
        a = _por_llave(hoja, cargar(anterior, hoja).values())
        b = _por_llave(hoja, cargar(actual, hoja).values())
        nuevas = [k for k in b if k not in a]
        idas = [k for k in a if k not in b]
        cambiadas = [k for k in b if k in a and a[k]["hash_fila"] != b[k]["hash_fila"]]
        salida[hoja] = {"antes": len(a), "ahora": len(b), "nuevas": len(nuevas),
                        "cambiadas": len(cambiadas), "desaparecidas": len(idas),
                        "llave": "+".join(LLAVES.get(hoja, ["posicion"])),
                        "ejemplo_cambiada": sorted(cambiadas)[:3],
                        "ejemplo_desaparecida": sorted(idas)[:3]}
    return salida


def main():
    p = argparse.ArgumentParser(description="Extraccion del WMS hacia la capa stg")
    p.add_argument("--fuente", default="export", choices=sorted(FUENTES))
    p.add_argument("--archivo", default=None,
                   help="ruta del export, de la instantanea, o de la carpeta que Drive sincroniza "
                        "(entonces toma la instantanea mas reciente)")
    p.add_argument("--etiqueta", default="", help="para que fue esta corrida")
    p.add_argument("--frescura-horas", type=int, default=0,
                   help="si la instantanea es mas vieja que esto, R00 bloquea (0 = no mirar)")
    p.add_argument("--comparar", nargs=2, metavar=("ANTERIOR", "ACTUAL"))
    p.add_argument("--listar", action="store_true")
    a = p.parse_args()

    if a.listar:
        for e in _registro()["extracciones"]:
            print("%s  %-7s %-5s %6d filas  %s" % (
                e["extraccion_id"], e["fuente"], e["estado"],
                sum(h["filas_cargadas"] for h in e["hojas"].values()), e["etiqueta"]))
        return
    if a.comparar:
        d_todo = comparar(*a.comparar)
        aviso = d_todo.pop('_aviso', '')
        for hoja, d in d_todo.items():
            print("%-26s antes %6d  ahora %6d  nuevas %5d  cambiadas %5d  desaparecidas %5d" % (
                hoja, d["antes"], d["ahora"], d["nuevas"], d["cambiadas"], d["desaparecidas"]))
        if aviso:
            print("\naviso: " + aviso)
        return

    lote = extraer(a.fuente, Path(a.archivo) if a.archivo else None, a.etiqueta, a.frescura_horas)
    print("extraccion %s  %s  %s" % (lote["extraccion_id"], lote["fuente"], lote["estado"]))
    for hoja, d in sorted(lote["hojas"].items()):
        print("  %-26s %6d filas  %2d columnas  %s" % (
            hoja, d["filas_cargadas"], d["columnas_guardadas"],
            "  ".join(d["reparos"]) if d["reparos"] else ""))
    if lote["reparos"]:
        print("\nR00 bloquearia:")
        for r in lote["reparos"]:
            print("  - " + r)
        # Corriendo sola, la unica forma de avisar es el codigo de salida.
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
