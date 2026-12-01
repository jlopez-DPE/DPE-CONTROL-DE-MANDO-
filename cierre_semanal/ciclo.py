# -*- coding: utf-8 -*-
"""
ciclo.py - Una vuelta completa: cargar, juzgar, avisar.

Es lo que el Programador de tareas de Windows dispara. n8n vive en un servidor
y no puede leer el ERP ni esta base; por eso la vuelta corre en esta PC y n8n
solo reparte el mensaje.

    python ciclo.py              carga + salud (R00) + reglas de la semana en curso + Centro de mando + pulso
    python ciclo.py --dia        carga + salud + reglas de 5 semanas + paquete del bot + reportes en PDF (entrega.py)
    python ciclo.py --corta      la vuelta corta (etapa 6, F5): solo la recepcion del servicio
    python ciclo.py --mostrar    lo mismo, pero el mensaje solo se muestra: no se manda ni se anota

R00: SIN FUENTE FRESCA NO SE JUZGA

    Despues de la carga, salud.py mira la base: cada tabla del ERP leida hace
    menos de 45 minutos, el WMS exportando, la foto del dia. Si el ERP no esta
    fresco, las reglas NO corren: con datos viejos darian por resuelto lo que
    no vieron. El mensaje sale con los casos de la vuelta anterior y lo dice.

LA VUELTA CORTA (etapa 6, F5; plan, seccion 3)

    Cada 10 minutos, para que una bandera alta de recepcion salga en 10 minutos
    y no en 30: carga solo lo que esas reglas cruzan (cargar.py --corta: el
    kardex incremental, las compras del ERP y la recepcion del servicio), la
    R00, las reglas de recepcion (reglas.py --recepcion: R16 a R26 y lo de R04,
    R08 y R12 que juzga las RECs del servicio) y el bot de auditoria. Sin pulso
    y sin PDF. La vuelta completa de cada media hora sigue haciendo todo.

UNA VUELTA A LA VEZ

    Si la vuelta anterior no ha terminado (logs/ciclo.lock con menos de 25
    minutos), esta no arranca: dos cargas encima de la otra se pisan la foto.
    La corta nunca espera. La completa espera hasta tres minutos a una corta
    que este corriendo (dura menos de uno): no se pierde media hora por ella.

LA VUELTA DEL CIERRE ESPERA AL PULSO, Y LA QUE NO ARRANCA LO DEJA DICHO (01/12/2026)

    El 27/11 la vuelta de las 18:10 se perdio sin dejar rastro: un pulso tenia
    el candado, y la que no arranca salia en 0 sin escribir nada. Decision de
    la direccion: la vuelta del cierre (--dia) espera hasta 20 minutos a que
    termine el pulso (o una corta), y toda vuelta que no arranque, tambien un
    pulso, deja su renglon en logs/ciclo_AAAA-MM-DD.log.

UNA VUELTA QUE EMPEZO OTRO DIA NO MANDA NADA (11/11/2026)

    El 10/11 la PC se durmio a media vuelta del cierre (la de las 18:10, que
    arranco a las 22:19) y la vuelta revivio a las 08:50 del dia siguiente:
    iba a mandarle a gerencia un «reporte del dia» con fecha del 11, hecho a
    las 9 de la manana. Ahora, antes de cada paso se mira la fecha: si ya no
    es el dia en que la vuelta empezo, se abandona ahi mismo. No juzga, no
    manda el mensaje, ni el bot, ni los PDF, y no cuenta como vuelta hecha
    (logs/vueltas.json la guarda aparte, en «abandonada»). La proxima vuelta
    lo hace todo de nuevo. Termina en 0: no es una falla que haya que repetir.

LA CARGA TIENE SU TOPE (11/11/2026)

    Cada paso tiene un tope de tiempo, medido con la hora de verdad (cuenta
    tambien lo que la PC paso dormida). El de la carga de la vuelta completa
    es ciclo.carga_tope_min (20 minutos; tarda minuto y medio). Si la carga
    se pasa, se detiene y la vuelta termina ahi, con error (codigo 124): no
    juzga con una carga a medias y no manda nada. Queda en logs/vueltas.json
    como la ultima vuelta, con su codigo; el latido lo lleva y n8n avisa
    «el cierre termino con error».

LA VUELTA DEL CIERRE, SOLO A SU HORA (11/11/2026)

    Una vuelta del cierre (--dia) que arranca antes de entrega.dia_desde
    (18:00) corre como una vuelta normal: es la de las 18:10 de ayer, que se
    perdio y el Programador lanza al encender, o un reintento a deshora. Y
    entrega.py manda cada reporte del dia una sola vez por dia. --forzar
    salta las dos cosas.

EL CENTRO DE MANDO DEL WMS (M1, 25/11/2026)

    Despues de juzgar, mando.py deja centro_mando.json en la carpeta de Drive
    que lee el WMS (solo con mando.publicar = 1; si no, dice «apagado»). Sale
    aunque la R00 haya saltado las reglas: lleva la hora de la ultima revision
    buena y el WMS avisa si es vieja. Si no se puede escribir, la vuelta sigue
    (el mensaje sale igual) pero termina con error: queda en logs/vueltas.json
    y el latido lo lleva. La vuelta corta no publica.

SI ALGO FALLA, EL MENSAJE SALE Y LO DICE

    Una fuente caida no calla el pulso: sale con lo que la base tiene y con un
    renglon «OJO» que dice que paso. Lo peor que puede hacer un pulso es llegar
    puntual y tranquilo con datos de hace tres horas sin decirlo.

LO QUE DEJA

    logs/ciclo_AAAA-MM-DD.log   la salida de cada paso (no se versiona: trae
                                nombres de productos)
    logs/vueltas.json           cuando termino la ultima vuelta completa y la
                                ultima corta, y con que codigo. Lo lee el
                                latido (vigilante_salud.py): si el cierre deja
                                de correr, n8n avisa.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LOGS = AQUI / "logs"
CANDADO = LOGS / "ciclo.lock"
CANDADO_MIN = 25
VUELTAS = LOGS / "vueltas.json"
ESPERA_A_LA_CORTA = 180      # segundos que la vuelta completa espera a una corta que esta corriendo
ESPERA_AL_PULSO = 20 * 60    # segundos que la vuelta del cierre (--dia) espera a un pulso o a una corta que esten corriendo
ESPERA = {"carga": 15 * 60, "salud": 2 * 60, "reglas": 20 * 60, "mando": 2 * 60, "mensaje": 3 * 60, "bot": 5 * 60, "pdf": 10 * 60}   # hasta cuatro PDF (dia, operativo, semana, mes), cada uno con hasta 90 s de n8n
ESPERA_CORTA = {"carga": 5 * 60, "salud": 2 * 60, "reglas": 5 * 60, "bot": 3 * 60}
# El Programador de tareas lanza esto con pythonw.exe, que no abre ventana. Los
# pasos corren con python.exe (tienen salida que capturar) y sin ventana propia.
PYTHON = str(Path(sys.executable).with_name("python.exe")) if Path(sys.executable).name.lower() == "pythonw.exe" else sys.executable
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


NO_TERMINO = 124        # el codigo de un paso que paso su tope de tiempo


def _correr(nombre, args, log, esperas=ESPERA, reloj=time.time, cada=5):
    """
    Corre un paso y deja su salida en el log. Devuelve (codigo, salida). Si pasa su tope (esperas[nombre], en segundos), se
    mata y devuelve NO_TERMINO (124).

    El tope se mide con la hora de verdad (11/11/2026). Antes lo media subprocess.run, cuyo reloj no avanza mientras la PC
    duerme: el 10/11 la carga se congelo a las 22:19 con la PC dormida y «termino por tiempo» a las 08:52 del dia siguiente,
    37,945 segundos despues. Ahora se mira la hora cada `cada` segundos: al despertar, el paso que ya paso su tope muere ahi.
    """
    t0 = reloj()
    entorno = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONWARNINGS="ignore")
    p = subprocess.Popen([PYTHON] + args, cwd=str(AQUI), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", env=entorno, stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    while True:
        try:
            out, err = p.communicate(timeout=max(0.2, min(cada, esperas[nombre])))
            codigo, salida = p.returncode, (out or "") + (err or "")
            break
        except subprocess.TimeoutExpired:
            if reloj() - t0 >= esperas[nombre]:
                p.kill()
                try:
                    out, err = p.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    out, err = "", ""
                codigo = NO_TERMINO
                salida = "%s%s\nNO TERMINO en %d min (su tope): se detuvo" % (out or "", err or "", esperas[nombre] // 60)
                break
    log.write("\n--- %s · %s · codigo %d · %.0f s ---\n%s\n" % (nombre, " ".join(args), codigo, reloj() - t0, salida))
    log.flush()
    print("  %-8s codigo %d · %.0f s" % (nombre, codigo, reloj() - t0))
    return codigo, salida


def avisos(carga, reglas, salud=None):
    """
    El renglon «OJO» del mensaje, o None si la vuelta salio limpia. Funcion pura.

    carga y reglas son (codigo, salida) de su paso; `reglas` es None si R00 las
    salto. salud es (codigo, salida) de salud.py: sus lineas empiezan por
    BLOQUEA, AVISA u OK.
    """
    partes = []
    cod, salida = carga
    if cod:
        fallaron = [l.split(":", 1)[1].strip() for l in salida.splitlines() if l.startswith("PASOS QUE FALLARON:")]
        partes.append("la carga falló en: " + fallaron[-1] if fallaron else "la carga no terminó (código %d)" % cod)
    if salud is not None:
        lineas = [l.strip() for l in salud[1].splitlines()]
        bloquea = [l.split(":", 1)[1].strip() for l in lineas if l.startswith("BLOQUEA ") and ":" in l]
        avisa = [l.split(":", 1)[1].strip() for l in lineas if l.startswith("AVISA ") and ":" in l]
        if bloquea:
            partes.append("; ".join(bloquea) + ". No se juzgó: los casos son los de la vuelta anterior")
        elif salud[0] not in (0, 2):
            partes.append("la revisión de las fuentes (R00) no corrió")
        partes += avisa
    if reglas is not None and reglas[0]:
        partes.append("las reglas no corrieron: los hallazgos son de la vuelta anterior")
    return ". ".join(partes)[:300] if partes else None


def puede_arrancar(corta, candado=None, espera=ESPERA_A_LA_CORTA, pausa=5, reloj=time.time, dormir=time.sleep, dia=False,
                   espera_dia=ESPERA_AL_PULSO):
    """
    (True, None) si no hay otra vuelta corriendo; (False, lo que dice el candado) si la hay y esta no arranca. La corta nunca
    espera. La completa espera hasta `espera` segundos a que termine una corta. La del cierre (`dia`) espera hasta
    `espera_dia` segundos a que termine un pulso o una corta (decision de la direccion del 01/12/2026); a otra vuelta del
    cierre no la espera. Un candado de mas de CANDADO_MIN minutos es de una vuelta que murio: no cuenta.
    """
    candado = candado or CANDADO
    empezo = reloj()
    while True:
        try:
            vivo = reloj() - candado.stat().st_mtime < CANDADO_MIN * 60
            texto = candado.read_text(encoding="utf-8").strip()
        except OSError:
            return True, None       # no hay candado (o se fue mientras se miraba)
        if not vivo:
            return True, None
        if corta:
            return False, texto
        de_corta = texto.endswith(" corta")
        if dia and (de_corta or texto.endswith(" pulso")):
            tope = espera_dia
        elif de_corta:
            tope = espera
        else:
            return False, texto
        if reloj() - empezo >= tope:
            return False, texto
        dormir(pausa)


def no_arranco(a, quien, espero=0, ahora=None, carpeta=None):
    """
    Una vuelta que no arranca porque otra sigue corriendo deja su renglon en el registro del dia (decision de la direccion del
    01/12/2026: «toda vuelta que no arranque deje su renglon en el registro (tambien un pulso)»). El 27/11 la vuelta de las
    18:10 se perdio asi, sin dejar nada. Devuelve el renglon. Si el registro no se puede escribir, la vuelta termina igual.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    titulo = "vuelta corta" if a.corta else ("reporte del dia" if a.dia else "pulso")
    texto = "%s · %s NO ARRANCO: otra vuelta sigue corriendo (%s)%s" % (
        ahora.isoformat(sep=" "), titulo, quien, (" · la espero %d min %02d s" % divmod(int(espero), 60)) if espero >= 1 else "")
    try:
        with open((carpeta or LOGS) / ("ciclo_%s.log" % ahora.date().isoformat()), "a", encoding="utf-8") as log:
            log.write("\n===== %s =====\n" % texto)
    except OSError:
        pass
    return texto


