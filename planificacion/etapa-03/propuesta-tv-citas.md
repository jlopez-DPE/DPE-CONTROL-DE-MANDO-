# Propuesta · La pantalla de la TV con citas por proveedor

28/10/2026. Visto bueno el mismo día con las franjas propuestas; **C1 construida el 28/10** (ver `resultados-pruebas.md`). C2 y C3 de esta propuesta se reemplazan por el [plan del corte 3](../etapa-04/plan.md): el aviso «voy de camino» del chofer con el QR de la OC, en vez de citas acordadas en la mini app. Parte del análisis `tiempos-oc-erp-por-proveedor.xlsx` (`tiempos_oc_erp.py`) y de la pantalla que ya existe (`/pantalla/<almacén>-<código>`, corte 1.1, D14).

## 1. Qué cambia y por qué

Hoy la TV muestra la cola (llamado, en atención, en espera) y «Llegadas probables hoy»: las OC abiertas recientes mientras su edad no pase del P75 del proveedor. Esa lista se apoya en la fecha de la OC, y el análisis del 28/10 demostró que **la OC no anuncia la llegada**: el 55% de las OC se registran el mismo día en que entra la mercancía y el 75% en tres días o menos; la factura del proveedor suele ser anterior a la OC. Mostrar «OC de hace 2 días» no le dice al almacén cuándo viene el camión.

Lo que sí es regular es **el día y la hora en que cada proveedor acostumbra llegar**, y eso se puede convertir en una **agenda del día**: a quién se espera, en qué franja, cuánto trae, y en tiempo real quién ya llegó, quién está en atención y quién no vino. Eso es una cita.

La TV pasa de «cola + lista de OC» a **«cola + agenda de hoy»**. Lo demás de la pantalla no cambia: número y hora de los turnos, el llamado con sonido, sin chofer ni placa ni factura.

## 2. Lo que dicen los datos (SIC, DPE, 09/2025–10/2026)

Hora de creación de la recepción en el ERP como hora de llegada (solo las recepciones creadas el día de su fecha: 843).

| Almacén 101 | antes 9 | 9–11 | 11–13 | 13–15 | 15–17 | 17+ |
|---|---|---|---|---|---|---|
| Recepciones | 12 | 63 | 124 | 83 | 181 | 106 |

- El 101 recibe **3.1 camiones por día** en promedio (mediana 2, máximo 13); el 47% de los días llegan 3 o más. El pico es de 15:00 a 17:00 y una de cada seis entradas se registra después de las 17:00.
- **PLASTIFAR** es el 45% de las recepciones del 101 (379): viernes (25%), entre las 12:00 y las 16:00. **GRUPO PPF** jueves 12–16; **COMERCIAL MIDA** viernes 14–17; **MEGAPLAX** y **MEGA PLAX (2)** martes; **INDUSTRIAS NIGUA**, **FUNDAS RODRIGUEZ** y **JUAN B. RODRIGUEZ** lunes; **GRUPO FORMOSA** y **BURDIEZ** viernes; **PAPENOR** miércoles.
- En el 202 PLASTIFAR viene los viernes a las 14:00 y en el 203 los martes a las 11:00: la cita es **por proveedor y almacén**.
- Proveedores **con plazo real** (la OC sí se hace antes): FUNDAS RODRIGUEZ (mediana 11 días), INDUSTRIAS NIGUA (6), PAPENOR y GRUPO FORMOSA (4), INDUSTRIAS LIN (2). Para ellos la OC más su plazo sí anticipa el día.
- **Entregas parciales:** PLASTIFAR trae el 43% de sus OC en más de un viaje y PPF el 34%: la cita es por viaje, no por OC.

Hoja «Día de semana» y «Por proveedor» del Excel para el detalle.

## 3. Qué es una cita

Una cita es **proveedor + almacén + día + franja horaria**, con un origen:

| Origen | De dónde sale | Confianza |
|---|---|---|
| **Acordada** | Compras la registra (el proveedor confirmó día y hora) | alta: es un compromiso |
| **Por OC** | proveedores con plazo real: fecha de la OC + su mediana, con el tramo P25–P75 | media |
| **Habitual** | el patrón del historial: el proveedor viene este día de semana en al menos 1 de cada 3 semanas, en su franja de siempre | orientativa |

Las tres salen en la agenda con su etiqueta. La cumple el **turno del QR**: cuando el chofer del proveedor se registra, la cita pasa a «llegó 14:12» (y «fuera de su franja» si llegó en otra); si termina la franja sin turno, «no vino». Un turno de un proveedor sin cita aparece como «sin cita» en la franja en que llegó.

## 4. La pantalla

