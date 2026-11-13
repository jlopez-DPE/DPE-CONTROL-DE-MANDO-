# ¿Dónde aparecerían hoy los hallazgos de las reglas de recepción? · 10/11/2026 12:25

Con `salidas_reglas_nuevas.py`: en la base del cierre, dentro de una transacción que se deshizo al final, un hallazgo sintético de cada tipo nuevo (no heredado, del 101, de hace una hora). Se armó cada salida antes y después y se compararon. No se mandó nada.

El escalamiento por nivel está apagado (`escalamiento.avisar_desde_nivel` = 0); `pulso.enviar` = 0 y `cierre.mensaje` = 0: hoy sale solo el paquete del bot y los PDF de las 18:10.

| Regla | Sev. | Tipo | Dónde aparece | Si envejece (escalamiento) |
|---|---|---|---|---|
| R16 | B | FACTURA REPETIDA EN EL SERVICIO | paquete (botones: nuevos) | apagado |
| R16 | B | FACTURA REPETIDA EN EL SIC | paquete (botones: nuevos) | apagado |
| R17 | B | CONTEO CORREGIDO | paquete (botones: nuevos) | apagado |
| R18 | B | MISMA PERSONA | paquete (botones: nuevos) | apagado |
| R18 | A | MISMA PERSONA · MODO PRUEBA | en ninguna | apagado |
| R19 | B | INVESTIGACIÓN VENCIDA | paquete (botones: nuevos) | apagado |
| R20 | B | AJUSTE SIN REFERENCIA | paquete (botones: nuevos) | apagado |
| R21 | A | DIFERENCIA SIN DECIDIR | paquete (botones: nuevos) | apagado |
| R22 | A | AJUSTE SIN APROBAR | paquete (botones: nuevos) | apagado |
| R23 | A | CONFIRMÓ QUIEN CONTÓ | paquete (botones: nuevos) | apagado |
| R24 | A | CHOFER SE NEGÓ A FIRMAR | paquete (botones: nuevos) | apagado |
| R25 | A | CAMIÓN EN PATIO | paquete (botones: nuevos) | apagado |
| R26 | A | MENORES ACUMULADAS | paquete (botones: nuevos) | apagado |
| R04 | B | ENTRADA DISTINTA DE LO RECIBIDO | paquete (botones: compras, nuevos, top) | apagado |
| R04 | A | ENTRADA PENDIENTE | paquete (botones: compras, nuevos) | apagado |
| R04 | B | ENTRADA PENDIENTE, VENCIDA | paquete (botones: compras, nuevos, top) | apagado |
| R08 | A | NEGATIVO AL CONTAR | paquete (botones: extranos, nuevos) | apagado |
| R12 | B | REFERENCIA QUE NO EXISTE | paquete (botones: conteos, nuevos) | apagado |

## Lo que cambia en cada salida (además de que aparezcan)

**PDF gerencial del día** (8 líneas)
    -     Desde el 07/11 no hubo pérdida nueva. Apareció  RD$ 400k  a vigilar en 4 casos. Se resolvieron o dejaron de verse 46 casos, por RD$ 91k. Lo del día: lo qu
    +     Desde el 07/11 no hubo pérdida nueva. Apareció  RD$ 400k  a vigilar en 7 casos. Se resolvieron o dejaron de verse 46 casos, por RD$ 91k. Lo del día: lo qu
    -     Pérdida de hoy  RD$ 0  ningún faltante nuevo ni ajuste sin justificar    Nuevo a vigilar  RD$ 400k  4 casos · todavía no es pérdida    Resuelto hoy  RD$ 9
    +     Pérdida de hoy  RD$ 0  ningún faltante nuevo ni ajuste sin justificar    Nuevo a vigilar  RD$ 400k  7 casos · todavía no es pérdida    Resuelto hoy  RD$ 9
    -     Lo nuevo a vigilar  · nació desde el 07/11, sigue abierto y todavía no es pérdida      Qué  Monto       Recepción del WMS esperando la entrada de Compras 
    +     Lo nuevo a vigilar  · nació desde el 07/11, sigue abierto y todavía no es pérdida      Qué  Monto       Recepción del WMS esperando la entrada de Compras 
    -    Lo acumulado  · aparte de lo del día: lo que sigue abierto, de cualquier fecha     Pérdida abierta  RD$ 801k  67 casos    A vigilar  RD$ 6.83 M  90 casos  
    +    Lo acumulado  · aparte de lo del día: lo que sigue abierto, de cualquier fecha     Pérdida abierta  RD$ 801k  67 casos    A vigilar  RD$ 6.83 M  93 casos  