class Vencida(Exception):
    """La vuelta empezo otro dia: se abandona antes del paso que dice el mensaje."""


def hoy():
    """La fecha de ahora. Aparte, para que el banco pueda cambiar de dia a media vuelta."""
    return dt.date.today()


def vencida(inicio, fecha=None):
    """¿La vuelta empezo otro dia? (la PC se durmio a media vuelta y revivio al dia siguiente)"""
    return (fecha or hoy()) != inicio.date()


def _vigente(inicio, antes_de):
    if inicio is not None and vencida(inicio):
        raise Vencida(antes_de)


class Atascada(Exception):
    """Un paso que no puede seguir (la carga paso su tope): la vuelta termina ahi, con error."""


def _parametro(clave):
    """
    El valor vigente de un parametro de ctl.parametro, o None si la base no contesta o no lo tiene. Es lo unico de ciclo.py que
    toca la base, y no puede tumbar la vuelta: quien lo pide trae su valor de respaldo.
    """
    try:
        import base as B
        with B.conexion() as con:
            f = con.cursor().execute("""SELECT TOP 1 valor FROM ctl.parametro WHERE clave = ? AND vigente_hasta IS NULL
                                        ORDER BY vigente_desde DESC""", clave).fetchone()
        return None if not f or f[0] is None else str(f[0]).strip()
    except Exception:       # noqa: BLE001  (sin base: decide el valor de respaldo)
        return None


