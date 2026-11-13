# -*- coding: utf-8 -*-
"""
puente.py - Transporte DRIVE del servicio de turnos. SOLO PARA PRUEBAS.

Google no puede llegar a esta PC, así que el WMS de pruebas no puede pedir los
turnos por HTTP. El puente los lleva por una carpeta que Drive para escritorio
sincroniza (TURNOS_PUENTE_DIR). El WMS la lee con el MISMO código de
recogida: solo cambia el transporte (TURNOS_TRANSPORTE = DRIVE en el clon).

    TURNOS_PUENTE_DIR/
        pendientes/<id>.json            el turno, con la forma de la API            (puente)
        fotos/<id>_<foto_id>.<ext>      sus fotos                                   (puente)
        confirmados/<id>.json           {"wms_id": ..., "fotos_pendientes": [...]}  (WMS)
        hecho/<id>.json                 confirmaciones ya pasadas al servicio       (puente)
      corte 1.1 (15/10/2026):
        eventos/<uuid>.json             un evento del WMS: llamado, espera, atendido, rechazado, cancelado, salida (WMS)
        estado/cola.json                el estado de toda la cola, cada vuelta del WMS       (WMS)
        estado/avisos.json              los avisos de parámetros, para la cola del WMS       (puente)
        estado/cursor.json              hasta qué cambio exportó el puente                    (puente)
        cambios/<seq>.json              lo que nació en el servicio: salida por QR, «me voy» (puente; el WMS lo aplica y lo tira)
        proveedores/<almacen>.json      los proveedores con OC abierta del almacén            (WMS)
      corte 2 (19/10/2026):
        usuarios/usuarios.json          WMS_Usuarios sin contraseña                             (WMS)
        copias/<seq>.json               lo que el servicio copia al WMS: rec.crear, turno.estado, rec.fotos… (puente)
        estado/copias.json              {"aplicadas": [seq, …]}: el acuse del WMS; el puente retira esos archivos (WMS)
        estado/cola.json                trae además recs_abiertas: las REC manuales abiertas por almacén (WMS)

En cada vuelta:
  1. Exporta los turnos 'nuevo' que todavía no están en pendientes/.
  2. Por cada confirmados/<id>.json, confirma al servicio con ese wms_id, borra
     el pendiente y las fotos que el WMS ya tiene, y mueve la confirmación a
     hecho/. Si el WMS dejó fotos pendientes (las baja por partes), esas fotos
     se quedan y la confirmación también, hasta que el WMS la reescriba sin pendientes.
  3. Aplica los eventos, el estado de la cola y los proveedores que dejó el WMS.
  4. Exporta los cambios del servicio y los avisos.

En producción el puente no se usa: el WMS sale con error si TURNOS_TRANSPORTE
es DRIVE y el libro no es el del clon.

    turnos\\.venv\\Scripts\\python turnos\\puente.py           cada TURNOS_PUENTE_SEGUNDOS
    turnos\\.venv\\Scripts\\python turnos\\puente.py --una-vez
"""
import argparse
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from almacen import EXT, Almacen       # noqa: E402
from config import Config, exigir      # noqa: E402
from instancia import una_sola         # noqa: E402
from parametros import Parametros      # noqa: E402
from viajes import asegurar_enlaces    # noqa: E402

SUBCARPETAS = ("pendientes", "fotos", "confirmados", "hecho", "eventos", "estado", "cambios", "proveedores", "usuarios", "copias", "decisiones")


def _json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


