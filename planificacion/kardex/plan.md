# El Kárdex no da con la factura de ninguna venta — plan

**Visto bueno de la dirección el 01/12/2026** (respuesta al informe de las 5:50 p. m.), con sus palabras:

> «Kárdex: sí, arréglalo en el clon con su prueba, en el orden de tu plan (primero las anuladas; después el cruce, el
> tiempo y la prueba F; lo de las anuladas me lo traes aparte).
> - Que las ventas salgan como «VENTA», no «OTRO».
> - Mira si el cierre tiene el mismo cruce de anuladas en sus consultas. Si lo tiene, dime qué reglas y qué casos toca
>   antes de cambiar nada.
> - Las mediciones contra el SIC, fuera de horas de trabajo.»

## Qué se encontró (01/12/2026)

- El Kárdex trae las ventas, pero a todas les pone «sin dato»: en dos productos, 22 y 27 ventas en 30 días, 0 con margen.
- **La causa:** compara el número del movimiento (11 cifras: sucursal + número de factura) con el «DocumentoID» de la
  factura (12 cifras). No coinciden nunca.
- Buscando por sucursal + número de factura (como el Expediente desde el 13/11) cruzan 22 de 22 y 8 de 27.
- El filtro que saca los documentos anulados usa otro cruce que tampoco coincide (11 cifras contra 8).
- Las ventas salen con el tipo «OTRO».

## El orden

| # | Paso | Cómo va |
|---|---|---|
| 1 | Medir las anuladas, fuera de horas | **Hecho** el 01/12 a las 7:03 p. m. (abajo) |
| 2 | El cruce de la venta con su factura: sucursal + número de factura | **Hecho** (abajo) |
| 3 | Las ventas, como «VENTA» | **Hecho** |
| 4 | Medir el tiempo del Kárdex antes y después, fuera de horas | **Hecho** el 01/12 a las 7:04 y 7:20 p. m. (abajo) |
| 5 | La prueba F comprueba el margen de verdad, con y sin montos | **Hecho** el 01/12 a las 7:50 p. m.: 22 de 22 dentro del clon |
| 6 | Lo de las anuladas (saldo, Expediente, Sobreventa), aparte, a la dirección | **Entregado** con el informe del 01/12 por la noche |

## El cierre no tiene ese cruce (mirado el 01/12/2026)

- El cierre carga el kárdex entero (`cargar.py`: `TinvMovimientosDetalle` con `TinvMovimientos`), **sin mirar el estado
  de la factura.** No cruza movimientos con facturas en ninguna consulta.
- Sus cruces con facturas son otros y están bien: las devoluciones, por número de factura + sucursal; el packing, por el
  «DocumentoID» de la factura contra el mismo dato del pedido.
- **No toca ninguna regla ni ningún caso.**
- Lo que sí comparte: como no saca las anuladas, si una factura anulada deja movimientos sin reversar, el cierre los
  cuenta. El paso 1 dice si eso existe.

## Paso 1 · qué mide `medir_anuladas.py`

Solo lectura, directo a la base, 90 días, las dos empresas. Se niega a correr de 7:00 a. m. a 7:00 p. m.

1. Qué estados tienen las facturas. El Kárdex espera `C`, `N`, `Anulado` y `Cancelado`; el cierre usa `Anulada`.
2. Cuántas facturas que no están «Completa» tienen movimientos en el kárdex, de qué clase y cuántas unidades.
3. Si esos movimientos se anulan solos: el neto de todo lo que cuelga del mismo documento.
4. Cuántas ventas del kárdex no dan con ninguna factura ni buscando bien.

```
python planificacion/kardex/medir_anuladas.py
```

## Lo que cambia en el WMS (pasos 2 y 3)

- `Controller_Monitor.js`, `getReporteKardex_`: el cruce de la auditoría de ventas.
- El tipo de la venta: hoy sale «OTRO» porque el nombre de la clase 6 no trae «Venta» ni «Factura». Se decide por la
  clase, no por el nombre.
- Es un reporte que también está en el original: va al clon, con su prueba, y viaja cuando viaje lo demás.

## Lo medido el 01/12/2026, después de las 7 p. m. (solo lectura, directo a la base)

### Las anuladas

| | DPE, 90 días | DPE, 400 días | OPT, 400 días |
|---|---|---|---|
| Facturas | 8,360 | 37,238 | 362 |
| Anuladas | 3 | 66 | 4 |
| Anuladas con algo en el kárdex | 0 | 4 | 1 |
| Qué tienen | — | 6 renglones de entrada (clase 7), 9 unidades | 1 renglón de venta (clase 6), 1 unidad |
| Ventas del kárdex sin ninguna factura | 0 de 8,349 | 1 de 37,161 | 0 de 359 |