def hora_del_cierre():
    """entrega.dia_desde (HH:MM): antes de esa hora no hay vuelta del cierre. Sin base o mal escrito, 18:00."""
    try:
        h, m = str(_parametro("entrega.dia_desde")).split(":")
        return dt.time(int(h), int(m))
    except (ValueError, TypeError):
        return dt.time(18, 0)


TOPE_CARGA_MIN = 20


def tope_de_la_carga():
    """
    ciclo.carga_tope_min (minutos; 20): lo mas que puede tardar la carga de la vuelta completa (hoy tarda minuto y medio). Si se
    pasa, la vuelta termina con error y lo dice, en vez de quedar congelada. Sin base, mal escrito o menor que 2, 20. En segundos.
    """
    try:
        minutos = float(_parametro("ciclo.carga_tope_min"))
        return int(minutos * 60) if minutos >= 2 else TOPE_CARGA_MIN * 60
    except (ValueError, TypeError):
        return TOPE_CARGA_MIN * 60


def atascada(tipo, inicio, paso, pasos, ruta=None, ahora=None):
    """
    Lo que se dice (y se anota en logs/vueltas.json) de una vuelta que termino con error porque un paso paso su tope. Queda
    como la ultima vuelta de su clase, con codigo NO_TERMINO: el latido lo lleva y n8n avisa «el cierre termino con error».
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    anotar_vuelta(tipo, inicio, ahora, NO_TERMINO, pasos, ruta)
    return ("%s pasó su tope de tiempo y se detuvo: la vuelta que empezó a las %s termina aquí, con error (código %d). No juzga ni manda nada; "
            "la próxima vuelta lo hace todo de nuevo" % (paso, inicio.strftime("%H:%M"), NO_TERMINO))


def tipo_de_vuelta(a, ahora, desde):
    """
    (tipo, fuera_de_hora). tipo: corta, dia o pulso. Una vuelta del cierre (--dia) que arranca antes de `desde` corre como
    una vuelta normal (11/11/2026): es la de las 18:10 de ayer, que se perdio y el Programador lanza al encender, o un
    reintento a deshora. Sin el mensaje del cierre, sin los informes del bot y sin PDF. --forzar la deja ser del cierre, y
    --mostrar tambien (no manda nada). Funcion pura.
    """
    if a.corta:
        return "corta", False
    if a.dia and not (getattr(a, "forzar", False) or a.mostrar) and ahora.time() < desde:
        return "pulso", True
    return ("dia" if a.dia else "pulso"), False


def abandonar(tipo, inicio, antes_de, ruta=None, ahora=None):
    """
    Lo que se dice (y se anota en logs/vueltas.json, en «abandonada») de una vuelta que empezo otro dia. No toca «completa»
    ni «corta»: una vuelta abandonada no es una vuelta hecha, y el latido sigue contando desde la ultima que si termino.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    anotar_vuelta(tipo, inicio, ahora, 0, {"antes_de": antes_de}, ruta, clave="abandonada")
    return ("la vuelta empezó el %s a las %s y ya es %s a las %s: se abandona antes de %s y no manda nada. La próxima vuelta lo hace todo de nuevo"
            % (inicio.strftime("%d/%m"), inicio.strftime("%H:%M"), ahora.strftime("%d/%m"), ahora.strftime("%H:%M"), antes_de))


