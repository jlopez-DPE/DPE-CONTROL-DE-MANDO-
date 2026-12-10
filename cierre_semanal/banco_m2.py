# -*- coding: utf-8 -*-
"""
banco_m2.py — El banco del motor de M2 (m2.py). No toca la base, ni Drive, ni el SIC: el motor es logica pura.

    .venv\\Scripts\\python.exe banco_m2.py

Recorre el caso de punta a punta del encargo (seccion 9) y los rechazos que pide: quien conto no recuenta ni firma su
ajuste, quien justifica no aprueba su justificacion, el Coordinador no firma. Termina en «TODO BIEN» o con las fallas.
"""
import sys

import m2

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

fallas = 0


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def caso(**k):
    """Un caso del 202: dueño 2021 (Encargado), nivel 4 el 2, segunda firma A11 (alterno 10) desde RD$ 5,000, registra el 2
    (alterno 32). Contaron: 2022. Un producto (desde la pieza 4.6, un caso sin producto no admite recuento)."""
    base = dict(caso="R12|CIC-PRUEBA", almacen="202", dueno="2021", nivel4="2", encargado="2021", firma_titular="A11",
                firma_alterno="10", firma_desde=5000, registra="2", registra_alterno="32", contaron=["2022"], monto=1200.0,
                lineas=[("A1", 202, -3.0)])
    base.update(k)
    return m2.Caso(**base)


# Desde la 153 (10/12/2026) el cierre exige la causa del ajuste (m2.AJUSTAR_PIDE_CAUSA): un ajuste de este banco que no
# diga otra cosa lleva esta.
CAUSA = {"causa": "Avería, merma o vencido"}


def paso(accion, usuario, c, e, datos=None, doc=None):
    if datos is None and accion == "ajustar":
        datos = CAUSA
    return m2.decidir(accion, usuario, datos or {}, c, e, doc)


DOC_BIEN = lambda c, d: (True, "")                                                   # noqa: E731
DOC_MAL = lambda c, d: (False, "El documento %s no es de ese producto." % d)         # noqa: E731

# ── 1. De punta a punta, sin segunda firma ──────────────────────────────────
print("== 1. Ajuste chico: recuento, ajuste, visto bueno y «Ajustado en el SIC»")
c, e = caso(), m2.Estado()
r = paso("recontar", "2021", c, e, {"persona": "2024"})
bien(r.aceptada and r.despues.estado == "en_recuento", "el dueño pide el recuento a otra persona: entra (%r)" % r)
e = r.despues
r = paso("ajustar", "2021", c, e)
bien(r.aceptada and r.despues.estado == "ajuste_visto_bueno", "después del recuento, el dueño pide el ajuste")
e = r.despues
r = paso("visto_bueno", "2021", c, e)
bien(r.aceptada and r.despues.estado == "ajuste_firmado" and r.detalle == "tu visto bueno basta",
     "RD$ 1,200 y el Encargado no contó: su visto bueno basta (%s)" % r.detalle)
bien(r.despues.valor_congelado == 1200.0, "el valor se congela con la última firma que necesita (el visto bueno)")
e = r.despues
r = paso("ajustado_sic", "2", c, e, {"documento": "20201234"})
bien(not r.aceptada and "comprobar" in r.motivo, "sin cómo mirar el documento en el SIC, no entra")
r = paso("ajustado_sic", "2", c, e, {"documento": "20201234"}, DOC_MAL)
bien(not r.aceptada and r.despues.estado == "ajuste_firmado" and "no es de ese producto" in r.motivo,
     "un documento que no cuadra: no entra, dice por qué y el caso se queda firmado")
r = paso("ajustado_sic", "2", c, e, {"documento": "20201234"}, lambda c, d: (None, "El documento todavía no llega a la revisión."))
bien(r.aceptada is None and r.despues.estado == "ajuste_firmado", "un documento que la revisión todavía no ve: la acción espera, no se rechaza")
r = paso("ajustado_sic", "2", c, e, {}, DOC_BIEN)
bien(not r.aceptada and "documento" in r.motivo, "sin número de documento, no entra")
r = paso("ajustado_sic", "2", c, e, {"documento": "20201234"}, DOC_BIEN)
bien(r.aceptada and r.despues.estado == "ajustado", "con el documento bueno: ajustado")
e = r.despues
r = paso("ajustar", "2021", c, e)
bien(not r.aceptada and "ya se resolvió" in r.motivo, "un caso terminado en M2 no acepta más acciones")

