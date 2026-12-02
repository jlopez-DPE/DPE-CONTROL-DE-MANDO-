# El Kárdex no da con la factura de ninguna venta — plan

**Visto bueno de la dirección el 01/12/2026** (respuesta al informe de las 5:50 p. m.), con sus palabras:

> «Kárdex: sí, arréglalo en el clon con su prueba, en el orden de tu plan (primero las anuladas; después el cruce, el
> tiempo y la prueba F; lo de las anuladas me lo traes aparte).
> - Que las ventas salgan como «VENTA», no «OTRO».
> - Mira si el cierre tiene el mismo cruce de anuladas en sus consultas. Si lo tiene, dime qué reglas y qué casos toca
>   antes de cambiar nada.
> - Las mediciones contra el SIC, fuera de horas de trabajo.»

**Respuesta de la dirección el 02/12/2026** (al informe de las anuladas), con sus palabras:

> «Filtro de anuladas del Kárdex: de acuerdo con no esconder nada. El Kárdex enseña lo que tiene el kárdex del SIC.
> Quita ese filtro en el mismo arreglo del Kárdex: no hace nada, y si alguien lo «arregla» después, escondería
> movimientos. Expediente y Sobreventa: anótalos para la tanda 3, sin tocarlos ahora.»
>
> «Las pruebas que van directo a la base del SIC […] no cuentan como pesadas. Corren de día, con el mismo freno: si una
> consulta tarda más de lo normal, se corta, y la subida lleva esa salvedad. Lo que va fuera de horas es lo que pasa
> por el servicio web del SIC.»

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
| 7 | Quitar el filtro de anuladas del Kárdex (respuesta del 02/12) | **Hecho** el 02/12, con su prueba y medido antes y después (abajo). Falta subirlo al clon y la prueba F, que va después de las 7 p. m. |
| 8 | El mismo cruce en el Expediente y en la Sobreventa | **Anotado para la tanda 3**, sin tocarlos (`planificacion/fase-0/tanda-2-plan.md`) |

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
- **Ese día no se tocó ese filtro.** Arreglarlo sacaría del Kárdex un solo movimiento (1 unidad, en OPT), y el Kárdex
  dejaría de cuadrar con la existencia del SIC, que sí lo cuenta. **El 02/12 se quitó,** por decisión de la dirección
  (más abajo).
- **Los 5 casos** van a la dirección aparte: 4 facturas anuladas de DPE con una entrada de devolución (9 unidades) y sin
  su salida a la vista; 1 de OPT con su salida sin reversar.
  **Revisados uno por uno el 02/12: ninguno es caso** (más abajo).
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

## El filtro de anuladas, quitado (02/12/2026)

**Qué era.** En la consulta del saldo y en la de los movimientos, un paso cruzaba cada movimiento con su documento
(factura, recepción, devolución, despacho o transacción, siempre los de DPE) y sacaba los que estuvieran en `C`, `N`,
`Anulado` o `Cancelado`.

**Qué queda.** El Kárdex suma y enseña todos los movimientos del kárdex del SIC. Las facturas entran solo para el margen
de cada venta, por un cruce que no saca nada. En el código queda escrito que no se vuelva a poner «arreglado».

### Medido antes de quitarlo (`medir_filtro_estado.py`, directo a la base, de día, con freno de 20 s)

Los estados que tienen de verdad las cinco tablas, en toda su historia:

| Tabla | Estados | De los que sacaba el filtro |
|---|---|---|
| Facturas | Completa 203,478 · Anulada 155 | ninguno |
| Recepciones | Completa 6,671 · Transito 27 | ninguno |
| Devoluciones | Completa 13,694 | ninguno |
| Despachos | Completa 3,233 · Cancelada 64 · Enviada 1 | ninguno |
| Transacciones | Completa 4,431 · Abierta 28 | ninguno |

El cruce, renglón por renglón, sobre toda la historia del kárdex (670,322 renglones entre las dos empresas):

| Clase de documento | Renglones (DPE / OPT) | Dan con un documento | El filtro sacaba | Repetidos |
|---|---|---|---|---|
| Ventas (6) | 541,464 / 5,458 | 0 | 0 | 0 |
| Recepciones (2) | 13,038 / 1,571 | 13,038 / 0 | 0 | 0 |
| Devoluciones (3) | 531 / 6 | 0 | 0 | 0 |
| Despachos (5, 10, 13, 27 a 30) | 25,734 / 2,131 | 25,274 / 0 | 0 | 0 |
| Transacciones (1) | 2 / 0 | 2 / 0 | 0 | 0 |

- **El filtro no sacaba ni repetía un solo renglón, en ninguna clase.** La consulta más lenta: 2.3 s.
- Solo las recepciones y los despachos de DPE daban con su documento. Las ventas, las devoluciones y todo lo de OPT, no.
- **Lo que un filtro «arreglado» habría escondido:** 19 renglones (1,997 unidades) de despachos en «Cancelada», todos de
  hace más de 400 días, y 2 renglones (13 unidades) de un despacho en «Enviada». El SIC los tiene en su kárdex.