**cierre de las 18:10 (texto, apagado)** (8 líneas)
    -🔴 Casos críticos:  128 
    +🔴 Casos críticos:  137 
    -🟡 Observaciones:  107 
    -Desde que empezó el día: 🆕 6 nuevos · ✅ 18 resueltos
    +🟡 Observaciones:  115 
    +Desde que empezó el día: 🆕 23 nuevos · ✅ 18 resueltos
    -🔴  101+102  · 63 críticos · 💸 RD$ 5,693 · 51 con +72 h
    +🔴  101+102  · 72 críticos · 💸 RD$ 5,693 · 51 con +72 h

**paquete todos/almacenes** (2 líneas)
    -   🔴 63 críticos · 🟡 39 observaciones
    +   🔴 72 críticos · 🟡 47 observaciones

**paquete todos/compras** (4 líneas)
    - Pendiente en la semana : 🔴 35 · 🟡 30
    + Pendiente en la semana : 🔴 37 · 🟡 31
    - 65 casos en 214 renglones 
    + 68 casos en 217 renglones 

**paquete todos/compras#10** (20 líneas)
    +
    +🟡  FUNDAS #4 40X100 LIN - FARDOS 
    +Compras todavía no cierra la recepción (0 días).
    + alm 101 · 1471 · Recepción REC-20261106-1240-217 · H45-0017 
    +👁 RD$ 101,441 · clase B
    +
    +🟡  BANDEJAS NEGRA SIN DIVISION (S/D) - 2X100 PF - FARDOS 
    +Compras todavía no cierra la recepción (2 días).
    + alm 101 · 001003010019 · Recepción REC-20261104-1114-191 · H45-0018 
    +👁 RD$ 25,231 · clase B
    -🟡  Recepción REC-20261029-1036-388  — 7 renglones
    -Ej.: Logística no ha confirmado lo recibido.
    - alm 203 · R04 
    -clase A · ⏰ +72 h
    … 6 más

**paquete todos/compras#11** (20 líneas)
    +
    +🟡  Recepción REC-20261029-1036-388  — 7 renglones
    +Ej.: Logística no ha confirmado lo recibido.
    + alm 203 · R04 
    +clase A · ⏰ +72 h
    +
    +🟡  Recepción REC-20261002-1032-317  — 6 renglones
    +Ej.: Logística no ha confirmado lo recibido.
    + alm 101 · R04 
    +clase A · ⏰ +72 h
    -🟡  Recepción REC-20261006-1253-746  — 4 renglones
    -Ej.: Logística no ha confirmado lo recibido.
    - alm 101 · R04 
    -clase A · ⏰ +72 h
    … 6 más

**paquete todos/compras#12** (22 líneas)
    +
    +🟡  Recepción REC-20261006-1253-746  — 4 renglones
    +Ej.: Logística no ha confirmado lo recibido.
    + alm 101 · R04 
    +clase A · ⏰ +72 h
    +
    +🟡  Recepción REC-20261015-0856-275  — 4 renglones
    +Ej.: Logística no ha confirmado lo recibido.
    + alm 101 · R04 
    +clase A · ⏰ +72 h
    -🟡  PLATOS #6 40X25 PF - FARDOS 
    -Logística no ha confirmado lo recibido.
    - alm 101 · 1601 · Recepción REC-20261005-1127-16 · H41-0008 
    -clase B · ⏰ +72 h
    … 8 más