class Puente:
    def __init__(self, almacen, carpeta, parametros=None, atencion=None, recepcion=None, base_url="", resolucion=None, identidad=None):
        self.alm = almacen
        self.base_url = base_url        # corte 3: para los enlaces de las OC (estado/avisos.json)
        self.res = resolucion           # C5: las decisiones del módulo Diferencias del WMS (decisiones/<clave>.json)
        self.ids = identidad
        self._decisiones = {}           # clave: resultado, las últimas 100, para estado/avisos.json
        self.par = parametros
        self.at = atencion              # corte 2: cierra los avisos por los eventos del WMS y recibe sus REC manuales
        self.rec = recepcion            # corte 2: las copias hacia el WMS
        self.dir = Path(carpeta)
        self._parciales = {}        # id: tupla de fotos pendientes ya pasadas al servicio
        self._vistos = {}           # ruta: mtime de lo último aplicado (estado, proveedores)
        self._avisos = None
        for sub in SUBCARPETAS:
            (self.dir / sub).mkdir(parents=True, exist_ok=True)

    # ── turnos nuevos y confirmaciones ──────────────────────────────────────
    def exportar(self):
        """Deja en pendientes/ los turnos nuevos que falten. Devuelve cuántos exportó."""
        n = 0
        turnos, _ = self.alm.listar("nuevo", None, 100)
        for t in turnos:
            destino = self.dir / "pendientes" / ("%s.json" % t["id"])
            if destino.exists() or (self.dir / "hecho" / ("%s.json" % t["id"])).exists():
                continue
            for f in t["fotos"]:
                datos = self.alm.foto(t["id"], f["id"])
                if not datos:
                    continue
                ruta = self.dir / "fotos" / ("%s_%s.%s" % (t["id"], f["id"], EXT.get(f["tipo"], "img")))
                ruta.write_bytes(datos[1])
            # El JSON va al final: si existe, sus fotos ya están escritas.
            tmp = destino.with_suffix(".tmp")
            tmp.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
            tmp.replace(destino)
            n += 1
        return n

    def procesar_confirmaciones(self):
        """Pasa al servicio lo que el WMS confirmó. Devuelve {id: resultado}."""
        hechos = {}
        for c in sorted((self.dir / "confirmados").glob("*.json")):
            tid = c.stem.split(" (")[0]              # Drive puede crear «<id> (1).json» en un conflicto
            cuerpo = _json(c)
            if not isinstance(cuerpo, dict):
                continue                              # a medio sincronizar: la próxima vuelta
            wms_id = cuerpo.get("wms_id", "")
            pendientes = tuple(str(x) for x in (cuerpo.get("fotos_pendientes") or []))
            if pendientes and self._parciales.get(tid) == pendientes:
                continue                              # ya pasada; el WMS la reescribirá con menos pendientes
            resultado, _ = self.alm.confirmar(tid, wms_id, list(pendientes))
            hechos[tid] = resultado
            if resultado in ("ok", "repetido", "no_existe"):
                (self.dir / "pendientes" / ("%s.json" % tid)).unlink(missing_ok=True)
                for f in (self.dir / "fotos").glob("%s_*" % tid):
                    foto_id = f.name[len(tid) + 1:].rsplit(".", 1)[0]
                    if foto_id not in pendientes:
                        f.unlink(missing_ok=True)
                if pendientes:
                    self._parciales[tid] = pendientes
                else:
                    self._parciales.pop(tid, None)
                    c.replace(self.dir / "hecho" / ("%s.json" % tid))
        return hechos

    # ── corte 1.1: eventos, estado de la cola, proveedores, cambios y avisos ──
    def procesar_eventos(self):
        """Los eventos que dejó el WMS (uno por archivo). Devuelve {archivo: resultado}."""
        hechos = {}
        for e in sorted((self.dir / "eventos").glob("*.json")):
            cuerpo = _json(e)
            if not isinstance(cuerpo, dict):
                continue
            resultado, t = self.alm.evento(cuerpo.get("turno_id"), str(cuerpo.get("tipo") or ""), cuerpo.get("hora"),
                                           usuario=cuerpo.get("usuario") or "", wms_id=cuerpo.get("wms_id"),
                                           origen="qr" if cuerpo.get("origen") == "qr" else "wms",
                                           proveedor_id=cuerpo.get("proveedor_id"), proveedor_nombre=cuerpo.get("proveedor_nombre"),
                                           lineas=cuerpo.get("lineas"), unidades=cuerpo.get("unidades"))
            if resultado == "ok" and self.at:
                self.at.evento_del_wms(str(cuerpo.get("tipo") or ""), t, str(cuerpo.get("usuario") or ""))
            hechos[e.name] = resultado
            e.unlink(missing_ok=True)                 # queda en la tabla eventos del servicio; repetirlo no hace nada
        return hechos

    def _si_cambio(self, ruta):
        try:
            m = ruta.stat().st_mtime
        except OSError:
            return None
        if self._vistos.get(str(ruta)) == m:
            return None
        cuerpo = _json(ruta)
        if cuerpo is None:
            return None
        self._vistos[str(ruta)] = m
        return cuerpo

    def procesar_estado(self):
        """estado/cola.json: el WMS escribe su cola entera cada vuelta; aquí se repara lo que difiera."""
        cuerpo = self._si_cambio(self.dir / "estado" / "cola.json")
        if not isinstance(cuerpo, dict):
            return 0
        n = self.alm.sincronizar_cola(cuerpo.get("cola") or {}, dueno_servicio=self.at.almacenes_miniapp() if self.at else ())
        if self.at and isinstance(cuerpo.get("recs_abiertas"), dict):
            self.at.recibir_recs_wms(cuerpo["recs_abiertas"])
        return n

    # ── corte 2: las copias hacia el WMS ───────────────────────────────────
    def exportar_copias(self):
        """copias/<seq>.json por cada cambio pendiente (rec.crear, turno.estado…); los ya aplicados se retiran."""
        if not self.rec:
            return 0
        pendientes = self.rec.cambios_pendientes(100)
        vivos = {int(c["seq"]) for c in pendientes}
        for viejo in (self.dir / "copias").glob("*.json"):
            try:
                if int(viejo.stem) not in vivos:
                    viejo.unlink()
            except (ValueError, OSError):
                pass
        n = 0
        for c in pendientes:
            destino = self.dir / "copias" / ("%d.json" % c["seq"])
            if destino.exists():
                continue
            if hasattr(c.get("creado_en"), "isoformat"):
                c["creado_en"] = c["creado_en"].isoformat(timespec="seconds")
            if c["tipo"] == "rec.fotos":
                # Las fotos nuevas de la REC van a fotos/rec_<rec>_<foto>.<ext>, como las del turno; el WMS las bajará de ahí.
                for f in (c["datos"] or {}).get("fotos") or []:
                    foto = self.rec.foto(f["foto_id"])
                    if foto:
                        (self.dir / "fotos" / ("rec_%s_%s.%s" % (c["rec_id"], f["foto_id"], EXT.get(foto[0], "img")))).write_bytes(foto[1])
            tmp = destino.with_suffix(".tmp")
            tmp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
            tmp.replace(destino)
            n += 1
        return n

    def procesar_copias_aplicadas(self):
        """estado/copias.json: {"aplicadas": [seq]} que el WMS reescribe en cada vuelta; aquí se marcan y se retiran."""
        if not self.rec:
            return 0
        cuerpo = self._si_cambio(self.dir / "estado" / "copias.json")
        if not isinstance(cuerpo, dict):
            return 0
        seqs = [int(x) for x in (cuerpo.get("aplicadas") or []) if isinstance(x, (int, float))]
        return self.rec.marcar_aplicados(seqs, "drive") if seqs else 0

    def procesar_usuarios(self):
        """usuarios/usuarios.json: la copia de WMS_Usuarios sin contraseña (corte 2, F1), hacia el esquema id."""
        cuerpo = self._si_cambio(self.dir / "usuarios" / "usuarios.json")
        if not isinstance(cuerpo, dict):
            return 0
        from repositorio_id import RepoIdentidad
        r = RepoIdentidad(self.alm.base, reloj=self.alm.reloj).guardar_usuarios(cuerpo.get("usuarios") or [], cuerpo.get("generado"))
        return r["recibidos"]

    def procesar_proveedores(self):
        n = 0
        for p in sorted((self.dir / "proveedores").glob("*.json")):
            cuerpo = self._si_cambio(p)
            if not isinstance(cuerpo, dict):
                continue
            almacen = str(cuerpo.get("almacen") or p.stem)
            lista = cuerpo.get("proveedores") or []
            n += self.alm.guardar_proveedores(almacen, lista, cuerpo.get("generado"))
            try:
                asegurar_enlaces(self.alm, almacen, lista, rec=self.rec, base_url=self.base_url)      # corte 3: cada OC esperada tiene su enlace con QR también por DRIVE (29/10: copia oc.enlace)
            except Exception as e:  # noqa: BLE001
                print("enlaces de las OC del %s: %s" % (almacen, str(e).splitlines()[0][:120]), file=sys.stderr)
        return n

    def exportar_cambios(self, retirar_tras_seg=600):
        """
        Lo que nació en el servicio (salida por QR, «me voy») va a cambios/<seq>.json; el WMS lo aplica y lo tira.
        Si el WMS no puede tirarlo (el archivo es de otra cuenta en Drive), aquí se retira a los 10 minutos: el WMS
        lee cada minuto, y si algo quedó sin aplicar el servicio vuelve a emitirlo en la siguiente sincronización.
        """
        ahora = time.time()
        for viejo in (self.dir / "cambios").glob("*.json"):
            try:
                if ahora - viejo.stat().st_mtime > retirar_tras_seg:
                    viejo.unlink()
            except OSError:
                pass
        cursor_ruta = self.dir / "estado" / "cursor.json"
        cursor = (_json(cursor_ruta) or {}).get("cursor", 0)
        cambios, ultimo = self.alm.cambios_desde(cursor)
        for c in cambios:
            tmp = self.dir / "cambios" / ("%d.tmp" % c["seq"])
            tmp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.dir / "cambios" / ("%d.json" % c["seq"]))
        if ultimo != cursor:
            cursor_ruta.write_text(json.dumps({"cursor": ultimo}), encoding="utf-8")
        return len(cambios)

    def procesar_decisiones(self):
        """C5: una decisión por archivo ({accion, id, usuario, clave, …campos}); el resultado queda en estado/avisos.json (decisiones)."""
        from diferencias import aplicar_decision
        n = 0
        for f in sorted((self.dir / "decisiones").glob("*.json")):
            cuerpo = _json(f)
            if not isinstance(cuerpo, dict):
                continue
            clave = str(cuerpo.get("clave") or f.stem)
            r = {"accion": cuerpo.get("accion"), "id": cuerpo.get("id"), "usuario": cuerpo.get("usuario"), "hora": self.alm.ahora().isoformat(timespec="seconds")}
            try:
                if not self.ids:
                    raise RuntimeError("el puente no tiene la copia de usuarios")
                perfil = self.ids.perfil(str(cuerpo.get("usuario") or ""))
                if not perfil or not perfil.get("activo"):
                    raise ValueError("el usuario %s no está en la copia de WMS_Usuarios del servicio" % cuerpo.get("usuario"))
                if cuerpo.get("accion") == "oc_revocar":       # 29/10: el QR de la OC se filtró: nace otro código
                    from viajes import revocar_enlace
                    r.update(ok=True, mensaje="", enlace=revocar_enlace(self.alm, self.rec, self.base_url, str(cuerpo.get("almacen") or ""), str(cuerpo.get("id") or ""),
                                                                        perfil.get("nombre") or str(cuerpo.get("usuario") or "")))
                else:
                    if not self.res:
                        raise RuntimeError("el puente no tiene el proceso de diferencias")
                    dif_id = aplicar_decision(self.res, cuerpo, perfil, origen="wms")
                    r.update(ok=True, mensaje="", dif_id=dif_id, fila=self.res.fila_wms(dif_id))
            except Exception as e:  # noqa: BLE001 — el WMS muestra el motivo
                r.update(ok=False, mensaje=str(e)[:200])
            self._decisiones[clave] = r
            n += 1
            f.unlink(missing_ok=True)
        if len(self._decisiones) > 100:
            for k in list(self._decisiones)[:-100]:
                del self._decisiones[k]
        return n

    def _funciones(self):
        """{usuario_id: [{funcion, almacenes}]}: las funciones de recepción, sin datos personales (lo mismo que sincronizar por HTTP)."""
        if not self.ids:
            return {}
        try:
            out = {}
            for f in self.ids.funciones():
                out.setdefault(str(f["usuario_id"]), []).append({"funcion": f["funcion"], "almacenes": str(f.get("almacenes") or "")})
            return out
        except Exception:  # noqa: BLE001
            return {}

    def exportar_avisos(self):
        """estado/avisos.json: los avisos de parámetros y las ventanas P90 por proveedor (lo que por HTTP va en sincronizar)."""
        if not self.par:
            return False
        contenido = {"avisos": self.par.avisos(self.alm.ahora().date()) + self.alm.avisos_operativos(), "ventanas": self.par.ventanas(),
                     "motivos_diferencia": (self.rec.motivos() if self.rec else []), "decisiones": dict(self._decisiones),
                     "funciones": self._funciones(),                   # etapa 5 (E7, D1): quién decide, aprueba o investiga en Diferencias
                     "atencion": self.par.atencion(),
                     "base_url": self.base_url}                      # 30/10: la dirección del servicio viaja sola (el WMS arma con ella los enlaces de las OC)
        if contenido == self._avisos:
            return False
        self._avisos = contenido
        (self.dir / "estado" / "avisos.json").write_text(
            json.dumps(dict(contenido, hora=self.alm.ahora().isoformat(timespec="seconds")), ensure_ascii=False), encoding="utf-8")
        return True

    def vuelta(self):
        return {"confirmados": self.procesar_confirmaciones(), "eventos": self.procesar_eventos(),
                "estado": self.procesar_estado(), "proveedores": self.procesar_proveedores(), "usuarios": self.procesar_usuarios(),
                "decisiones": self.procesar_decisiones(),
                "copias_aplicadas": self.procesar_copias_aplicadas(),
                "exportados": self.exportar(), "cambios": self.exportar_cambios(), "copias": self.exportar_copias(), "avisos": self.exportar_avisos()}


