# Etapa 6, F4 · El cierre diario, la semana y el mes: ejemplo

Escrito por `cierre_semanal/banco_cierre_diario.py --ejemplos` con su día sintético (miércoles 18/11/2026, proveedores inventados). Es el texto tal como llega a Telegram (las etiquetas `<b>` son negrita). Ninguno suena ni lleva botones.

La página «Recepción» de los PDF gerenciales con ese mismo día: [ejemplo-pagina-recepcion.png](ejemplo-pagina-recepcion.png).

## Cierre del día · control (Admin / auditor, 18:10)

```
<b>Cierre del día · control</b> · mié 18/11
🔴 3 críticos · 🟡 2 observaciones de recepción
🔴 <b>Entrada pendiente, vencida</b> · R04
• PROVEEDOR ORIENTE · almacén 101 · H47-0006
🔴 <b>Conteo corregido</b> · R17
• PROVEEDOR ROBLE · almacén 101 · H47-0003
• PROVEEDOR ROBLE · almacén 101 · H47-0004
🟡 <b>Confirmó quien contó</b> · R23
✓ PROVEEDOR ORIENTE · almacén 101 · H47-0010
🟡 <b>Chofer se negó a firmar</b> · R24
• PROVEEDOR CIBAO · almacén 101 · H47-0005
Modo prueba (no cuenta): 1 · Misma persona
Conteos previos descartados: 1 (el stock del SIC cambió 1)
Avisos sin respuesta: 1 · Avisos fallidos: 1
Siguen abiertos de antes: 1 crítico
```

## Cierre del día · recepción (Gerencial, 18:10)

```
<b>Cierre del día · recepción</b> · mié 18/11
<b>Cómo cerró</b>
• 4 recepciones · 101: 3 · 202: 1
• Incompletas: 2 · faltó RD$ 24,035 · PROVEEDOR ROBLE
• Diferencias confirmadas: 2 · RD$ 7,450
• Camión en patio: mediana 1 h 10 min · máximo 2 h 30 min · 1 sin salida
<b>Decisiones para usted</b>
• 2 ajustes por aprobar · RD$ 20,750
• Incompletas repetidas: PROVEEDOR ROBLE (4 en 30 días)
• 1 investigación vencida
<b>Lo que viene</b>
• Jue 19/11: 3 camiones esperados · 101: 2 · 202: 1
• 3 OC atrasadas de 2 proveedores · 1 OC con saldo pendiente
```

## La semana (Admin / auditor, el lunes)

```
<b>Recepción · semana 47 (16/11 al 22/11) · control</b>
• Cuadre a la primera: 80 % (8 de 10 líneas)
• Recuentos: 20 por cada 100 líneas · 1 confirmó la diferencia
• Diferencias por motivo: Error de despacho 1 · sin decidir 1
• Tiempo de respuesta: mediana 10 min · 9 de cada 10 en 30 min o menos · 3 avisos
• Entradas tardías: 1 de 7 recepciones (más de 2 días hábiles)
```

## La semana (Gerencial, el lunes)

```
<b>Recepción · semana 47 (16/11 al 22/11)</b>
• 7 recepciones · ▲ 5 vs. la semana anterior
• Incompletas: 3 · faltó RD$ 25,535 · ▲ RD$ 22,535 vs. la semana anterior
• Diferencias confirmadas: 2 · RD$ 7,450 · ▲ RD$ 7,450 vs. la semana anterior
• Camión en patio: mediana 1 h 10 min · máximo 2 h 30 min · 1 sin salida
• Decisiones pendientes hoy: 2 ajustes por aprobar · 1 proveedor con incompletas repetidas · 1 investigación vencida
• 3 OC atrasadas de 2 proveedores
```

## El mes (Gerencial, el primer día hábil)

```
<b>Recepción · noviembre de 2026</b>
• 11 recepciones · ▲ 8 vs. octubre
• Incompletas: 6 · faltó RD$ 30,535 · ▲ RD$ 29,535 vs. octubre
• Diferencias confirmadas: 2 · RD$ 7,450 · ▲ RD$ 7,450 vs. octubre
• Camión en patio: mediana 1 h 10 min · máximo 2 h 30 min · 1 sin salida
• Decisiones pendientes hoy: 2 ajustes por aprobar · 1 proveedor con incompletas repetidas · 2 investigaciones vencidas
• 5 OC atrasadas de 2 proveedores
```

En el cierre de control, cada bandera de una recepción lleva además el enlace «ver» a su expediente (de un solo uso, 24 horas); aquí va sin él.