- Aparte: el Kárdex pide que el movimiento tenga documento. Ningún renglón está sin documento (0 de 670,322): esa
  condición tampoco saca nada, y no se tocó.

### Comparado antes y después (`comparar_kardex.js`, el Kárdex de verdad contra el SIC, de día, con freno de 20 s)

Siete productos: los que más renglones tienen de ventas, recepciones, devoluciones y despachos. Dos ventanas: 30 y 365 días.

- **Los 14 Kárdex (9,883 movimientos) enseñan lo mismo antes y después:** los mismos movimientos, el mismo saldo inicial,
  los mismos renglones, el mismo saldo final y lo mismo en todo lo demás del reporte.
- La consulta más lenta: 8.5 s antes, 8.4 s después (un año de un producto de mucho movimiento). No cambia el tiempo.
- **Una cosa que sí se mueve, y no es del filtro:** en 4 de los 14 (los de un año), dos renglones del **mismo movimiento**
  salen en otro orden. El Kárdex ordena por el número del movimiento; cuando un movimiento tiene dos renglones del mismo
  producto, el SIC los devuelve en cualquier orden. Son los mismos renglones y el saldo después de los dos es el mismo;
  cambia cuál va primero y, con eso, el saldo corrido que se ve en el primero. **Propuesto a la dirección:** fijar ese
  orden (la entrada antes que la salida). No se cambió.
- El saldo inicial difiere en la cifra 11 (0.00000000008 unidades): son los decimales de sumar en otro orden.

### La prueba

- `pruebas_wms/kardex.test.js`: «el Kárdex enseña lo que tiene el kárdex del SIC: no mira el estado de ningún documento
  ni saca movimientos». Falla contra el código de antes.
- **Regla para publicar:** esta subida cambia el Kárdex. La prueba F va por el servicio web del SIC: corre después de las
  7 p. m. Hasta que la F dé su dato del Kárdex, no se publica.

## Las 5 anuladas «con algo en el kárdex», una por una (02/12/2026)

La dirección, ese día: «Antes, revisa uno por uno los 4 de DPE: si la salida existe con la factura que reemplazó a la
anulada, ese no es caso.» Se revisaron las 4 de DPE y, con el mismo cuidado, la de Optimar
(`revisar_anuladas_dpe.py`, directo a la base, de día, con freno; la consulta más lenta, 1.3 s).

**Ninguna de las 5 es caso.** Pero la otra mitad de la regla sí encuentra 3 (más abajo).

| | Qué colgaba de su número | Qué es de verdad | ¿Caso? |
|---|---|---|---|
| DPE, las 4 (sucursal 203, anuladas el 03 y el 04/11/2025) | Una entrada de devolución (clase 7), del 16, 23 y 26/11/2026: 6 renglones, 9.25 unidades | **La entrada es de otra devolución que lleva el mismo número.** Devuelve otra factura, de otro cliente, «Completa», con su salida en el kárdex. Ningún producto de la entrada está en la factura anulada | No |
| Optimar, 1 (sucursal 102, anulada el 05/01/2026) | Su salida de venta (clase 6), 1 unidad | **Tiene una devolución hecha contra ella el mismo día,** que metió esa unidad de vuelta. La entrada cuelga del número de la devolución, no del de la factura | No |

- Otras 3 anuladas de Optimar tienen una cabecera de movimiento **sin ningún renglón:** no mueven nada.
- **Por qué salieron el 01/12:** el kárdex guarda el documento de un movimiento como la sucursal seguida del número, sin
  decir de qué clase de documento es. Una factura y una devolución de la misma sucursal pueden llevar el mismo número.
  La medición del 01/12 juntaba por ese número: mezcló facturas con devoluciones ajenas (DPE) y no vio la devolución que
  reversaba la salida (Optimar), porque cuelga de otro número.
- **Corrige el informe de las anuladas del 01/12,** que decía de la de Optimar «su salida sin reversar». Está reversada.

**Lo que esto le pide a la regla nueva del cierre** (va después del bloque 1 de M2):

- La salida de una factura se busca por su número **y por la clase 6**; nunca por el número solo.
- La devolución de una factura no se busca por el número de la factura: se busca en las devoluciones, que guardan contra
  qué factura son (`FacturaID` + `SucursalIDfactura`), y su entrada cuelga del número de la devolución.
- Una anulada es caso cuando su salida sigue en el kárdex **y las devoluciones hechas contra ella no la cubren,** o cuando
  una devolución hecha contra ella metió mercancía y la anulada no tiene salida.
- **Con el criterio de la dirección** («si la salida existe con la factura que reemplazó a la anulada, ese no es caso»):
  la que la reemplazó se busca como otra factura «Completa» del mismo cliente, de esa sucursal, entre un día antes de
  la anulada y un día después de la devolución, cuya salida en el kárdex cubra lo devuelto.

### La otra mitad: devoluciones hechas contra una factura anulada