def armar_puente(cfg, alm=None):
    """El puente con lo del corte 2: la atención (sin SIC ni Telegram: solo cierra avisos y recibe REC manuales) y las copias."""
    from atencion import Atencion
    from eventos import Avisador
    from repositorio_av import RepoAvisos
    from repositorio_id import RepoIdentidad
    from repositorio_rec import RepoRecepcion
    alm = alm or Almacen(cfg.base)
    par = Parametros(cfg.parametros_dir or None)
    ids, rav = RepoIdentidad(alm.base, reloj=alm.reloj, dev_todas=(cfg.dev_todas if not cfg.es_produccion else None),
                             rol_prueba=(cfg.rol_prueba if not cfg.es_produccion else None), dev_usuarios=(cfg.dev_todas, cfg.dev_usuario)), RepoAvisos(alm.base, reloj=alm.reloj)
    rec = RepoRecepcion(alm.base, reloj=alm.reloj)
    av = Avisador(ids, rav, par.plazos_aviso, None)                                                     # el despachador es del servicio
    at = Atencion(alm, par, None, rec, ids, av, cfg.puertas)
    from resolucion import Resolucion
    rs = Resolucion(alm, par, rec, ids, av, cfg.puertas)                                                # C5: las decisiones del WMS por DRIVE
    return Puente(alm, cfg.puente_dir, par, atencion=at, recepcion=rec, base_url=cfg.base_url, resolucion=rs, identidad=ids)