```
┌────────────────────────────────────────────────────────────────────────┐
│ Recepción · Almacén 101                                      14:32     │
├──────────────────────────────┬─────────────────────────────────────────┤
│  TURNO LLAMADO   7           │  AGENDA DE HOY · miércoles 28/10        │
│  Pase a recepción            │                                         │
│                              │  10–12  MEGAPLAX        habitual  llegó │
│  En atención                 │                         10:48           │
│   6  desde las 14:05         │  12–14  (libre)                         │
│                              │  14–16  MEGA PLAX (2)   habitual  ● en  │
│  En espera                   │                         atención 14:05  │
│   8  llegó 14:20 · ~14:50    │         PLASTIFAR       acordada  ⏳    │
│   9  llegó 14:31 · ~15:20    │         FUNDAS RODRÍGUEZ por OC   ⏳    │
│                              │  16–17  COMERCIAL MIDA  habitual  ⏳    │
│  Atendidos hoy: 3            │                                         │
│                              │  Mañana: PAPENOR (mié 13–17) · 2 OC     │
├──────────────────────────────┴─────────────────────────────────────────┤
│ ⚠ avisos operativos (como hoy)                                         │
└────────────────────────────────────────────────────────────────────────┘
```

- **Columna izquierda:** la de hoy, sin cambios (llamado, en atención, en espera con hora estimada, atendidos).
- **Agenda de hoy:** las franjas del horario del almacén (`almacenes.json`: apertura–cierre, en tramos de 2 horas y «después del cierre»). En cada franja, los proveedores esperados con su etiqueta de origen (acordada / por OC / habitual), lo que traen cuando hay OC abierta (los productos que ya manda el WMS), y su estado en tiempo real: ⏳ esperado · llegó hh:mm · ● en atención · ✓ salió · no vino (al cerrar la franja) · fuera de su franja.
- **Carga de la franja:** «3 camiones» y en rojo cuando pasa la capacidad (capacidad = duración estimada de un turno, que ya calcula el estimador, contra las dos horas de la franja).
- **Mañana:** una línea con los proveedores habituales y las OC con plazo que caen mañana, para que el almacén se prepare.
- Lo que **desaparece:** la lista «Llegadas probables» por edad de OC y el «hace N días».

## 5. Cómo se calcula (parámetros, no código a mano)

- `tiempos_oc_erp.py --citas` escribe **`turnos/parametros/citas.json`**: por proveedor y almacén, día(s) de semana habitual con su frecuencia, franja (P25–P75 de la hora), plazo real (mediana y P25–P75 de días OC → entrada) y la muestra; se regenera los lunes a las 06:00 junto con la recalibración que ya existe, con los últimos 12 meses.
- `citas.py` (reglas puras, con banco): dada la fecha, los parámetros, las OC abiertas del WMS, las citas acordadas y los turnos del día, arma la agenda (franjas, esperados, estado, carga) y la lista de mañana.
- `datos_pantalla` devuelve `agenda` y `manana` además de lo de hoy; `pantalla.html` pinta la columna nueva. La página sigue leyendo `/datos` cada 10 s.
- Las citas **acordadas** se registran en la mini app, en una página para la función `compras` (y ADMIN): proveedor, almacén, fecha, franja, nota; se pueden cancelar. Quedan en `turnos.cita` con quién la registró. El WMS no se toca.
- Umbrales en `citas.json` (editables): frecuencia mínima para «habitual» (1 de cada 3 semanas), muestra mínima (5 entradas), franja de 2 horas, tolerancia para «fuera de su franja» (la franja completa).

## 6. Lo que se mide después (para el resumen diario y el gerencial)

Por proveedor y semana: citas cumplidas / no cumplidas, puntualidad (dentro de la franja), camiones sin cita, horas pico contra capacidad. Es lo que permite, en el corte 3, negociar las citas con el proveedor con datos y proponer mover a PLASTIFAR del pico de 15–17.

## 7. Fases

| Fase | Qué | Entrega |
|---|---|---|
| **C1** | `citas.json` desde el historial, `citas.py` con banco, la agenda en la TV (habitual + por OC) con los estados en tiempo real y «Mañana» | TV nueva en el clon; capturas |
| **C2** | citas acordadas en la mini app (`/app/citas`, función compras), «sin cita» y «fuera de su franja», cumplimiento por proveedor en el resumen diario | mini app + resumen |
| **C3** (corte 3) | aviso al proveedor y confirmación de la cita; capacidad por franja negociada | fuera de este alcance |

C1 no cambia ninguna regla del proceso: solo cómo se pinta la TV y de dónde sale lo esperado. Estimo C1 en un día de trabajo con sus bancos, C2 en otro.

## 8. Lo que necesito que decida

1. **Franjas:** de 2 horas desde la apertura (10–12, 12–14, 14–16, 16–17) más «después del cierre», ¿o distintas?
2. **Umbral de «habitual»:** 1 de cada 3 semanas en el mismo día. ¿Más estricto?
3. **Quién registra las citas acordadas:** Compras desde la mini app (mi propuesta) o el almacén.
4. **«No vino» en la TV:** ¿se muestra al cerrar la franja o solo se guarda para el resumen?
5. **Optimar** (traspasos del 102): fuera de la agenda, como hasta ahora.
6. **Capacidad por franja:** la que dé la duración estimada del turno, o un número fijo de camiones por franja que ponga usted.