# ── 2. Con segunda firma ────────────────────────────────────────────────────
print("== 2. Ajuste grande: segunda firma, titular y alterno")
c, e = caso(monto=7500.0), m2.Estado("ajuste_visto_bueno")
r = paso("visto_bueno", "2021", c, e)
bien(r.aceptada and r.despues.estado == "ajuste_segunda_firma" and "tope" in r.detalle, "RD$ 7,500 pasa del tope: lleva segunda firma (%s)" % r.detalle)
e = r.despues
r = paso("firmar", "2", c, e)
bien(not r.aceptada and "Coordinador no firma" in r.motivo, "el Coordinador no firma ajustes")
r = paso("firmar", "10", c, e)
bien(not r.aceptada and "la segunda firma" in r.motivo, "el alterno no firma si el titular puede")
r = paso("firmar", "A11", c, e)
bien(r.aceptada and r.despues.estado == "ajuste_firmado" and r.despues.valor_congelado == 7500.0, "firma el titular; el valor se congela")
c2 = caso(monto=7500.0, contaron=["2022", "A11"])
r = paso("firmar", "A11", c2, m2.Estado("ajuste_segunda_firma"))
bien(not r.aceptada and "contó" in r.motivo, "el titular contó la línea: no firma")
r = paso("firmar", "10", c2, m2.Estado("ajuste_segunda_firma"))
bien(r.aceptada, "entonces firma el alterno")
c3 = caso(contaron=["2021"])
r = paso("visto_bueno", "2021", c3, m2.Estado("ajuste_visto_bueno"))
bien(r.aceptada and r.despues.estado == "ajuste_segunda_firma" and "Encargado" in r.detalle,
     "el Encargado contó la línea: aunque sea chico, va a la segunda firma")
c4 = caso(contaron=["2"])
r = paso("ajustado_sic", "2", c4, m2.Estado("ajuste_firmado"), {"documento": "1"}, DOC_BIEN)
bien(not r.aceptada and "registra" in r.motivo, "lo que contó quien registra en el SIC no lo registra él")
r = paso("ajustado_sic", "32", c4, m2.Estado("ajuste_firmado"), {"documento": "1"}, DOC_BIEN)
bien(r.aceptada, "lo registra su alterno")

# ── 3. Recuento y justificación ─────────────────────────────────────────────
print("== 3. Recuento y justificación")
c = caso()
r = paso("recontar", "2021", c, m2.Estado(), {"persona": "2022"})
bien(not r.aceptada and "contó la línea" in r.motivo, "quien contó no puede recontar")
r = paso("recontar", "2021", c, m2.Estado(), {})
bien(not r.aceptada and "a quién" in r.motivo, "sin decir a quién, no entra")
r = paso("recontar", "2024", c, m2.Estado(), {"persona": "2023"})
bien(not r.aceptada and "dueño" in r.motivo, "solo el dueño pide el recuento")
r = paso("justificar", "2021", c, m2.Estado(), {"causa": "Error de unidad de medida"})
bien(r.aceptada and r.despues.estado == "justificacion" and r.despues.justifico == "2021", "el dueño justifica con una causa")
e = r.despues
r = paso("aprobar", "2021", c, e)
bien(not r.aceptada and "propia" in r.motivo, "quien justifica no aprueba su justificación")
r = paso("aprobar", "1", c, e)
bien(not r.aceptada and "Coordinador" in r.motivo, "la aprueba el Coordinador, no otro")
r = paso("aprobar", "2", c, e)
bien(r.aceptada and r.despues.estado == "justificado", "el Coordinador la aprueba")
r = paso("justificar", "2021", c, m2.Estado(), {})
bien(not r.aceptada and "causa" in r.motivo, "sin causa no se justifica")
cs = caso(caso="|SALDOS-1", dueno="2", encargado="2021")
r = paso("justificar", "2", cs, m2.Estado(), {"causa": "Decimales"})
e = r.despues
bien(paso("aprobar", "2", cs, e).aceptada is False, "si justifica el Coordinador (Saldos), él no la aprueba")
r = paso("aprobar", "1", cs, e)
bien(r.aceptada, "la aprueba el Admin")

# ── 4. Devolver ─────────────────────────────────────────────────────────────
print("== 4. Devolver")
c = caso(monto=9000.0)
for estado, quien, otro in (("justificacion", "2", "A11"), ("ajuste_visto_bueno", "2021", "2"), ("ajuste_segunda_firma", "A11", "2021")):
    e = m2.Estado(estado, justifico="2021" if estado == "justificacion" else "")
    r = paso("devolver", otro, c, e, {"motivo": "falta soporte"})
    bien(not r.aceptada, "en «%s», devolver no lo hace %s" % (estado, otro))
    r = paso("devolver", quien, c, e, {})
    bien(not r.aceptada and "motivo" in r.motivo, "en «%s», sin motivo no se devuelve" % estado)
    r = paso("devolver", quien, c, e, {"motivo": "falta soporte"})
    bien(r.aceptada and r.despues.estado == "abierto" and r.despues.justifico == "", "en «%s», %s lo devuelve al dueño" % (estado, quien))