def main():
    p = argparse.ArgumentParser(description="Puente DRIVE de prueba")
    p.add_argument("--una-vez", action="store_true")
    a = p.parse_args()
    cfg = Config()
    exigir(cfg, "puente")      # 11/11/2026: sin turnos/.env o sin TURNOS_PUENTE_DIR no arranca, lo dice y termina con 78
    una_sola("puente", cfg.base)       # 03/11/2026: dos puentes a la vez se pisaban los confirmados («repetido»)
    puente = armar_puente(cfg)
    while True:
        try:
            r = puente.vuelta()
        except OSError as e:
            # 21/10: la carpeta de Drive se desconecta un momento (FileNotFoundError al escribir un .tmp) y el puente moría; se reintenta en la vuelta siguiente.
            print(time.strftime("%H:%M:%S"), "la carpeta del puente no respondió (%s); se reintenta en %ss" % (str(e)[:120], cfg.puente_segundos), flush=True)
            if a.una_vez:
                raise
            time.sleep(cfg.puente_segundos)
            continue
        if r["exportados"] or r["confirmados"] or r["eventos"] or r["cambios"] or r["estado"] or r["proveedores"] or r["copias"] or r["copias_aplicadas"] or r.get("decisiones"):
            print(time.strftime("%H:%M:%S"), "exportados:", r["exportados"], "confirmados:", r["confirmados"],
                  "eventos:", len(r["eventos"]), "estado:", r["estado"], "proveedores:", r["proveedores"], "cambios:", r["cambios"],
                  "copias:", r["copias"], "aplicadas:", r["copias_aplicadas"], "decisiones:", r.get("decisiones", 0))
        if a.una_vez:
            break
        time.sleep(cfg.puente_segundos)


if __name__ == "__main__":
    main()