La lista de las 5 salió de buscar por el número de la factura. Una devolución hecha contra una anulada cuelga del número
de la devolución: esa lista no la ve. Buscadas aparte, en 400 días (70 anuladas entre las dos empresas):

| | DPE | Optimar |
|---|---|---|
| Devoluciones hechas contra una factura anulada | 9 (todas de la sucursal 203) | 1 |
| La anulada tiene su salida, y la devolución la cubre | 0 | 1 |
| La anulada no tiene salida, pero existe con otra factura «Completa» del mismo cliente | 6 | — |
| **La anulada no tiene salida y ninguna otra factura del mismo cliente la cubre** | **3** (2.5 unidades) | 0 |

- **Esas 3 serían los primeros casos de la regla:** anuladas el 29/10, el 17/11 y el 03/12/2025; sus devoluciones, de 2 a
  5 días después; 1, 0.5 y 1 unidades. En las tres la devolución metió mercancía al kárdex y de la anulada no cuelga nada.
- En una de las 3, ninguna factura de esa sucursal sacó ese producto en esos días. En las otras dos sí hay salidas de ese
  producto, pero de otros clientes: no se puede decir que sean la que la reemplazó.
- **En DPE ninguna de las 66 anuladas tiene una salida con su número.** Si salió y se borró al anular, o si nunca se
  asentó, las tablas no lo dicen. La devolución contra una anulada mete entonces mercancía que con ese documento no
  consta que saliera.
- No sé cómo anula el SIC por dentro: esto es lo que se ve en sus tablas. Los documentos van en el caso.

## En el clon desde la versión 142 (01/12/2026, 8:08 p. m.)

- La prueba F, por el servicio de verdad: «Kárdex: 48 movimientos en 30 días, 22 con margen». A quien ve montos le llega
  el margen de las 22 ventas; a quien no los ve, ninguno, ni la alerta.
- La F salió 22 de 22 por primera vez, sin ningún «sin dato».
- Falta la mirada de quien prueba: `planificacion/fase-0/version-142-mirar-en-el-clon.md`, paso 2.

## El margen sin ITBIS y el orden del SIC (02/12/2026, tarde)

La dirección, ese día: «Margen en el Kárdex: sin ITBIS. Margen = (precio sin ITBIS − costo) / precio sin ITBIS. Si el
costo del SIC trae ITBIS, dímelo antes de cambiar nada.» y «Orden dentro de un mismo movimiento del Kárdex: el mismo que
usa el kárdex del SIC, para que el saldo corrido cuadre.»

### El costo del SIC no trae ITBIS (`medir_costo_itbis.py`, directo a la base, de día, con freno de 20 s)

- **DPE, 60 días:** el costo de la entrada de compra en el kárdex es la unidad comprada sin ITBIS en 128 de 156 renglones;
  **ninguno** da 18 % más. Los otros 28 dan 0.83 y 0.91 de la unidad: lo regalado en la compra repartido en el costo.
  El costo del maestro, igual (130 de 151).
- **Optimar:** sus 2 compras de 60 días van en otra moneda y con la tasa en 1: no sirven para medir. Pero su costo es el
  mismo que el de DPE: 36 de 36 productos-día con venta en las dos empresas.
- El precio sin ITBIS de una línea de factura es su `SubTotal − Descuento`: en las 7,407 líneas de 30 días de las dos
  empresas, `Neto = SubTotal − Descuento + Itbis` sin una excepción.

### El orden

- **El SIC no guarda su kárdex como consulta en la base** (ningún objeto con ese nombre): lo arma su programa. Su orden no
  se puede leer.
- Los renglones del kárdex se guardan por su `RowID` (la llave principal de `TinvMovimientosDetalle`): es el orden en
  que el SIC los escribió. El Kárdex ordena ahora por movimiento y, dentro de cada uno, por ese renglón.
- **En 90 días, 278 movimientos tienen más de un renglón del mismo producto y almacén, y ninguno mezcla entrada y
  salida.** El saldo después de cada movimiento es el mismo en cualquier orden; solo cambia el saldo entre los
  renglones de un mismo movimiento.

### Antes y después, con el SIC de verdad (`comparar_margen.js`)

6 productos (los 4 más vendidos y los 2 con más movimientos de varios renglones), 30 y 90 días:

| | |
|---|---|
| Ventas | 3,138, las mismas, con los mismos saldos |
| Misma alerta que antes | 3,138 de 3,138 |
| El margen nuevo es el de antes llevado del costo al precio | 3,136 de 3,136 |
| Movimientos de varios renglones en el orden en que el SIC los guardó | 37 de 37 |

- **Las alertas no cambian.** La fórmula de antes tenía el ITBIS en los dos lados (precio con ITBIS contra costo con
  ITBIS), y se cancela. El rojo de antes (≥ 100 % sobre el costo) es el de ahora (≥ 50 % del precio): vender a dos veces
  el costo o más. Solo cambia el número que se enseña: un 100 % de antes es un 50 % ahora.
- La consulta más lenta, 3.1 s.
