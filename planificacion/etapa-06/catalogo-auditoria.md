# Etapa 6 · Catálogo de mensajes del bot de auditoría

Lo genera `cierre_semanal/banco_semana_auditoria.py`: es el texto real que armó `mensajes_auditoria.py` en la semana simulada (`semana-simulada.md`), tal como se lo manda a Telegram. No se edita a mano.

- Los `<b>` y `<a>` son el formato de Telegram: en el teléfono se ven en negrita y como enlace.
- Los nombres, las recepciones y los montos son de la semana simulada.
- Las observaciones (R21 a R26, salvo lo crítico) no tienen mensaje propio: van como línea del cierre de control.
- Las alertas de salud («Falla en recepción», «Sin señal», «El cierre no está corriendo») salen por este mismo bot desde el flujo de salud; sus textos están en `n8n/salud_mensajes.js`.

## Admin / auditor

### Bandera crítica de un hecho

- **Cuándo:** al nacer un hallazgo crítico de R16 (factura repetida), R17 (conteo corregido) o R18 (misma persona).
- **Suena:** sí · **Botones:** [Ver la recepción] [Revisado]
- No se cierra sola: el Admin toca [Revisado] y el mensaje se edita a «✓ revisado por …».

```
🔴 <b>Factura repetida en el servicio</b> · PROVEEDOR ROBLE · almacén 101
Factura repetida en el servicio en REC-S-1 · H47-0001
```

### Bandera crítica que se cierra sola

- **Cuándo:** al nacer un hallazgo crítico de R19, R20, R04 (entrada distinta o vencida) o R12 (referencia que no existe).
- **Suena:** sí · **Botones:** [Ver la recepción]
- Se edita a «✓ resuelto» cuando el caso se cierra.

```
🔴 <b>Ajuste sin referencia</b> · PROVEEDOR CIBAO · almacén 101
Ajuste sin referencia en REC-S-2 · H47-0002
```

### Diferencias por decidir

- **Cuándo:** cuando una recepción tiene diferencias que persisten. Una por recepción, no una por producto.
- **Suena:** no · **Botones:** [Abrir en el WMS]
- Se edita a «✓ decididas» cuando se deciden todas.

```
<b>Diferencias por decidir</b> · PROVEEDOR CIBAO · 2 productos
REC-S-2 · almacén 101
```

### Investigación

- **Cuándo:** al abrirse una investigación.
- **Suena:** no

```
<b>Investigación</b> · PRB-1652 · vence 20/11
REC-S-2 · almacén 101
```

### Investigación: vence mañana

- **Cuándo:** el día hábil anterior al vencimiento, si sigue abierta.
- **Suena:** no

```
<b>Investigación: vence mañana</b> · PRB-1652 · vence 20/11
REC-S-2 · almacén 101
```

### Cierre del día · control

- **Cuándo:** cada día hábil, en la vuelta del cierre (18:10). No se edita después.
- **Suena:** no
- Trae las banderas que nacieron ese día, por tipo, y lo que sigue abierto de antes. Cada bandera lleva su enlace a la recepción.

```
<b>Cierre del día · control</b> · jue 19/11
🔴 2 críticos · 🟡 1 observación de recepción
🔴 <b>Entrada pendiente, vencida</b> · R04
• PROVEEDOR ORIENTE · almacén 202 · H47-0003 · <a href="http://servicio/exp/REC-S-3">ver</a>
🔴 <b>Misma persona</b> · R18
• PROVEEDOR VEGA · almacén 203 · H47-0004 · <a href="http://servicio/exp/REC-S-4">ver</a>
🟡 <b>Camión en patio</b> · R25
• PROVEEDOR NORTE · almacén 101 · H47-0005 · <a href="http://servicio/exp/REC-S-5">ver</a>
Siguen abiertos de antes: 1 crítico · 3 observaciones
```

### La semana anterior · control

- **Cuándo:** el lunes después de las 08:00 (o el primer día que pueda, hasta el viernes).
- **Suena:** no

```
<b>Recepción · semana 47 (16/11 al 22/11) · control</b>
• Sin conteos del estante en la semana.
• Diferencias por motivo: sin decidir 3
• Entradas tardías: 5 de 8 recepciones (más de 2 días hábiles)
```

## Gerencia

### Aprobar ajuste

- **Cuándo:** cuando se propone un ajuste que necesita a gerencia.
- **Suena:** sí · **Botones:** [Abrir en el WMS]
- Se edita a «✓ aprobado» o «✓ rechazado».

