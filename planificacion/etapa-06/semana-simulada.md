# Etapa 6 · Una semana simulada del bot de auditoría

Lo genera `cierre_semanal/banco_semana_auditoria.py` con el bot de verdad (`bot_auditoria.correr`) y un n8n de mentira. No se edita a mano: si cambia, cambió lo que el bot manda.

- **La semana:** del lunes 16 al viernes 20 de noviembre de 2026, seis vueltas por día (08:05, 10:05, 12:05, 14:05, 16:05 y la del cierre, 18:10).
- **Con el bot prendido**, sin marcha blanca y con la transición terminada: todo lo cubre el bot de auditoría.
- **Las personas:** un Admin / auditor, una persona de Gerencia, Compras del 101 y 202, y Compras del 203.

## Cuántos mensajes recibe cada quien

Cada celda dice los mensajes de ese día y, entre paréntesis, cuántos suenan.

| Rol | Lunes | Martes | Miércoles | Jueves | Viernes | La semana | Suenan |
|---|---|---|---|---|---|---|---|
| Admin / auditor | 4 (1) | 3 (1) | 2 (1) | 5 (2) | 2 (1) | **16** | **6** |
| Gerencia | 2 (0) | 2 (1) | 2 (1) | 1 (0) | 1 (0) | **8** | **2** |
| Compras (101 y 202) | — | — | 1 (1) | 1 (1) | 1 (1) | **3** | **3** |
| Compras (203) | — | — | — | — | — | **0** | **0** |

- En total salieron **27 mensajes** en la semana y **11 sonaron**.
- En el peor día, a una misma persona le sonaron **2**.
- El lunes, el Admin y Gerencia reciben además el informe de la semana anterior (sin sonido); el de esta semana les llega el lunes siguiente a las 08:05.

## Por tipo de mensaje

| Mensaje | Para | Cuántos | Suena |
|---|---|---|---|
| La semana anterior · control | Admin / auditor | 1 | no |
| La semana anterior · recepción | Gerencia | 1 | no |
| Bandera crítica | Admin / auditor | 6 | sí |
| Diferencias por decidir | Admin / auditor | 2 | no |
| Cierre del día · control | Admin / auditor | 5 | no |
| Cierre del día · recepción | Gerencia | 5 | no |
| Investigación abierta | Admin / auditor | 1 | no |
| Aprobar ajuste | Gerencia | 1 | sí |
| Recordatorio: aprobar ajuste | Gerencia | 1 | sí |
| Entrada pendiente en el SIC | Compras (101 y 202) | 3 | sí |
| Investigación: vence mañana | Admin / auditor | 1 | no |

## Vuelta por vuelta: lo que había pasado y lo que hizo el bot

Solo las vueltas en que pasó algo. Los dos cierres de las 18:10 van aparte, abajo.

| Vuelta | Lo que había pasado desde la anterior | Lo que hizo el bot |
|---|---|---|
| lunes 10:05 | 09:40 · Factura repetida en REC-S-1 (R16, crítica) | Bandera crítica a Admin 🔔 |
| lunes 12:05 | 11:00 · REC-S-2 con 2 diferencias por decidir | Diferencias por decidir a Admin |
| lunes 16:05 | 15:00 · Confirmó la llegada quien la contó (R23, observación) | Nada: es una observación y va en el cierre de control de las 18:10 |
| martes 10:05 | 09:00 · El Admin toca [Revisado] en la factura repetida; 09:30 · Se deciden las diferencias de REC-S-2; 10:00 · Se abre una investigación (vence el viernes) | Investigación abierta a Admin; edita «Bandera crítica» → «revisado por Raúl Patrón»; edita «Diferencias por decidir» → «decididas» |
| martes 12:05 | 10:30 · Se propone un ajuste que necesita a gerencia | Aprobar ajuste a Gerencia 🔔 |
| martes 14:05 | 14:00 · Conteo corregido en REC-S-3 (R17, crítica) | Bandera crítica a Admin 🔔 |
| martes 16:05 | 16:00 · Conduce sin firma del chofer (R24, observación) | Nada: es una observación y va en el cierre de control de las 18:10 |
| miércoles 08:05 | 08:00 · REC-S-3 lleva 2 días hábiles sin entrada en el SIC | Recordatorio: aprobar ajuste a Gerencia 🔔; Entrada pendiente en el SIC a Compras 🔔 |
| miércoles 12:05 | 11:00 · Gerencia aprueba el ajuste | edita «Aprobar ajuste» → «aprobado»; edita «Recordatorio: aprobar ajuste» → «aprobado» |
| miércoles 14:05 | 13:00 · Ajuste registrado sin referencia del SIC (R20, crítica) | Bandera crítica a Admin 🔔 |
| miércoles 16:05 | 15:00 · Diferencias menores acumuladas de un producto (R26, observación) | Nada: es una observación y va en el cierre de control de las 18:10 |
| jueves 08:05 | Nada nuevo: le tocaba por el calendario | Investigación: vence mañana a Admin; Entrada pendiente en el SIC a Compras 🔔; borra el mensaje de ayer de Compras |
| jueves 10:05 | 09:00 · La misma persona contó y recontó (R18, crítica); 09:30 · Se pone la referencia al ajuste: la R20 se cierra | Bandera crítica a Admin 🔔; edita «Bandera crítica» → «resuelto» |
| jueves 12:05 | 11:00 · REC-S-4 con 1 diferencia por decidir; 12:00 · La entrada de REC-S-3 pasó su plazo (R04 vencida, crítica) | Bandera crítica a Admin 🔔; Diferencias por decidir a Admin |
| jueves 16:05 | 15:00 · Un camión lleva horas en el patio (R25, observación) | Nada: es una observación y va en el cierre de control de las 18:10 |
| viernes 08:05 | Nada nuevo: le tocaba por el calendario | Entrada pendiente en el SIC a Compras 🔔; borra el mensaje de ayer de Compras |
| viernes 10:05 | 09:00 · Una diferencia de REC-S-4 sigue sin decidir (R21, observación); 10:00 · Compras registra la entrada de REC-S-3 con su referencia | edita «Bandera crítica» → «resuelto»; edita «Entrada pendiente en el SIC» → «en el SIC por la referencia» |
| viernes 12:05 | 11:00 · El ajuste cita una entrada que no existe en el SIC (R12, crítica) | Bandera crítica a Admin 🔔 |
| viernes 16:05 | 15:00 · Se cierra la investigación | edita «Investigación abierta» → «cerrada»; edita «Investigación: vence mañana» → «cerrada» |

- 🔔 = suena. Lo demás llega en silencio.
- Cada día a las 18:10 salen además el cierre de control (Admin) y el cierre de recepción (Gerencia), sin sonido.
- Las observaciones (R21, R23, R24, R25, R26) no llegan como mensaje: van como línea del cierre de control de su día.

## Cómo quedó el viernes

- **Cerrados y editados (8):** Aprobar ajuste → «aprobado»; Bandera crítica → «resuelto»; Bandera crítica → «revisado por Raúl Patrón»; Diferencias por decidir → «decididas»; Investigación abierta → «cerrada»; Investigación: vence mañana → «cerrada»; Recordatorio: aprobar ajuste → «aprobado».
- **Siguen abiertos (4):** las banderas de R17, R18 y R12, y las diferencias de REC-S-4. Su mensaje queda como salió hasta que el caso se cierre.
- **Compras:** tres mensajes en tres días por la misma entrada; el de ayer se borra cada mañana y el último quedó «en el SIC por la referencia».