**paquete todos/compras#9** (18 líneas)
    +
    +🔴  Recepción REC-PRUEBA-14 
    +MARCA14 ENTRADA DISTINTA DE LO RECIBIDO
    + alm 101 · H46-0049 
    +
    +🔴  Recepción REC-PRUEBA-16 
    +MARCA16 ENTRADA PENDIENTE, VENCIDA
    + alm 101 · H46-0051 
    -🟡  FUNDAS #4 40X100 LIN - FARDOS 
    -Compras todavía no cierra la recepción (0 días).
    - alm 101 · 1471 · Recepción REC-20261106-1240-217 · H45-0017 
    -👁 RD$ 101,441 · clase B
    -
    -🟡  BANDEJAS NEGRA SIN DIVISION (S/D) - 2X100 PF - FARDOS 
    … 4 más

**paquete todos/conteos** (4 líneas)
    - Pendiente en la semana : 🔴 59 · 🟡 50
    + Pendiente en la semana : 🔴 60 · 🟡 50
    -Página 1 de 6 · toca ➕ Más para seguir
    +Página 1 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#2** (4 líneas)
    -🔢  CONTEOS  · mar 10/11 — página 2 de 6
    +🔢  CONTEOS  · mar 10/11 — página 2 de 7
    -Página 2 de 6 · toca ➕ Más para seguir
    +Página 2 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#3** (4 líneas)
    -🔢  CONTEOS  · mar 10/11 — página 3 de 6
    +🔢  CONTEOS  · mar 10/11 — página 3 de 7
    -Página 3 de 6 · toca ➕ Más para seguir
    +Página 3 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#4** (11 líneas)
    -🔢  CONTEOS  · mar 10/11 — página 4 de 6
    +🔢  CONTEOS  · mar 10/11 — página 4 de 7
    -🟡  ENVASES PLAST. SOUFFLE 4 Oz 20X125 - CAJAS 
    -El conteo del 09/10 quedó cerrado con ajuste, con +1 de diferencia. Contado 3 veces desde CIC-20261005-1014: +5 ? +1 ? +1 (igual). Nadie lo ajustó en el ERP ni
    - alm 101 · 1263 · Conteo RCT-20261009-1146-407 · H41-0131 
    -💰 RD$ 3,366 · clase B · ⏰ +72 h
    +🔴  Recepción REC-PRUEBA-18 
    +MARCA18 REFERENCIA QUE NO EXISTE
    + alm 101 · H46-0053 
    -Página 4 de 6 · toca ➕ Más para seguir
    +Página 4 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#5** (14 líneas)
    -🔢  CONTEOS  · mar 10/11 — página 5 de 6
    +🔢  CONTEOS  · mar 10/11 — página 5 de 7
    +
    +🟡  ENVASES PLAST. SOUFFLE 4 Oz 20X125 - CAJAS 
    +El conteo del 09/10 quedó cerrado con ajuste, con +1 de diferencia. Contado 3 veces desde CIC-20261005-1014: +5 ? +1 ? +1 (igual). Nadie lo ajustó en el ERP ni
    + alm 101 · 1263 · Conteo RCT-20261009-1146-407 · H41-0131 
    +💰 RD$ 3,366 · clase B · ⏰ +72 h
    -🟡  VASOS FOAM #16 20X25 PF - CAJAS 
    -El conteo del 15/10 quedó cerrado con ajuste, con -0.05 de diferencia. Nadie lo ajustó en el ERP ni lo volvió a contar. Residuo: menos de una unidad y de RD$ 5
    - alm 101 · 001002020009 · Recepción REC-20261015-0856-275 · H42-0024 
    -💸 RD$ 66 · clase A · ⏰ +72 h
    -
    -Página 5 de 6 · toca ➕ Más para seguir
    +Página 5 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#6** (13 líneas)
    -🔢  CONTEOS  · mar 10/11 — página 6 de 6
    +🔢  CONTEOS  · mar 10/11 — página 6 de 7
    +
    +🟡  VASOS FOAM #16 20X25 PF - CAJAS 
    +El conteo del 15/10 quedó cerrado con ajuste, con -0.05 de diferencia. Nadie lo ajustó en el ERP ni lo volvió a contar. Residuo: menos de una unidad y de RD$ 5
    + alm 101 · 001002020009 · Recepción REC-20261015-0856-275 · H42-0024 
    +💸 RD$ 66 · clase A · ⏰ +72 h
    -🟡  Conteo RCT-20261106-1829-16 
    -El conteo sigue en estado Abierto desde el 06/11.
    - alm 203 · H45-0047 
    -
    -Página 6 de 6 · fin de la lista
    +Página 6 de 7 · toca ➕ Más para seguir

