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
| 1 | Medir las anuladas, fuera de horas | Guion listo: `medir_anuladas.py`. **Sin correr** |
| 2 | El cruce de la venta con su factura: sucursal + número de factura | Sin empezar |
| 3 | Las ventas, como «VENTA» | Sin empezar |
| 4 | Medir el tiempo del Kárdex antes y después, fuera de horas | Sin empezar |
| 5 | La prueba F comprueba el margen de verdad, con y sin montos | Sin empezar |
| 6 | Lo de las anuladas (saldo, Expediente, Sobreventa), aparte, a la dirección | Espera al paso 1 |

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