- **Las facturas anuladas casi nunca dejan nada en el kárdex:** 5 de 70 en 400 días, 10 unidades en total.
- **El filtro de anuladas del Kárdex no hace nada, por dos razones:** el cruce no coincide (11 cifras contra 8), y espera
  los estados `C`, `N`, `Anulado` y `Cancelado`. En el SIC las facturas dicen `Completa` o `Anulada`.
- **No se tocó ese filtro.** Arreglarlo sacaría del Kárdex un solo movimiento (1 unidad, en OPT), y el Kárdex dejaría de
  cuadrar con la existencia del SIC, que sí lo cuenta.
- **Los 5 casos** van a la dirección aparte: 4 facturas anuladas de DPE con una entrada de devolución (9 unidades) y sin
  su salida a la vista; 1 de OPT con su salida sin reversar.
- **Buscando bien, toda venta del kárdex tiene su factura:** 8,349 de 8,349 en 90 días.

### Por qué en un producto cruzaban 8 de 27

- Las otras 19 eran ventas **facturadas con un código dependiente** del producto. El kárdex las registra contra el
  principal; la línea de la factura lleva el otro código.
- Contando esas líneas, convertidas con su factor, cruzan todas. En seis productos: 61 de 61, 58 de 58, 75 de 75 (58 por
  un dependiente), 74 de 74 (51), 198 de 198 (64) y 188 de 188 (48).
- **La cantidad facturada por el factor es igual a la del movimiento en todos los casos:** el factor se usa bien.

### La forma de la consulta

| Forma | 198 ventas, 30 días | 2,127 ventas, 365 días |
|---|---|---|
| Resolver los dependientes dentro de la consulta grande | **40 s** | — |
| Una búsqueda por renglón, con los dependientes ya resueltos | 0.14 s | 3.3 s |
| **Las facturas de la ventana juntadas una vez, las dos empresas** | 0.30 s | **1.0 s** |

Se eligió la tercera. Los dependientes y el ITBIS se leen antes, en una consulta chica aparte.

### El ITBIS

- El precio facturado lleva ITBIS. La fórmula vieja del Kárdex lo comparaba con el costo sin ITBIS.
- En un producto de mucha venta: **0 ventas bajo el costo sin ITBIS, 46 de 58 con ITBIS.**
- La Auditoría de Facturación y el Expediente ya comparan con ITBIS. **El Kárdex queda igual que ellos.** Como hasta hoy
  no enseñaba ningún margen, nadie veía la fórmula vieja.

### El Kárdex, antes y después (los tres productos que más se venden, almacén 203)

| | Ventas | Con margen, antes | Con margen, después | SQL antes | SQL después |
|---|---|---|---|---|---|
| P1, 30 días | 198 | 0 | **198** | 1.1 s | 0.9 s |
| P1, 365 días | 596 | 0 | **596** | 1.4 s | 2.1 s |
| P2, 30 días | 188 | 0 | **188** | 1.2 s | 1.2 s |
| P2, 365 días | 2,127 | 0 | **2,127** | 3.3 s | 2.3 s |
| P3, 30 días | 149 | 0 | **148** | 1.8 s | 1.2 s |
| P3, 365 días | 1,270 | 0 | **1,269** | 2.9 s | 2.5 s |

- Los mismos movimientos antes y después (255, 735, 247, 2,577, 204 y 1,548): el cruce no repite ninguno.
- Son tres consultas en vez de dos (la chica de los dependientes).
- Las ventas salen como «VENTA».
- Queda una venta «sin dato» en P3: falta mirar por qué (costo en cero o una factura de antes de la ventana).

### Los índices (para quien toque estas consultas)

- `TvenFacturasDetalle`: `FacturaID + SucursalID + ArticuloID + …`, `FacturaID + SucursalID + Registro`, `DocumentoID`.
- `TvenFacturas`: `FacturaID + SucursalID` (único), `Fecha + Estado`, `Fecha`, `DocumentoID`.
- `TinvMovimientos`: `Documento`, `DocumentoID`, `Fecha`, `MovimientoID + SucursalID` (único).
- **No hay índice por artículo en las líneas de factura:** se llega por la factura, nunca por el producto solo.

## En el clon desde la versión 142 (01/12/2026, 8:08 p. m.)

- La prueba F, por el servicio de verdad: «Kárdex: 48 movimientos en 30 días, 22 con margen». A quien ve montos le llega
  el margen de las 22 ventas; a quien no los ve, ninguno, ni la alerta.
- La F salió 22 de 22 por primera vez, sin ningún «sin dato».
- Falta la mirada de quien prueba: `planificacion/fase-0/version-142-mirar-en-el-clon.md`, paso 2.