```
<b>Aprobar ajuste de RD$ 12,750</b> · PRB-1248
cantidad -12 · lo propuso Santa · REC-S-2
```

### Recordatorio: aprobar ajuste

- **Cuándo:** a la mañana siguiente (día hábil, después de las 08:00), si sigue sin aprobar. Una sola vez.
- **Suena:** sí · **Botones:** [Abrir en el WMS]

```
<b>Recordatorio: Aprobar ajuste de RD$ 12,750</b> · PRB-1248
cantidad -12 · lo propuso Santa · REC-S-2
```

### Cierre del día · recepción

- **Cuándo:** cada día hábil, en la vuelta del cierre (18:10). No se edita después.
- **Suena:** no

```
<b>Cierre del día · recepción</b> · 14/11 al 16/11
<b>Cómo cerró</b>
• 3 recepciones · 101: 2 · 202: 1
• Incompletas: 1 · faltó RD$ 0 · PROVEEDOR CIBAO
• Diferencias confirmadas: 2 · RD$ 480
<b>Decisiones para usted</b>
• Nada espera su decisión.
<b>Lo que viene</b>
• Sin camiones en la agenda del mar 17/11.
• Ninguna OC atrasada
```

### La semana anterior · recepción

- **Cuándo:** el lunes después de las 08:00, con su tendencia contra la semana de antes.
- **Suena:** no

```
<b>Recepción · semana 47 (16/11 al 22/11)</b>
• 8 recepciones · ▲ 6 vs. la semana anterior
• Incompletas: 2 · faltó RD$ 0 · igual que la semana anterior
• Diferencias confirmadas: 3 · RD$ 720 · ▲ RD$ 720 vs. la semana anterior
• Decisiones pendientes hoy: ninguna
```

### El mes anterior · recepción

- **Cuándo:** el primer día hábil del mes (o hasta el día 7).
- **Suena:** no

```
<b>Recepción · noviembre de 2026</b>
• 10 recepciones · ▲ 10 vs. octubre
• Incompletas: 3 · faltó RD$ 0 · igual que octubre
• Diferencias confirmadas: 3 · RD$ 720 · ▲ RD$ 720 vs. octubre
• Decisiones pendientes hoy: ninguna
```

## Compras

### Entrada pendiente en el SIC

- **Cuándo:** a los 2 días hábiles de recibida sin entrada en el SIC, a Compras de ese almacén. Cada día hábil sale uno nuevo y el de ayer se borra.
- **Suena:** sí · **Botones:** [Ver la recepción]
- Se edita cuando la entrada aparece en el SIC («✓ ligada · …» o «✓ en el SIC por la referencia»).

```
<b>Entrada pendiente en el SIC</b> · PROVEEDOR ORIENTE · recibida el 16/11 · almacén 202
Ponga <b>REC-S-3</b> en Referencia de la entrada.
```

## Cuando el caso se cierra

El mensaje se edita: queda su primera línea y cómo se cerró, sin botones.

### Revisado por el Admin

```
<b>Factura repetida en el servicio</b> · PROVEEDOR ROBLE · almacén 101
✓ revisado por Raúl Patrón · 10:05
```

### Resuelto

```
<b>Ajuste sin referencia</b> · PROVEEDOR CIBAO · almacén 101
✓ resuelto · 10:05
```

### Diferencias decididas

```
<b>Diferencias por decidir</b> · PROVEEDOR CIBAO · 2 productos
✓ decididas · 10:05
```

### Ajuste aprobado

```
<b>Aprobar ajuste de RD$ 12,750</b> · PRB-1248
✓ aprobado · 12:05
```

## En marcha blanca

Mientras dure (`auditoria.marcha_blanca_hasta`), todo le llega solo al Admin y cada mensaje dice para quién era.

```
<i>(para Compras: Casandra)</i>
<b>Entrada pendiente en el SIC</b> · PROVEEDOR CIBAO · recibida el 20/11 · almacén 101
Ponga <b>REC-S-8</b> en Referencia de la entrada.
```

## Durante la transición

Lo que todavía avisa el bot de recepción no se repite aquí. El cierre de control lo dice al pie (aquí, con `resumen.diario` y `conteo.corregido` ya cubiertos y `conduce.sin_firma` todavía no).

```
<b>Cierre del día · control</b> · mar 24/11
🔴 1 crítico de recepción
🔴 <b>Conteo corregido</b> · R17
• PROVEEDOR CIBAO · almacén 101 · H47-0006
Siguen abiertos de antes: 3 críticos · 2 observaciones
Fuera de esta lista, todavía por el bot de recepción: R24 (1).
```
