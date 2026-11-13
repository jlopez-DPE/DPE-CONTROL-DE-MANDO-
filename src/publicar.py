# -*- coding: utf-8 -*-
"""
publicar.py - Lleva el resultado de una investigacion a la hoja del tablero.

El motor corre local porque no puede ser de otra forma: Apps Script no alcanza
un SQL Server on-premise y ademas corta a los seis minutos. Pero el resultado
tiene que verlo la gerencia, y la gerencia ya vive en Google Sheets porque el
WMS esta ahi.

POR QUE UNA WEB APP Y NO UNA CUENTA DE SERVICIO

    Con cuenta de servicio hay que guardar un JSON de credenciales de Google
    en la misma maquina que ya guarda las del SIC: dos secretos que custodiar,
    y uno de ellos emitido por una cuenta que el analista no controla.

    Con una Web App de Apps Script solo hace falta una URL y un token
    compartido. El Apps Script ademas valida el formato antes de escribir, que
    es una capa de defensa gratis: si el motor manda basura, la hoja no se
    corrompe.

FUNCIONA SIN GOOGLE

    a_csv() escribe exactamente las mismas filas a disco. Sirve para trabajar
    hoy, para revisar que se va a enviar antes de enviarlo, y para que el
    sistema no dependa de que alguien termine de configurar nada.

LO QUE SE ENVIA ES EL RESULTADO VERIFICADO, NO EL CRUDO

    A la hoja va lo que sobrevivio: causa, confianza verificada, veredicto y
    razonamiento. No se envian las hipotesis descartadas ni las senales sin
    procesar. Un tablero que muestra todo lo que el motor considero es un
    tablero que nadie lee.
"""
import csv
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

TIEMPO_ESPERA = 60

COLUMNAS_HALLAZGOS = [
    "conteo", "generado", "familia", "articulo", "producto", "unidad",
    "diferencia", "valor", "causa", "confianza", "veredicto",
    "pruebas_falladas", "razonamiento", "contra",
]
COLUMNAS_INDICADORES = ["conteo", "generado", "indicador", "valor", "detalle"]


def _fila_hallazgo(v, meta, datos_por_art):
    d = datos_por_art.get(v["articulo"], {})
    return {
        "conteo": meta["conteo"],
        "generado": meta["generado"],
        "familia": d.get("familia", ""),
        "articulo": v["articulo"],
        "producto": v.get("nombre", ""),
        "unidad": d.get("unidad", ""),
        "diferencia": round(float(v.get("diferencia") or 0), 3),
        "valor": round(float(d.get("impacto") or 0), 2),
        "causa": v["causa"],
        "confianza": v["confianza_verificada"],
        "veredicto": v["veredicto"],
        "pruebas_falladas": ", ".join(v.get("fallas", [])),
        "razonamiento": (v.get("razonamiento") or "")[:900],
        "contra": (v.get("contra") or "")[:600],
    }


def indicadores(resumen, datos, meta, abiertas=None):
    """
    Los numeros que la gerencia mira, no los que el motor calcula.

    Son cinco y salen de lo que esta investigacion demostro que importa: cuanto
    se explica, cuanto no, y donde esta el riesgo de control. El valor de los
    documentos que existen y no contabilizaron va aqui porque hoy son
    RD$ 4.7 millones que nadie mira.
    """
    todos = [v for _, vs, _ in resumen for v in vs]
    conf = [v for v in todos if v["veredicto"] == "CONFIRMADA"]
    val = {a: float(r.get("impacto") or 0) for a, r in datos.items()}
    filas = [
        ("Referencias con diferencia material", len(todos), ""),
        ("Hallazgos con causa verificada", len(conf),
         ", ".join(v.get("nombre", v["articulo"]) for v in conf) or "ninguno"),
        ("Valor neto de la diferencia", round(sum(val.values()), 2), "RD$"),
        ("Valor con causa verificada",
         round(sum(val.get(v["articulo"], 0) for v in conf), 2), "RD$"),
        ("Familias en investigación",
         sum(1 for _, _, est in resumen if est == "EN INVESTIGACIÓN"),
         " · ".join(f"{t}: {e}" for t, _, e in resumen)),
    ]
    if abiertas is not None and len(abiertas):
        filas.append(("Documentos que existen y no contabilizaron",
                      round(float(abiertas.CostoTotal.sum()), 2),
                      f"{len(abiertas)} documentos · RD$"))
    return [{"conteo": meta["conteo"], "generado": meta["generado"],
             "indicador": n, "valor": v, "detalle": d} for n, v, d in filas]


def construir(resumen, datos, meta, abiertas=None):
    """Arma el paquete completo que se envia o se escribe a disco."""
    por_art = {a: r for a, r in datos.items()}
    hallazgos = [_fila_hallazgo(v, meta, por_art)
                 for _, vs, _ in resumen for v in vs]
    return {"meta": meta,
            "hallazgos": hallazgos,
            "indicadores": indicadores(resumen, datos, meta, abiertas)}


def a_csv(paquete, carpeta="data/salida"):
    """
    Escribe las mismas filas a disco. Es el modo que funciona hoy.

    Sirve tambien para revisar que se va a enviar antes de enviarlo: la hoja
    del tablero la ve la gerencia, y ahi no se corrige un error de un vistazo.
    """
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    escritos = []
    for nombre, cols in (("hallazgos", COLUMNAS_HALLAZGOS),
                         ("indicadores", COLUMNAS_INDICADORES)):
        ruta = carpeta / f"{nombre}_{paquete['meta']['conteo']}.csv"
        with io_abrir(ruta) as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(paquete[nombre])
        escritos.append(ruta)
    return escritos


def io_abrir(ruta):
    return open(ruta, "w", newline="", encoding="utf-8-sig")


def enviar(paquete, url, token, tiempo_espera=TIEMPO_ESPERA):
    """
    Manda el paquete a la Web App de Apps Script.

    Devuelve lo que responda el script. Si la respuesta no es un JSON con
    ok=True, se levanta: una publicacion que fallo a medias y no avisa deja el
    tablero mostrando cifras de otro conteo.
    """
    cuerpo = json.dumps({"token": token, **paquete}, ensure_ascii=False)
    req = urllib.request.Request(
        url, data=cuerpo.encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=tiempo_espera) as r:
            crudo = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"La Web App respondio {e.code}: {e.read()[:300]}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo llegar a la Web App: {e.reason}")
    try:
        resp = json.loads(crudo)
    except json.JSONDecodeError:
        # Apps Script devuelve HTML cuando la implementacion no es publica o
        # cuando pide iniciar sesion: el error real esta en ese HTML, no aqui.
        raise RuntimeError(
            "La Web App no devolvio JSON. Suele ser que la implementacion no "
            f"esta publicada con acceso «cualquier persona». Respuesta: {crudo[:300]}")
    if not resp.get("ok"):
        raise RuntimeError(f"La Web App rechazo el envio: {resp}")
    return resp


def publicar(resumen, datos, conteo_id, url=None, token=None, carpeta="data/salida",
             abiertas=None):
    """
    Construye, escribe a disco y, si hay URL, envia. Devuelve (paquete, envio).

    Siempre escribe a disco, incluso cuando el envio funciona: si manana la
    hoja se edita a mano, el CSV es lo que dice que se publico.
    """
    meta = {"conteo": conteo_id,
            "generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "origen": "motor local"}
    paquete = construir(resumen, datos, meta, abiertas)
    archivos = a_csv(paquete, carpeta)
    envio = None
    if url and token:
        envio = enviar(paquete, url, token)
    return paquete, archivos, envio