**paquete todos/conteos#7** (8 líneas)
    +🔢  CONTEOS  · mar 10/11 — página 7 de 7
    +🟡  Conteo RCT-20261106-1829-16 
    +El conteo sigue en estado Abierto desde el 06/11.
    + alm 203 · H45-0047 
    +
    +Página 7 de 7 · fin de la lista
    +
    + Datos: ERP 12:22 · WMS 12:13 

**paquete todos/extranos** (3 líneas)
    +• Saldo negativo al corte:  1 
    - Pendiente en la semana : 🔴 22 · 🟡 10
    + Pendiente en la semana : 🔴 22 · 🟡 11

**paquete todos/extranos#7** (4 líneas)
    +🟡  Recepción REC-PRUEBA-17 
    +MARCA17 NEGATIVO AL CONTAR
    + alm 101 · H46-0052 
    +

**paquete todos/nuevos** (27 líneas)
    - Nacieron y siguen abiertos : 🔴 2 · 🟡 4
    + Nacieron y siguen abiertos : 🔴 11 · 🟡 12
    - 6 casos en 12 renglones 
    + 23 casos en 29 renglones 
    -🟡  Recepción REC-20261106-1826-632  — 4 renglones
    -Ej.: Compras todavía no cierra la recepción (4 días).
    - alm 203 · R04 
    -👁 RD$ 299,066 · clase B
    +🔴  Recepción REC-PRUEBA-01 
    +MARCA01 FACTURA REPETIDA EN EL SERVICIO
    + alm 101 · H46-0036 
    -🟡  Envío 10102834  — 4 renglones
    -Ej.: Envío cerrado sin reverso (envío 10102834 del 10/11, Completado).
    - alm 203 · R05 
    … 13 más

**paquete todos/nuevos#2** (26 líneas)
    -🆕  HALLAZGOS NUEVOS  · hoy, mar 10/11 — página 2 de 2
    +🆕  HALLAZGOS NUEVOS  · hoy, mar 10/11 — página 2 de 5
    -🟡  Conteo RCT-20261106-1829-16 
    -El conteo sigue en estado Abierto desde el 06/11.
    - alm 203 · H45-0047 
    +🔴  Recepción REC-PRUEBA-04 
    +MARCA04 MISMA PERSONA
    + alm 101 · H46-0039 
    -Página 2 de 2 · fin de la lista
    +🔴  Recepción REC-PRUEBA-06 
    +MARCA06 INVESTIGACIÓN VENCIDA
    + alm 101 · H46-0041 
    +
    +🔴  Recepción REC-PRUEBA-07 
    … 12 más