r = paso("devolver", "2021", c, m2.Estado("abierto"), {"motivo": "x"})
bien(not r.aceptada, "un caso abierto no se devuelve")

# ── 5. El Coordinador investiga ─────────────────────────────────────────────
print("== 5. Investigar")
c = caso()
r = paso("investigar", "2021", c, m2.Estado())
bien(not r.aceptada and "Coordinador" in r.motivo, "solo el Coordinador investiga")
r = paso("investigar", "2", c, m2.Estado())
bien(r.aceptada and r.despues.estado == "en_investigacion", "el Coordinador investiga")
e = r.despues
r = paso("ajustar", "2021", c, e)
bien(not r.aceptada and "En investigación" in r.motivo, "mientras se investiga, el dueño no ajusta")
r = paso("causa_encontrada", "2", c, e, {"causa": "Se facturó con otro código"})
bien(r.aceptada and r.despues.estado == "abierto", "causa encontrada: vuelve al dueño")
r = paso("perdida_confirmada", "2", c, e)
bien(r.aceptada and r.despues.estado == "ajuste_visto_bueno", "pérdida confirmada: pasa a ajuste, con sus firmas")

# ── 6. Lo que nunca entra ───────────────────────────────────────────────────
print("== 6. Lo que nunca entra")
bien(not paso("borrar", "2021", caso(), m2.Estado()).aceptada, "una acción que no existe")
bien(not paso("ajustar", "", caso(), m2.Estado()).aceptada, "una acción sin usuario")
r = paso("ajustar", "2021", caso(abierto=False), m2.Estado())
bien(not r.aceptada and "ya no está abierto" in r.motivo, "un caso que la revisión ya no encontró")
r = paso("ajustar", "2021", caso(en_espera=True), m2.Estado())
bien(not r.aceptada and "Directiva" in r.motivo, "un caso que espera una decisión de política")
r = paso("visto_bueno", "2021", caso(encargado=""), m2.Estado("ajuste_visto_bueno"))
bien(not r.aceptada and "Quién responde" in r.motivo, "sin Encargado en la tabla: lo dice")
r = paso("visto_bueno", "2021", caso(), m2.Estado("abierto"))
bien(not r.aceptada and "«Abierto»" in r.motivo, "un visto bueno sobre un caso que no lo espera: dice dónde está")
r = paso("ajustado_sic", "2", caso(), m2.Estado("abierto"), {"documento": "1"}, DOC_BIEN)
bien(not r.aceptada and "firmas" in r.motivo, "«Ajustado en el SIC» sin las firmas: no entra")
bien(m2._id(6.0) == "6" and m2._id(" a11 ") == "A11", "los números de usuario se leen como los escribe el WMS")

# ── 7. Quién puede qué (bloque 4, pieza 4.2, 08/12/2026) ────────────────────
# Dirección, 07/12/2026: «El cierre publica quién puede qué: sí.» Lo publicado sale de decidir() y nada más: cada acción
# publicada la aceptaría el motor, y lo que no se publica lo rechazaría.
print("== 7. Quién puede qué (lo que el cierre publica para los botones)")
import m2_escalera as ME     # noqa: E402  (solo la Posicion de la escalera; no toca la base)

R = ["recontar", "justificar", "ajustar"]
bien(m2.puede(caso(), m2.Estado()) == {"2021": R, "2": ["investigar"]},
     "abierto: el dueño recuenta, justifica o pide el ajuste; el Coordinador puede investigar (%r)" % m2.puede(caso(), m2.Estado()))
bien(m2.puede(caso(), m2.Estado("justificacion", justifico="2021")) == {"2": ["aprobar", "devolver"]},
     "justificado por el dueño: solo el Coordinador aprueba o devuelve")
bien(m2.puede(caso(dueno="2"), m2.Estado("justificacion", justifico="2")) == {"1": ["aprobar", "devolver"]},
     "si justificó el Coordinador (un caso suyo), aprueba el otro Admin, nunca él")
bien(m2.puede(caso(), m2.Estado("ajuste_visto_bueno")) == {"2021": ["visto_bueno", "devolver"]}, "en visto bueno: el Encargado de Almacén")
bien(m2.puede(caso(), m2.Estado("ajuste_segunda_firma")) == {"A11": ["firmar", "devolver"]}, "en segunda firma: el titular")
bien(m2.puede(caso(contaron=["A11"]), m2.Estado("ajuste_segunda_firma")) == {"10": ["firmar", "devolver"]},
     "si el titular contó la línea, firma el alterno")