def anotar_vuelta(tipo, inicio, fin, codigo, pasos, ruta=None, clave=None):
    """
    logs/vueltas.json: {"completa": {...}, "corta": {...}}, cada una con tipo (pulso, dia o corta), inicio, fin, codigo y el
    codigo de cada paso. Lo lee vigilante_salud.py para el latido. Se escribe entero y se cambia de un golpe: quien lo lee
    nunca ve medio archivo. Si no se puede escribir, la vuelta no falla por eso. `clave`: donde va («abandonada» para la
    vuelta que empezo otro dia); sin ella, segun el tipo.
    """
    ruta = ruta or VUELTAS
    try:
        try:
            actual = json.loads(ruta.read_text(encoding="utf-8"))
            if not isinstance(actual, dict):
                actual = {}
        except (OSError, ValueError):
            actual = {}
        actual[clave or ("corta" if tipo == "corta" else "completa")] = {
            "tipo": tipo, "inicio": inicio.isoformat(sep=" "), "fin": fin.isoformat(sep=" "), "codigo": int(codigo or 0), "pasos": pasos}
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_text(json.dumps(actual, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(str(tmp), str(ruta))
        return True
    except OSError:
        return False


def vuelta_corta(a, log, inicio=None):
    """La vuelta corta: (codigo, {paso: codigo}). Sin pulso y sin PDF. `inicio`: cuando empezo (si ya es otro dia, Vencida)."""
    pasos = {}
    carga = _correr("carga", ["cargar.py", "--corta"], log, ESPERA_CORTA)
    _vigente(inicio, "revisar las fuentes y juzgar")
    if carga[0] == NO_TERMINO:
        raise Atascada("La carga", {"carga": NO_TERMINO})
    salud = _correr("salud", ["salud.py"], log, ESPERA_CORTA)
    pasos["carga"], pasos["salud"] = carga[0], salud[0]
    cod = 0
    if salud[0] != 2:       # R00: sin fuente fresca no se juzga
        reglas = _correr("reglas", ["reglas.py", "--recepcion"], log, ESPERA_CORTA)
        pasos["reglas"] = reglas[0]
        cod = reglas[0]
    _vigente(inicio, "el bot de auditoría")
    cod_bot, salida_bot = _correr("bot", ["bot_auditoria.py"] + (["--seco"] if a.mostrar else []), log, ESPERA_CORTA)
    pasos["bot"] = cod_bot
    if a.mostrar:
        print("\n" + salida_bot)
    return cod or cod_bot, pasos


def vuelta_completa(a, log, inicio=None, tope_carga=None):
    """
    La vuelta de cada media hora (o la del cierre, con --dia): (codigo, {paso: codigo}). `inicio`: cuando empezo. Antes de
    cada paso se mira la fecha: si ya es otro dia, la vuelta se abandona (Vencida) sin juzgar ni mandar nada. `tope_carga`:
    los segundos que puede tardar la carga (ciclo.carga_tope_min); si se pasa, la vuelta termina con error (Atascada).
    """
    pasos = {}
    carga = _correr("carga", ["cargar.py", "--diario"], log, dict(ESPERA, carga=tope_carga or ESPERA["carga"]))
    _vigente(inicio, "revisar las fuentes y juzgar")
    if carga[0] == NO_TERMINO:
        raise Atascada("La carga", {"carga": NO_TERMINO})
    # R00: si una fuente no esta fresca y entera, no se juzga con ella.
    salud = _correr("salud", ["salud.py"], log)
    # La vuelta del cierre mira cinco semanas y, al final, revalora todo lo abierto (direccion, 30/11/2026).
    reglas = None if salud[0] == 2 else _correr("reglas", ["reglas.py", "--semanas"] + (["5", "--revalorar"] if a.dia else ["1"]), log)
    pasos["carga"], pasos["salud"] = carga[0], salud[0]
    if reglas is not None:
        pasos["reglas"] = reglas[0]
    ojo = avisos(carga, reglas, salud)
    args = ["pulso.py"] + (["--dia"] if a.dia else []) + (["--mostrar"] if a.mostrar else []) + (["--aviso", ojo] if ojo else [])
    _vigente(inicio, "el mensaje")
    # Centro de mando (M1, 25/11/2026): lo que el WMS enseña. Despues de juzgar y antes del mensaje, para que no espere a n8n.
    # Si falla, la vuelta sigue y termina con error (el latido lo lleva). Con --mostrar no escribe.
    cod_mando, salida_mando = _correr("mando", ["mando.py"] + (["--mostrar"] if a.mostrar else []), log)
    pasos["mando"] = cod_mando
    cod, salida = _correr("mensaje", args, log)
    pasos["mensaje"] = cod
    cod = cod or cod_mando
    if a.mostrar:
        print("\n" + salida_mando)
        print("\n" + salida)
    # Etapa 6, F3: el bot de auditoria (apagado, auditoria.bot_activo = 0: solo dice lo que haria). F4: en la vuelta
    # del cierre salen ademas los informes del cierre diario (--dia).
    _vigente(inicio, "el bot de auditoría")
    cod_bot, salida_bot = _correr("bot", ["bot_auditoria.py"] + (["--dia"] if a.dia else []) + (["--seco"] if a.mostrar else []), log)
    pasos["bot"] = cod_bot
    if a.mostrar:
        print("\n" + salida_bot)
    cod = cod or cod_bot
    # Al final del dia, los reportes en PDF (el del dia y, si la semana cerro, el de direccion).
    if a.dia:
        _vigente(inicio, "los reportes en PDF")
        cod_pdf, salida_pdf = _correr("pdf", ["entrega.py"] + (["--mostrar"] if a.mostrar else []) + (["--forzar-dia"] if getattr(a, "forzar", False) else []), log)
        pasos["pdf"] = cod_pdf
        if a.mostrar:
            print("\n" + salida_pdf)
        cod = cod or cod_pdf
    return cod, pasos


def grupos_de_la_vuelta(corta, mostrar, bot_activo, mando_activo=False):
    """
    Lo que esta vuelta necesita del .env (los grupos de configuracion.py). El ERP y la clave de recepcion, siempre; el flujo
    de n8n del cierre, si va a mandar (la corta no manda por ahi); el del bot de auditoria, solo si esta prendido; la carpeta
    del Centro de mando, solo si se publica (mando.publicar = 1) y en la vuelta completa. Funcion pura.
    """
    grupos = ["erp", "recepcion"]
    if not mostrar:
        if not corta:
            grupos.append("avisos")
        if bot_activo:
            grupos.append("auditoria")
        if mando_activo and not corta:
            grupos.append("mando")
    return grupos


def sin_configuracion(a, ahora=None, ruta=None, exigir=None):
    """
    None si la vuelta tiene lo que necesita. Si falta python-dotenv, el .env o una variable obligatoria (11/11/2026), la
    vuelta NO ARRANCA: lo dice (la salida de errores y logs/ciclo_<dia>.log), queda anotada en logs/vueltas.json como la
    ultima de su clase con el codigo 78 (el latido lo lleva y n8n avisa «el cierre termino con error») y devuelve 78.
    `exigir` es para el banco.
    """
    import configuracion as CFG
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    try:
        if exigir is not None:
            exigir()
        else:
            CFG.cargar_env(programa="la vuelta del cierre")
            CFG.exigir(*grupos_de_la_vuelta(a.corta, a.mostrar, _parametro("auditoria.bot_activo") == "1", _parametro("mando.publicar") == "1"),
                       programa="la vuelta del cierre")
        return None
    except CFG.FaltaConfiguracion as e:
        tipo = "corta" if a.corta else ("dia" if a.dia else "pulso")
        try:
            with open(LOGS / ("ciclo_%s.log" % ahora.date().isoformat()), "a", encoding="utf-8") as log:
                log.write("\n===== %s · la vuelta no arranca =====\n%s\n" % (ahora.isoformat(sep=" "), e.texto))
        except OSError:
            pass
        if not a.mostrar:
            anotar_vuelta(tipo, ahora, ahora, CFG.CODIGO, {"configuracion": CFG.CODIGO}, ruta)
        return CFG.CODIGO


def main():
    p = argparse.ArgumentParser(description="Una vuelta: cargar, juzgar, avisar")
    p.add_argument("--dia", action="store_true", help="el reporte del fin del dia en vez del pulso")
    p.add_argument("--corta", action="store_true", help="la vuelta corta: solo la recepcion del servicio (cada 10 minutos)")
    p.add_argument("--mostrar", action="store_true", help="el mensaje solo se muestra")
    p.add_argument("--forzar", action="store_true",
                   help="con --dia: la vuelta del cierre aunque todavia no sea su hora (entrega.dia_desde), y los reportes del dia aunque ya hayan salido hoy")
    a = p.parse_args()
    if sys.stdout is None:      # pythonw.exe: no hay consola a donde escribir
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    sys.stdout.reconfigure(errors="replace")
    LOGS.mkdir(exist_ok=True)
    falta = sin_configuracion(a)
    if falta is not None:
        return falta
    llego = time.time()
    libre, quien = puede_arrancar(a.corta, dia=a.dia)
    espero = time.time() - llego
    if not libre:
        print(no_arranco(a, quien, espero))
        return 0
    ahora = dt.datetime.now().replace(microsecond=0)
    desde = hora_del_cierre() if a.dia else dt.time(0, 0)
    tipo, fuera_de_hora = tipo_de_vuelta(a, ahora, desde)
    if fuera_de_hora:
        a.dia = False       # corre como una vuelta normal: sin el mensaje del cierre, sin los informes del bot y sin PDF
    CANDADO.write_text("%s %s" % (ahora.isoformat(sep=" "), tipo), encoding="utf-8")
    try:
        with open(LOGS / ("ciclo_%s.log" % ahora.date().isoformat()), "a", encoding="utf-8") as log:
            titulo = {"corta": "vuelta corta", "dia": "reporte del dia", "pulso": "pulso"}[tipo]
            log.write("\n===== %s · %s =====\n" % (ahora.isoformat(sep=" "), titulo))
            if espero >= 5:
                log.write("--- espero %d min %02d s a que terminara la vuelta anterior ---\n" % divmod(int(espero), 60))
            print("%s · %s" % (ahora.strftime("%H:%M"), {"corta": "vuelta corta", "dia": "reporte del día", "pulso": "pulso"}[tipo]))
            if fuera_de_hora:
                nota = ("la vuelta del cierre arrancó a las %s, antes de las %s: corre como una vuelta normal y los reportes del día salen a su hora "
                        "(--forzar la deja ser la del cierre)" % (ahora.strftime("%H:%M"), desde.strftime("%H:%M")))
                log.write("--- vuelta del cierre fuera de hora · %s ---\n" % nota)
                print("  " + nota)
            try:
                cod, pasos = vuelta_corta(a, log, ahora) if a.corta else vuelta_completa(a, log, ahora, tope_de_la_carga())
            except Vencida as e:
                # Empezo otro dia (la PC se durmio a media vuelta): no juzga ni manda nada, y no es una falla que repetir.
                texto = abandonar(tipo, ahora, str(e))
                log.write("\n--- vuelta abandonada · %s ---\n" % texto)
                print("  " + texto)
                return 0
            except Atascada as e:
                # La carga paso su tope: la vuelta termina con error y lo dice (el registro, el latido y n8n).
                texto = atascada(tipo, ahora, e.args[0], e.args[1])
                log.write("\n--- vuelta terminada con error · %s ---\n" % texto)
                print("  " + texto)
                return NO_TERMINO
            if not a.mostrar:
                anotar_vuelta(tipo, ahora, dt.datetime.now().replace(microsecond=0), cod, pasos)
            return cod
    finally:
        try:
            CANDADO.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