**paquete todos/nuevos#3** (27 líneas)
    +🆕  HALLAZGOS NUEVOS  · hoy, mar 10/11 — página 3 de 5
    +🔴  Recepción REC-PRUEBA-18 
    +MARCA18 REFERENCIA QUE NO EXISTE
    + alm 101 · H46-0053 
    +
    +🟡  Recepción REC-20261106-1826-632  — 4 renglones
    +Ej.: Compras todavía no cierra la recepción (4 días).
    + alm 203 · R04 
    +👁 RD$ 299,066 · clase B
    +
    +🟡  Envío 10102834  — 4 renglones
    +Ej.: Envío cerrado sin reverso (envío 10102834 del 10/11, Completado).
    + alm 203 · R05 
    +👁 RD$ 3,012 · clase A
    … 13 más

**paquete todos/nuevos#4** (24 líneas)
    +🆕  HALLAZGOS NUEVOS  · hoy, mar 10/11 — página 4 de 5
    +🟡  Recepción REC-PRUEBA-08 
    +MARCA08 DIFERENCIA SIN DECIDIR
    + alm 101 · H46-0043 
    +
    +🟡  Recepción REC-PRUEBA-09 
    +MARCA09 AJUSTE SIN APROBAR
    + alm 101 · H46-0044 
    +
    +🟡  Recepción REC-PRUEBA-10 
    +MARCA10 CONFIRMÓ QUIEN CONTÓ
    + alm 101 · H46-0045 
    +
    +🟡  Recepción REC-PRUEBA-11 
    … 10 más

**paquete todos/nuevos#5** (16 líneas)
    +🆕  HALLAZGOS NUEVOS  · hoy, mar 10/11 — página 5 de 5
    +🟡  Recepción REC-PRUEBA-13 
    +MARCA13 MENORES ACUMULADAS
    + alm 101 · H46-0048 
    +
    +🟡  Recepción REC-PRUEBA-15 
    +MARCA15 ENTRADA PENDIENTE
    + alm 101 · H46-0050 
    +
    +🟡  Recepción REC-PRUEBA-17 
    +MARCA17 NEGATIVO AL CONTAR
    + alm 101 · H46-0052 
    +
    +Página 5 de 5 · fin de la lista
    … 2 más

**paquete todos/resumen** (4 líneas)
    -🔴 128 críticos · 🟡 107 observaciones
    +🔴 137 críticos · 🟡 115 observaciones
    -Desde que empezó el día: 🆕 6 nuevos · ✅ 18 resueltos
    +Desde que empezó el día: 🆕 23 nuevos · ✅ 18 resueltos

**paquete todos/semana** (8 líneas)
    -🔴 Casos críticos:  128 
    +🔴 Casos críticos:  137 
    -🟡 Observaciones:  107 
    -Desde que empezó el día: 🆕 6 nuevos · ✅ 18 resueltos
    +🟡 Observaciones:  115 
    +Desde que empezó el día: 🆕 23 nuevos · ✅ 18 resueltos
    -🔴  101+102  · 63 críticos · 💸 RD$ 5,693 · 51 con +72 h
    +🔴  101+102  · 72 críticos · 💸 RD$ 5,693 · 51 con +72 h

**paquete todos/tipos** (34 líneas)
    +🔴  Ajuste sin referencia  · R20
    +   1 caso
    +🔴  Conteo corregido  · R17
    +   1 caso
    +🔴  Entrada distinta de lo recibido  · Compras
    +   1 caso
    +🔴  Entrada pendiente, vencida  · Compras
    +   1 caso
    +🔴  Factura repetida en el servicio  · R16
    +   1 caso
    +🔴  Factura repetida en el sic  · R16
    +   1 caso
    +🔴  Investigación vencida  · R19
    +   1 caso
    … 20 más

**paquete todos/top#12** (2 líneas)
    -… y 51 casos más que no caben aquí.
    +… y 53 casos más que no caben aquí.

Sin cambios: PDF gerencial de la semana en curso, PDF gerencial del mes en curso, PDF operativo de la semana en curso, PDF operativo del día.