bien(m2.puede(caso(), m2.Estado("ajuste_firmado")) == {"2": ["ajustado_sic"]}, "firmado: «Ajustado en el SIC» quien registra")
bien(m2.puede(caso(contaron=["2"]), m2.Estado("ajuste_firmado")) == {"32": ["ajustado_sic"]},
     "si quien registra contó la línea, registra su alterno")
bien(m2.puede(caso(), m2.Estado("en_investigacion")) == {"2": ["causa_encontrada", "perdida_confirmada"]}, "en investigación: el Coordinador")
bien(m2.puede(caso(), m2.Estado("ajustado")) == {} and m2.puede(caso(en_espera=True), m2.Estado()) == {}
     and m2.puede(caso(abierto=False), m2.Estado()) == {},
     "terminado, en espera de política o ya cerrado: nadie puede nada")

sube4 = ME.Posicion("nivel", 4, "2", actuan=("2021", "2"))
bien(m2.puede(caso(), m2.Estado(), sube4) == {"2021": R, "2": R + ["investigar", "devolver_plazo"]},
     "subió al Coordinador: él hace lo del dueño, puede investigar o devolverlo con plazo nuevo; el dueño sigue pudiendo")
sube5 = ME.Posicion("nivel", 5, "A11", actuan=("2021", "A11"))
bien(m2.puede(caso(nivel5="A11"), m2.Estado(), sube5) == {"2021": R, "A11": R + ["tomar", "devolver_plazo"], "2": ["investigar"]},
     "subió al nivel 5: lo toma o lo devuelve con plazo nuevo, y tiene los botones del dueño")
tomado = ME.Posicion("tomado", 5, "A11", actuan=("A11",))
bien(m2.puede(caso(nivel5="A11"), m2.Estado(), tomado) == {"A11": R, "2": ["investigar"]},
     "lo tomó el nivel 5: ahora es el dueño; el dueño de antes ya no")
vencida = ME.Posicion("firma", 0, "10", vencio=True, alterno="10")
bien(m2.puede(caso(), m2.Estado("ajuste_segunda_firma"), vencida) == {"10": ["firmar", "devolver"], "A11": ["firmar", "devolver"]},
     "la firma vencida pasa al alterno, y el titular todavía puede")
rezago = ME.Posicion("rezago", 3, "2021", actuan=("2021",))
bien(m2.puede(caso(), m2.Estado(), rezago) == {"2021": R, "2": ["investigar"]}, "el rezago sigue con su dueño (no sube)")

# Todo lo publicado lo aceptaría el motor, y nada de lo que no se publica.
escenarios = [(caso(), m2.Estado(), None), (caso(), m2.Estado("justificacion", justifico="2021"), None),
              (caso(dueno="2"), m2.Estado("justificacion", justifico="2"), None), (caso(), m2.Estado("ajuste_visto_bueno"), None),
              (caso(contaron=["A11", "2"]), m2.Estado("ajuste_segunda_firma"), None), (caso(), m2.Estado("ajuste_firmado"), None),
              (caso(contaron=["2"]), m2.Estado("ajuste_firmado"), None), (caso(), m2.Estado("en_investigacion"), None),
              (caso(), m2.Estado(), sube4), (caso(nivel5="A11"), m2.Estado(), sube5), (caso(nivel5="A11"), m2.Estado(), tomado),
              (caso(), m2.Estado("ajuste_segunda_firma"), vencida), (caso(), m2.Estado(), rezago), (caso(dueno=""), m2.Estado(), None),
              (caso(encargado="", nivel4=""), m2.Estado("ajuste_visto_bueno"), None)]
mal = []
for c, e, esc in escenarios:
    p = m2.puede(c, e, esc)
    for u in m2._candidatos(c, e, esc) + ["ZZZ", "2022"]:
        for a in m2.ACCIONES:
            r = m2.decidir(a, u, m2._MUESTRA, c, e, DOC_BIEN, esc=esc)
            if bool(r.aceptada) != (a in p.get(u, [])):
                mal.append((e.estado, esc.paso if esc else "-", u, a, r.aceptada))
bien(not mal, "en %d escenarios: cada acción publicada la acepta el motor, y cada una que no, la rechaza (%r)" % (len(escenarios), mal[:3]))
bien(all(set(v) <= set(m2.ACCIONES) and v == [a for a in m2.ACCIONES if a in v] for c, e, esc in escenarios for v in m2.puede(c, e, esc).values()),
     "solo nombres de acción, siempre en el mismo orden; sin montos (solo números de usuario)")
bien("2022" not in m2.puede(caso(), m2.Estado()) and m2.puede(caso(dueno=""), m2.Estado()) == {"2": ["investigar"]},
     "quien contó no aparece por haber contado; un caso sin dueño en la tabla: solo el Coordinador puede investigar")

print()
if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
