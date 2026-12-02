# Regla nueva del cierre: la factura anulada con movimiento en el kárdex — plan corto

**Fecha:** 02/12/2026. **Contesta:** la decisión 5 de la dirección de ese día, con sus palabras:

> «Las facturas anuladas con movimiento en el kárdex: regla nueva del cierre. Va después del bloque 1 de M2.
> - Abre un caso por cada factura anulada cuya salida siga en el kárdex, o cuya devolución haya metido mercancía que
>   nunca salió con ese documento.
> - Dueño: Sistemas. Los documentos van en el caso, no por chat.
> - Los 5 de hoy entran como casos de esa regla.
> - Antes, revisa uno por uno los 4 de DPE: si la salida existe con la factura que reemplazó a la anulada, ese no es caso.»

**Programada el 02/12/2026 por la tarde,** con el visto bueno de la dirección de ese día (abajo, «Lo que quedó»). Lo
medido que sostiene este plan está en `plan.md`, en esta misma carpeta (secciones «Las 5 anuladas "con algo en el
kárdex", una por una» y «La otra mitad»).

## Lo que quedó (02/12/2026, tarde)

- **El visto bueno,** con las palabras de la dirección: la que reemplaza «como propones (Completa, mismo cliente y
  sucursal, desde un día antes de la anulada hasta un día después de la devolución, y que su salida cubra lo devuelto,
  producto por producto)»; «todo cruce de documentos va por la llave entera (tipo de documento + sucursal + número)»;
  las 3 del 203 son los primeros casos; severidad y pérdida como se propuso; sin línea base; 400 días.
- **Dónde:** `cierre_semanal/anuladas.py` (la carga y la regla), `sql/14_anuladas.sql`, y una línea en `cargar.py`,
  `reglas.py`, `dinero.py`, `mando.py` y `pulso.py`. Detalle en `DICCIONARIO_DATOS.md`, sección 22.
- **Dos cosas decididas al programarlo** (van en el informe):
  1. La que la reemplazó **solo cuenta para la devolución sin salida.** Una factura nueva con su propia salida no
     reversa la salida de la anulada.
  2. **Devolución por devolución, y lo que una factura cubre se le descuenta.** Con eso sale un **cuarto caso**: una
     anulada del 203 con dos devoluciones del mismo producto (0.1 y 0.1) y una sola factura del mismo cliente que sacó
     0.1. Observación, no pérdida.
- **El área va por la tabla de la regla, no por el dueño de hoy:** con «Quién responde» puesto, el dueño sale de ahí.

## Resumen

- **Regla R28, área Sistemas.** Un caso por factura anulada. (La R27 está apartada desde la etapa 8 para la cobertura
  de conteo.)
- **Hoy abriría 3 casos,** las 3 devoluciones del 203 contra una factura anulada (2.5 unidades). Ninguno de los 5 de
  ayer es caso: se revisaron uno por uno el 02/12.
- **Sin línea base:** lo que encuentre el primer día entra como caso. Si no, el cierre lo marcaría «heredado» y no se
  vería en ninguna parte.
- **Nada en el WMS ni en el clon.** Todo es del cierre de esta PC, y solo lee el SIC.

## 1. Cuándo es caso

**Primera mitad: la salida sigue en el kárdex.**

- La factura anulada tiene su salida de venta en el kárdex (clase 6, con su número).
- **Y lo devuelto contra ella no la cubre.** Se compara por producto principal, con el factor del código dependiente.
- Si la cubre la factura que la reemplazó (abajo), no es caso.

**Segunda mitad: la devolución metió mercancía que nunca salió.**

- Una devolución hecha contra la factura anulada metió mercancía al kárdex (su entrada).
- **Y la anulada no tiene salida de ese producto.**
- Si la salida existe con la factura que la reemplazó, no es caso.

**Cómo se busca cada cosa** (lo aprendido el 02/12):

- La salida de una factura se busca por su número **y por la clase 6.** Nunca por el número solo: una devolución de la
  misma sucursal puede llevar el mismo número.
- La devolución se busca en las devoluciones, que dicen contra qué factura son. Su entrada cuelga del número de la
  devolución, no del de la factura.
- **La factura que reemplazó a la anulada** (criterio propuesto el 02/12, espera tu respuesta): otra factura «Completa»,
  del mismo cliente y de la misma sucursal, entre un día antes de la anulada y un día después de la devolución, cuya
  salida en el kárdex cubra lo devuelto.

## 2. Qué lee

| Qué | De dónde | ¿Ya lo tiene el cierre? |
|---|---|---|
| El kárdex | `mod.fct_movimiento` (desde 2019) | Sí |
| Las devoluciones, con su factura | `mod.fct_devolucion` (desde 2020) | Sí |
| **Las facturas anuladas** | El SIC: sucursal, número, fecha y cliente (su número; nunca el nombre) | **No: carga nueva** |
| **Las facturas «Completa» del mismo cliente,** solo de las anuladas que lo necesiten | El SIC, con sus renglones | **No: carga nueva** |

- **La carga nueva es chica:** 70 anuladas en 400 días entre las dos empresas. Medido el 02/12: la consulta más lenta,
  1.3 segundos.
- Solo `SELECT`, directo a la base, con el freno de siempre (se corta a los 20 segundos y lo dice).
- **Ventana: 400 días.** Un caso abierto sigue abierto aunque su factura salga de la ventana.
- Corre en la vuelta completa, cada 30 minutos.

## 3. El caso

| | |
|---|---|
| Uno por | factura anulada |
| Renglones | uno por producto |
| Tipos | «SALIDA SIN REVERSAR» (primera mitad) · «DEVOLUCIÓN SIN SALIDA» (segunda mitad) |
| Lo que dice en el Centro de mando | «Factura anulada con su salida en el kárdex» · «Devolución contra una factura anulada que no salió» |
| Área y dueño | Sistemas. En «Quién responde», hoy el usuario 2 |
| Plazo | 7 días hábiles, como todos |
| Monto | la cantidad por el costo del movimiento |
| El documento | va en el caso (`documento_erp` y el detalle), como en las demás reglas. El cliente, solo por su número |
| Se cierra solo | cuando deja de cumplirse: por ejemplo, si se reversa la salida o se corrige la devolución |

**Propongo:**

- **Severidad:** crítico la salida sin reversar (salió mercancía sin una factura que valga); observación la devolución
  sin salida (el SIC cree que tiene más de lo que hay).
- **Naturaleza:** la salida sin reversar cuenta como pérdida; la devolución sin salida, no. Eso toca la vista de casos
  del cierre (`aud.vw_caso`), que hoy pone «otro» a toda regla que no conoce.

## 4. Sin línea base

- Cada regla nueva del cierre marca como heredado todo lo que encuentra el día que arranca. Lo heredado no es caso: no
  sale en el Centro de mando ni en el pulso.
- **Tu decisión dice que lo de hoy entra como caso.** Para eso esta regla arranca sin línea base.
- Son pocos (3 hoy), y todos de 2025.

## 5. Lo que toca

| Dónde | Qué |
|---|---|
| `cargar.py` | La carga nueva de las anuladas y de las facturas del mismo cliente |
| `sql/14_anuladas.sql` | La tabla de las anuladas, la regla R28 y su naturaleza en `aud.vw_caso` |
| `reglas.py` | La regla R28, sin línea base |
| `mando.py` | El texto de sus dos tipos |
| `banco_r28.py` (nuevo) | Las dos mitades, la que la reemplazó, el número que choca con el de una devolución, el freno; y contra la base, los 3 de hoy |
| `antes_de_subir.js` | El banco nuevo corre antes de cada subida, como los demás |
| `DICCIONARIO_DATOS.md` | La regla y la tabla |

- Los archivos vivos del cierre se cambian como siempre: aparte, compilados, y de un golpe, sin vuelta en marcha.

## 6. La prueba de 5 minutos

- En el clon, **Centro de mando → «Admin · Repartir»**: en **Sistemas del 203** salen 3 casos nuevos con el texto
  «Devolución contra una factura anulada que no salió».
- Con «Quién responde» puesto, el dueño de esos 3 es el usuario 2.
- La consola no hace falta: esta regla no tiene puertas nuevas.

## 7. Preguntas

1. **El criterio de la factura que reemplazó a la anulada** (sección 1). Ya está preguntado en el informe de las
   11:05 a. m.
2. **Las 3 devoluciones del 203:** ¿son los primeros casos? Ya preguntado también. Los 5 de ayer no lo son.
3. **La severidad y la naturaleza** de la sección 3.
4. **Sin línea base** (sección 4).
5. **La ventana de 400 días.**
