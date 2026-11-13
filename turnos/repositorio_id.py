# -*- coding: utf-8 -*-
"""
repositorio_id.py - La persistencia de la identidad (esquema id) y la bitácora (bit), corte 2, F1.

Las reglas están en identidad.py; aquí solo se guarda y se lee. Fechas en datetimeoffset(0): se
escriben como texto ISO con zona y vuelven como datetime con zona (base_sql._datetimeoffset).
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pyodbc

import identidad as I
import rol_prueba as RP
from base_sql import conectar

TZ = timezone(timedelta(hours=-4), "AST")
MIN_CODIGO = 15
MIN_ENLACE_PC = 10
HORAS_SESION = 12


def _iso(m):
    return m.isoformat(timespec="seconds") if m else None


class RepoIdentidad:
    def __init__(self, base, reloj=None, dev_todas=None, rol_prueba=None, dev_usuarios=()):
        self.base = base
        self.reloj = reloj or (lambda: datetime.now(TZ))
        self.dev_todas = str(dev_todas or "").strip() or None     # 28/10: el usuario de desarrollo con todas las funciones (TURNOS_DEV_TODAS_FUNCIONES)
        self.rol_prueba = rol_prueba                              # 03/11: el archivo del rol de prueba (rol_prueba.py); None en producción
        self.dev_usuarios = {str(x) for x in dev_usuarios if str(x or "").strip()}

    def _todas(self, usuario_id):
        return bool(self.dev_todas) and str(usuario_id) == self.dev_todas

    def _perfil(self, u, f, v):
        """El perfil; con rol de prueba (solo el usuario de desarrollo), el de ese rol y sin todas las funciones."""
        u2, f2, con_rol = RP.aplicar(u, f, self.rol_prueba, self.dev_usuarios)
        return I.perfil(u2, f2, v, todas_funciones=self._todas(u["usuario_id"]) and not con_rol)

    def _con(self):
        return conectar(self.base)

    def ahora(self):
        return self.reloj().astimezone(TZ)

    # ── usuarios (copia del WMS) ───────────────────────────────────────────
    def guardar_usuarios(self, lista, copiado_en=None):
        """
        La copia completa de WMS_Usuarios, sin contraseñas. Inserta o actualiza cada uno; el que ya no
        viene queda inactivo (dejó de existir en el WMS). Devuelve cuentas.
        """
        ahora = self.ahora()
        marca = _iso(ahora)
        limpios = [u for u in (I.normalizar_usuario(x) for x in (lista or [])) if u]
        r = {"recibidos": len(limpios), "nuevos": 0, "cambiados": 0, "desactivados": 0}
        with self._con() as con, con.transaccion():
            actuales = {u["usuario_id"]: u for u in con.todos("SELECT * FROM {i}.usuario_wms")}
            for u in limpios:
                a = actuales.get(u["usuario_id"])
                if a is None:
                    con.ejecutar("""INSERT INTO {i}.usuario_wms (usuario_id, nombre, almacenes, rol, activo, correo, vistas, copiado_en, visto_en)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                 (u["usuario_id"], u["nombre"], u["almacenes"], u["rol"], 1 if u["activo"] else 0, u["correo"], u["vistas"], marca, marca))
                    r["nuevos"] += 1
                else:
                    igual = all(str(a[k]) == str(u[k]) for k in ("nombre", "almacenes", "rol", "correo", "vistas")) and bool(a["activo"]) == u["activo"]
                    if not igual:
                        r["cambiados"] += 1
                    con.ejecutar("""UPDATE {i}.usuario_wms SET nombre = ?, almacenes = ?, rol = ?, activo = ?, correo = ?, vistas = ?, copiado_en = ?, visto_en = ?
                                    WHERE usuario_id = ?""",
                                 (u["nombre"], u["almacenes"], u["rol"], 1 if u["activo"] else 0, u["correo"], u["vistas"], marca, marca, u["usuario_id"]))
            vistos = {u["usuario_id"] for u in limpios}
            for uid, a in actuales.items():
                if uid not in vistos and a["activo"]:
                    con.ejecutar("UPDATE {i}.usuario_wms SET activo = 0, copiado_en = ? WHERE usuario_id = ?", (marca, uid))
                    r["desactivados"] += 1
        return r

    def usuarios(self, solo_activos=True):
        with self._con() as con:
            return con.todos("SELECT * FROM {i}.usuario_wms" + (" WHERE activo = 1" if solo_activos else "") + " ORDER BY nombre")

    def usuario(self, usuario_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {i}.usuario_wms WHERE usuario_id = ?", (str(usuario_id),))

    # ── funciones ──────────────────────────────────────────────────────────
    def funciones(self, usuario_id=None, solo_activas=True):
        sql = "SELECT * FROM {i}.funcion WHERE 1 = 1"
        args = []
        if usuario_id is not None:
            sql += " AND usuario_id = ?"
            args.append(str(usuario_id))
        if solo_activas:
            sql += " AND activa = 1"
        with self._con() as con:
            return con.todos(sql + " ORDER BY usuario_id, funcion", args)

    def asignar_funcion(self, usuario_id, funcion, almacenes, por):
        if funcion not in I.FUNCIONES:
            raise ValueError("función desconocida: " + str(funcion))
        # 06/11: el auditor no es del almacén (ni rol ALMACEN ni encargado; ni encargado a quien ya es auditor)
        motivo = I.funcion_prohibida(funcion, self.usuario(usuario_id) or {"usuario_id": str(usuario_id)}, [f["funcion"] for f in self.funciones(usuario_id)])
        if motivo:
            raise I.FuncionProhibida(motivo)
        alm = ",".join(I.almacenes_de(almacenes))
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            n = con.ejecutar("""UPDATE {i}.funcion SET almacenes = ?, asignada_por = ?, asignada_en = ?, activa = 1, desactivada_en = NULL, desactivada_por = NULL
                                WHERE usuario_id = ? AND funcion = ?""", (alm, str(por), ahora, str(usuario_id), funcion))
            if n == 0:
                con.ejecutar("INSERT INTO {i}.funcion (usuario_id, funcion, almacenes, asignada_por, asignada_en, activa) VALUES (?, ?, ?, ?, ?, 1)",
                             (str(usuario_id), funcion, alm, str(por), ahora))
            self._anotar(con, "usuario", str(usuario_id), "funcion_asignada", None, funcion, str(por), "miniapp", {"almacenes": alm})
        return {"usuario_id": str(usuario_id), "funcion": funcion, "almacenes": alm}

    # ── ausencias (07/11) ──────────────────────────────────────────────────
    def marcar_ausente(self, usuario_id, hasta, por):
        """07/11: ausente hasta `hasta` (date, incluido). Una marca vigente por persona: la anterior se quita."""
        ahora = _iso(self.ahora())
        h = hasta.isoformat() if hasattr(hasta, "isoformat") else str(hasta)[:10]
        with self._con() as con, con.transaccion():
            con.ejecutar("UPDATE {i}.ausencia SET quitada_por = ?, quitada_en = ? WHERE usuario_id = ? AND quitada_en IS NULL", (str(por), ahora, str(usuario_id)))
            con.ejecutar("INSERT INTO {i}.ausencia (usuario_id, hasta, por, en) VALUES (?, ?, ?, ?)", (str(usuario_id), h, str(por), ahora))
            self._anotar(con, "usuario", str(usuario_id), "ausente", None, h, str(por), "miniapp")
        return h

    def quitar_ausencia(self, usuario_id, por):
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            n = con.ejecutar("UPDATE {i}.ausencia SET quitada_por = ?, quitada_en = ? WHERE usuario_id = ? AND quitada_en IS NULL", (str(por), ahora, str(usuario_id)))
            if n:
                self._anotar(con, "usuario", str(usuario_id), "ausencia_quitada", None, None, str(por), "miniapp")
        return n > 0

    def ausentes(self, dia=None):
        """07/11: {usuario_id: 'YYYY-MM-DD'} de quienes están ausentes ese día (por omisión, hoy)."""
        d = dia or self.ahora().date()
        with self._con() as con:
            filas = con.todos("SELECT usuario_id, MAX(hasta) AS hasta FROM {i}.ausencia WHERE quitada_en IS NULL AND hasta >= ? GROUP BY usuario_id",
                              (d.isoformat(),))
        return {str(f["usuario_id"]): (f["hasta"].isoformat() if hasattr(f["hasta"], "isoformat") else str(f["hasta"])[:10]) for f in filas}

    def funciones_en_conflicto(self):
        """06/11: las funciones activas que violan la regla del auditor (identidad.funciones_en_conflicto); no se quitan solas."""
        return I.funciones_en_conflicto(self.usuarios(solo_activos=False), self.funciones())

    def quitar_funcion(self, usuario_id, funcion, por):
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            n = con.ejecutar("UPDATE {i}.funcion SET activa = 0, desactivada_en = ?, desactivada_por = ? WHERE usuario_id = ? AND funcion = ? AND activa = 1",
                             (ahora, str(por), str(usuario_id), funcion))
            if n:
                self._anotar(con, "usuario", str(usuario_id), "funcion_quitada", funcion, None, str(por), "miniapp")
        return n > 0

    # ── vínculos y códigos ─────────────────────────────────────────────────
    def crear_codigo(self, usuario_id, por, minutos=MIN_CODIGO):
        """Un código de 6 dígitos, un solo uso, vence en `minutos`. Los anteriores sin usar del mismo usuario se invalidan."""
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            con.ejecutar("UPDATE {i}.codigo_vinculacion SET vence_en = ? WHERE usuario_id = ? AND usado_en IS NULL AND vence_en > ?",
                         (_iso(ahora), str(usuario_id), _iso(ahora)))
            for _ in range(20):
                codigo = I.generar_codigo()
                try:
                    con.ejecutar("INSERT INTO {i}.codigo_vinculacion (codigo, usuario_id, creado_por, creado_en, vence_en) VALUES (?, ?, ?, ?, ?)",
                                 (codigo, str(usuario_id), str(por), _iso(ahora), _iso(ahora + timedelta(minutes=minutos))))
                    break
                except pyodbc.IntegrityError:
                    continue
            else:
                raise RuntimeError("no se pudo generar un código libre")
            self._anotar(con, "usuario", str(usuario_id), "codigo_creado", None, None, str(por), "miniapp")
        return {"codigo": codigo, "vence_en": ahora + timedelta(minutes=minutos)}

    def canjear_codigo(self, codigo, telegram_id, telegram_nombre=""):
        """('ok' | 'no_existe' | 'vencido' | 'usado' | 'usuario_inactivo' | 'telegram_ocupado', vínculo o None)."""
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            c = con.uno("SELECT * FROM {i}.codigo_vinculacion WITH (UPDLOCK, ROWLOCK) WHERE codigo = ?", (str(codigo or "").strip(),))
            if not c:
                return "no_existe", None
            if c["usado_en"]:
                return "usado", None
            if c["vence_en"] <= ahora:
                return "vencido", None
            u = con.uno("SELECT * FROM {i}.usuario_wms WHERE usuario_id = ?", (c["usuario_id"],))
            if not u or not u["activo"]:
                return "usuario_inactivo", None
            otro = con.uno("SELECT usuario_id FROM {i}.vinculo WHERE telegram_id = ? AND desactivado_en IS NULL", (int(telegram_id),))
            if otro and otro["usuario_id"] != c["usuario_id"]:
                return "telegram_ocupado", None
            # El usuario cambia de Telegram: el vínculo anterior se cierra.
            con.ejecutar("UPDATE {i}.vinculo SET desactivado_en = ?, desactivado_por = 'relevo' WHERE usuario_id = ? AND desactivado_en IS NULL AND telegram_id <> ?",
                         (_iso(ahora), c["usuario_id"], int(telegram_id)))
            if not otro:
                con.ejecutar("INSERT INTO {i}.vinculo (usuario_id, telegram_id, telegram_nombre, vinculado_en) VALUES (?, ?, ?, ?)",
                             (c["usuario_id"], int(telegram_id), str(telegram_nombre or "")[:120], _iso(ahora)))
            con.ejecutar("UPDATE {i}.codigo_vinculacion SET usado_en = ?, usado_por = ? WHERE codigo = ?", (_iso(ahora), int(telegram_id), c["codigo"]))
            self._anotar(con, "usuario", c["usuario_id"], "vinculado", None, None, c["usuario_id"], "bot", {"telegram_id": int(telegram_id)})
            v = con.uno("SELECT * FROM {i}.vinculo WHERE usuario_id = ? AND desactivado_en IS NULL", (c["usuario_id"],))
        return "ok", v

    def vinculo_por_telegram(self, telegram_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {i}.vinculo WHERE telegram_id = ? AND desactivado_en IS NULL", (int(telegram_id),))

    def vinculo_por_usuario(self, usuario_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {i}.vinculo WHERE usuario_id = ? AND desactivado_en IS NULL", (str(usuario_id),))

    def desvincular(self, usuario_id, por):
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            n = con.ejecutar("UPDATE {i}.vinculo SET desactivado_en = ?, desactivado_por = ? WHERE usuario_id = ? AND desactivado_en IS NULL",
                             (ahora, str(por), str(usuario_id)))
            if n:
                con.ejecutar("UPDATE {i}.sesion_app SET cerrada_en = ? WHERE usuario_id = ? AND cerrada_en IS NULL", (ahora, str(usuario_id)))
                self._anotar(con, "usuario", str(usuario_id), "desvinculado", None, None, str(por), "miniapp")
        return n > 0

    # ── sesiones ───────────────────────────────────────────────────────────
    def crear_enlace_pc(self, usuario_id, minutos=MIN_ENLACE_PC):
        """Devuelve el token en claro (va en el enlace); se guarda su hash. Un solo uso."""
        ahora = self.ahora()
        token = I.nuevo_token()
        with self._con() as con:
            con.ejecutar("INSERT INTO {i}.sesion_pc (token_hash, usuario_id, creada_en, vence_en) VALUES (?, ?, ?, ?)",
                         (I.hash_token(token), str(usuario_id), _iso(ahora), _iso(ahora + timedelta(minutes=minutos))))
        return token

    def canjear_enlace_pc(self, token, ip=None):
        """La sesión de PC (12 h) si el enlace vale y no se usó; None si no."""
        ahora = self.ahora()
        h = I.hash_token(token)
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT * FROM {i}.sesion_pc WITH (UPDLOCK, ROWLOCK) WHERE token_hash = ?", (h,))
            if not e or e["usada_en"] or e["vence_en"] <= ahora:
                return None
            if not self._activo(con, e["usuario_id"]):
                return None
            con.ejecutar("UPDATE {i}.sesion_pc SET usada_en = ?, ip = ? WHERE token_hash = ?", (_iso(ahora), (ip or "")[:45], h))
            s = self._crear_sesion(con, e["usuario_id"], "pc", ip, ahora)
        return s

    # ── etapa 5 (E5): el enlace de un solo uso al expediente de una recepción ──
    def crear_enlace_expediente(self, rec_id, por="api", horas=24):
        """Devuelve (token en claro, vence_en); se guarda su hash. Un solo uso, 24 h."""
        ahora = self.ahora()
        token = I.nuevo_token()
        vence = ahora + timedelta(hours=float(horas))
        with self._con() as con:
            con.ejecutar("INSERT INTO {i}.enlace_expediente (token_hash, rec_id, creado_por, creado_en, vence_en) VALUES (?, ?, ?, ?, ?)",
                         (I.hash_token(token), str(rec_id), str(por or "api")[:20], _iso(ahora), _iso(vence)))
            self._anotar(con, "recepcion", rec_id, "expediente_enlace", None, None, None, "api", {"por": str(por or "api")[:20]})
        return token, vence

    def canjear_enlace_expediente(self, token, ip=None):
        """El rec_id si el enlace vale y no se usó (y lo marca usado); None si no."""
        ahora = self.ahora()
        h = I.hash_token(token)
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT * FROM {i}.enlace_expediente WITH (UPDLOCK, ROWLOCK) WHERE token_hash = ?", (h,))
            if not e or e["usado_en"] or e["vence_en"] <= ahora:
                return None
            con.ejecutar("UPDATE {i}.enlace_expediente SET usado_en = ?, usado_ip = ? WHERE token_hash = ?", (_iso(ahora), (ip or "")[:60], h))
            self._anotar(con, "recepcion", e["rec_id"], "expediente_abierto", None, None, None, "enlace", {"ip": (ip or "")[:60]})
        return e["rec_id"]

    def crear_sesion(self, usuario_id, origen, ip=None, horas=HORAS_SESION):
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            if not self._activo(con, usuario_id):
                return None
            return self._crear_sesion(con, usuario_id, origen, ip, ahora, horas)

    def _crear_sesion(self, con, usuario_id, origen, ip, ahora, horas=HORAS_SESION):
        sid = str(uuid.uuid4())
        con.ejecutar("INSERT INTO {i}.sesion_app (sesion_id, usuario_id, origen, creada_en, vence_en, ultima_en, ip) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (sid, str(usuario_id), origen, _iso(ahora), _iso(ahora + timedelta(hours=horas)), _iso(ahora), (ip or "")[:45]))
        self._anotar(con, "usuario", str(usuario_id), "sesion", None, origen, str(usuario_id), origen if origen in ("bot", "miniapp") else "miniapp")
        return {"sesion_id": sid, "usuario_id": str(usuario_id), "origen": origen, "vence_en": ahora + timedelta(hours=horas)}

    def sesion(self, sesion_id):
        """La sesión viva (ni vencida ni cerrada, usuario activo y, si nació de Telegram, vinculado), o None."""
        ahora = self.ahora()
        with self._con() as con:
            s = con.uno("SELECT * FROM {i}.sesion_app WHERE sesion_id = ?", (str(sesion_id or ""),))
            if not s or s["cerrada_en"] or s["vence_en"] <= ahora or not self._activo(con, s["usuario_id"]):
                return None
            if s["origen"] == "telegram" and not con.uno("SELECT 1 AS x FROM {i}.vinculo WHERE usuario_id = ? AND desactivado_en IS NULL", (s["usuario_id"],)):
                return None
            con.ejecutar("UPDATE {i}.sesion_app SET ultima_en = ? WHERE sesion_id = ?", (_iso(ahora), s["sesion_id"]))
        return s

    def cerrar_sesion(self, sesion_id):
        with self._con() as con:
            return con.ejecutar("UPDATE {i}.sesion_app SET cerrada_en = ? WHERE sesion_id = ? AND cerrada_en IS NULL", (_iso(self.ahora()), str(sesion_id))) > 0

    def _activo(self, con, usuario_id):
        u = con.uno("SELECT activo FROM {i}.usuario_wms WHERE usuario_id = ?", (str(usuario_id),))
        return bool(u and u["activo"])

    # ── perfiles ───────────────────────────────────────────────────────────
    def perfil(self, usuario_id):
        with self._con() as con:
            u = con.uno("SELECT * FROM {i}.usuario_wms WHERE usuario_id = ?", (str(usuario_id),))
            if not u:
                return None
            f = con.todos("SELECT * FROM {i}.funcion WHERE usuario_id = ? AND activa = 1", (u["usuario_id"],))
            v = con.uno("SELECT * FROM {i}.vinculo WHERE usuario_id = ? AND desactivado_en IS NULL", (u["usuario_id"],))
        return self._perfil(u, f, v)

    def perfil_por_telegram(self, telegram_id):
        v = self.vinculo_por_telegram(telegram_id)
        return self.perfil(v["usuario_id"]) if v else None

    def perfiles(self):
        """Todos los usuarios activos con sus funciones y vínculos (para los destinatarios de un evento)."""
        with self._con() as con:
            us = con.todos("SELECT * FROM {i}.usuario_wms WHERE activo = 1")
            fs = con.todos("SELECT * FROM {i}.funcion WHERE activa = 1")
            vs = con.todos("SELECT * FROM {i}.vinculo WHERE desactivado_en IS NULL")
        por_f, por_v = {}, {}
        for f in fs:
            por_f.setdefault(f["usuario_id"], []).append(f)
        for v in vs:
            por_v[v["usuario_id"]] = v
        return [self._perfil(u, por_f.get(u["usuario_id"], []), por_v.get(u["usuario_id"])) for u in us]

    def vinculos(self):
        """Para la página de vínculos: cada usuario activo con su vínculo (si tiene), sus funciones y su código vigente."""
        ahora = self.ahora()
        with self._con() as con:
            us = con.todos("SELECT * FROM {i}.usuario_wms ORDER BY activo DESC, nombre")
            vs = {v["usuario_id"]: v for v in con.todos("SELECT * FROM {i}.vinculo WHERE desactivado_en IS NULL")}
            fs = {}
            for f in con.todos("SELECT * FROM {i}.funcion WHERE activa = 1"):
                fs.setdefault(f["usuario_id"], []).append(f)
            cs = {c["usuario_id"]: c for c in con.todos("SELECT * FROM {i}.codigo_vinculacion WHERE usado_en IS NULL AND vence_en > ?", (_iso(ahora),))}
        return [{"usuario": u, "vinculo": vs.get(u["usuario_id"]), "funciones": fs.get(u["usuario_id"], []), "codigo": cs.get(u["usuario_id"])} for u in us]

    # ── bitácora ───────────────────────────────────────────────────────────
    def _anotar(self, con, entidad, entidad_id, accion, de=None, a=None, actor=None, origen="sistema", datos=None):
        con.ejecutar("INSERT INTO {b}.movimiento (ts, entidad, entidad_id, accion, de_estado, a_estado, actor_id, actor_origen, datos) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (_iso(self.ahora()), entidad, str(entidad_id), accion, de, a, None if actor is None else str(actor), origen,
                      json.dumps(datos, ensure_ascii=False) if datos is not None else None))

    def anotar(self, entidad, entidad_id, accion, de=None, a=None, actor=None, origen="sistema", datos=None):
        with self._con() as con:
            self._anotar(con, entidad, entidad_id, accion, de, a, actor, origen, datos)

    def bitacora(self, entidad, entidad_id):
        with self._con() as con:
            return con.todos("SELECT * FROM {b}.movimiento WHERE entidad = ? AND entidad_id = ? ORDER BY mov_id", (entidad, str(entidad_id)))

    def error(self, donde, detalle):
        with self._con() as con:
            con.ejecutar("INSERT INTO {b}.error (ts, donde, detalle) VALUES (?, ?, ?)", (_iso(self.ahora()), str(donde)[:60], str(detalle)[:4000]))
