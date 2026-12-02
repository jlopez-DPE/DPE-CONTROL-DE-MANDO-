# La autoprueba del clon

**Con visto bueno de la dirección el 01/12/2026.** El clon se prueba solo: lo que antes pegaba una persona en la
consola corre ahora dentro del clon, con las hojas de verdad y el SIC de verdad, y deja su resultado en Drive.

- El código: `WMS - CLON/Autoprueba_Clon.js`. **Solo del clon: no viaja al original.**
- El lado de esta PC: `pruebas_wms/autoprueba.js`.
- Sus pruebas locales: `pruebas_wms/autoprueba.test.js`.

## Lo que decidió la dirección (01/12/2026)

1. Vale como la prueba de cada bloque en todo lo que hoy se pega en la consola.
2. A quien prueba le queda un minuto por versión, sin consola: que la página arranque y lo que se le pida mirar.
3. Puede crear sesiones de PRB1, PRB2 y PRB3 sin clave, y ponerles sus pantallas. Solo en el clon.
4. La sesión de prueba dura minutos, no 6 horas, por si falla el borrado.
5. El token nunca sale del servidor: ni a Drive ni al resultado.
6. El reloj termina en un par de segundos cuando no hay sello nuevo ni pedido. No gasta la cuota diaria de Google.
7. Los conteos AUTOPRUEBA no crecen sin fin: reusa los suyos o limpia lo que creó.
8. Orden: autoprueba con E y F → Monitor (139) → sesión → M2, bloque 1.

## Cómo quedó cada condición

| Condición | Cómo se cumple |
|---|---|
| Solo en el clon | Compara la huella del libro (un SHA-256, no su identificador). Fuera del clon no hace nada: ni el menú, ni el reloj, ni una sesión |
| Solo su reloj o el menú | Todo es privado menos `autopruebaMenu`, que solo corre desde el menú del libro. El trabajo del reloj comprueba que lo llamó su reloj |
| Sesiones sin clave | Solo PRB1, PRB2 y PRB3. Nunca el número de una persona |
| Minutos, no 6 horas | Cada sesión se guarda por **120 segundos**. Se vuelve a guardar por 120 antes de cada llamada, así la puerta no la renueva por 6 horas |
| Si falla el borrado | Se borra al terminar cada prueba. Si la vuelta muere, la vuelta siguiente del reloj borra las que quedaron (como mucho 5 minutos después) |
| El token no sale | Del resultado se quita todo lo que tenga forma de token o de identificador antes de escribirlo |
| Reloj barato | En vacío lee una propiedad y mira si hay un archivo de pedido. No abre ninguna hoja |
| Sin correos | Antes de crear nada apaga el correo de esa ejecución. Si no se puede apagar, no corre |
| Tope de conteos | **Como mucho 3 conteos AUTOPRUEBA** (unos 12 renglones). Al crear el cuarto se borra el más viejo, con sus renglones |
| Rastro | Una fila en `WMS_Auditoria` por cada corrida, por cada conteo borrado y por la instalación |

**Lo que no se borra:** las filas de `WMS_Auditoria`. Cada corrida de la prueba E deja unas 12.

## Cómo se dispara

- **Un reloj cada 5 minutos,** instalado una sola vez desde el menú del libro del clon: «WMS Admin V15» → «Entorno de
  pruebas» → «Autoprueba: instalar o quitar su reloj».
- **Corre el código recién subido, antes de publicarlo.** Un reloj instalado desde el libro corre «Encabezado».
- **Con código nuevo:** la subida escribe un sello (`WMS_Sello.js`; hasta el 01/12 por la tarde, `Autoprueba_Sello.js`).
  Es el mismo sello que «Mantenimiento» enseña como la versión que corre el reloj. Si el sello es distinto del último que
  probó, corre todas las pruebas.
- **A pedido:** un archivo `pedido.json` en su carpeta de Drive. Corre las pruebas que diga, sin subir nada.
- **Una prueba por vuelta** si la anterior tardó más de 20 segundos (eran 90: el 01/12 a las 4:20 p. m. la F empezó
  detrás de una E de 73 segundos y no le dio tiempo para dos reportes). Con tres pruebas, una subida tarda unos 15
  minutos en quedar probada. Una prueba que no termina se intenta dos veces.

## Las reglas de la dirección del 01/12/2026 por la noche

**El horario de lo pesado,** con sus palabras: «F, G y toda prueba que pida reportes pesados al SIC corren fuera de
horas de trabajo (antes de las 7 a. m. o después de las 7 p. m.), salvo que yo pida otra cosa. Es el mismo servicio
del WMS original.»

- De 7:00 a. m. a 6:59 p. m. el reloj corre solo la S y la E. La F y la G se quedan en la cola del clon y corren solas
  cuando pasan las 7 p. m. No hace falta que esta PC esté encendida.
- Una subida nueva mientras esperaban: se prueba el código nuevo y lo que esperaba del anterior se deja.
- `pedir F G` de día también espera. `pedir F G --ahora` las corre de día: **solo con orden de la dirección.**
- De día, `esperar` espera solo la S y la E, y lo dice.

**El freno:** «si la primera llamada va lenta, no piden nada más».

- Un reporte que pasa de 2 minutos (lo normal son 40 segundos), un Expediente que pasa de 3, o el servicio del SIC
  que no contesta: la prueba no pide nada más y deja el freno puesto 15 minutos. La que sigue no le pide nada al SIC.
- Antes de cada llamada deja dicho que hay una en curso. Si la vuelta muere ahí, la siguiente lo sabe y no repite.
- Que el servicio no conteste es «sin dato», no MAL. Un error de SQL sí es MAL: ese es del WMS.

**La regla para publicar:** «si falta un dato en algo cuyo código cambió en esa subida, no se publica. En algo que no
cambió, se publica con la nota, como hiciste con la 140.»

- Con un MAL, nunca. `esperar` lo recuerda al final cuando hay «sin dato» o cuando faltan la F y la G.
- Una subida de día que cambia algo que prueban la F o la G no se publica hasta leerlas, después de las 7 p. m.

**El correo del clon:** «no se mandan a nadie. Se anotan (para quién y asunto) donde la autoprueba los pueda
comprobar. Nadie tiene que vaciar nada.»

- Al cargarse `Autoprueba_Clon.js`, el envío de correo queda detrás de una puerta. En el clon, un aviso no sale.
- Se anota en `WMS_Auditoria`, acción `correo_no_enviado`: el asunto, y para quién **por número de usuario**. Una
  dirección que no es de un usuario va tapada («je…@dominio»).
- El código que una persona pide para entrar no es un aviso: ese sí sale.
- Fuera del clon (si el archivo viajara por error) el correo sale como siempre.
- Cada prueba comprueba que sus correos no salieron y quedaron anotados.

**El reingreso:** «sí a la entrada en el menú del libro del clon que desactiva a PRB3 un minuto. Si por algo no se
reactiva, que la autoprueba lo reactive en su vuelta siguiente.»

- Menú del libro del clon → «Entorno de pruebas» → «Reingreso: vencer la sesión de PRB3 un minuto».
- Toca una sola celda: «Activo» de PRB3. Deja dos filas en `WMS_Auditoria`.
- El reloj de la autoprueba mira en cada vuelta si PRB3 quedó desactivado más de minuto y medio, y lo reactiva.
- La hoja para quien prueba: `reingreso-mirar-en-el-clon.md`.

## Cómo queda una subida al clon

1. `node pruebas_wms/antes_de_subir.js` → «LISTO PARA SUBIR». Sigue siendo obligatorio.
2. `node pruebas_wms/autoprueba.js sellar`
3. Subir el código **sin publicarlo.** Lo que se ve en el clon no cambia.
4. `node pruebas_wms/autoprueba.js esperar` → «AUTOPRUEBA: todo OK». De noche, unos 15 minutos (una prueba por vuelta).
   De día llegan la S y la E en unos 5 minutos; la F y la G, después de las 7 p. m.
5. Publicar en la V40.
6. Quien prueba entra y mira un minuto.

## Qué prueba cada una

**E · guardar rápido, el candado y la auditoría** (34 comprobaciones)

- Crea un cíclico de tres productos con PRB1. En un almacén que no es suyo, no deja.
- Le agrega un producto. Otra vez, no lo duplica.
- Lo imprime: la foto de existencias sale del SIC y queda completa. Otra vez, no deja.
- Guarda un renglón seis veces y lo mide. Con el mismo valor, no deja fila de auditoría.
- Cuatro rechazos: un renglón que no existe, uno de otro conteo, una cantidad que no es número, un conteo que no existe.
- `WMS_Auditoria`: las filas que debe haber, a nombre de PRB1, con su antes y su después, y la hoja protegida.
- Lo finaliza con una diferencia: a PRB1 (no ve montos) le llega sin el costo ni el impacto; a PRB2 (ve montos), con ellos.
- Lo cierra con ajuste y comprueba que ya no se deja guardar.
- Con la sesión cerrada, la puerta dice que venció.

**F · lo que sale del costo o del precio es monto** (22 comprobaciones)

- Auditoría de Facturación, Exposición por clase y Devoluciones retrofechadas, pedidos con PRB2 (ve montos) y con PRB1
  (no los ve): las mismas filas, las columnas de monto solo para quien las ve, las tarjetas con candado para el otro.
- El tablero «Calidad» del Monitor: el dinero de cada producto y los RD$ por mes, solo para quien ve montos. La letra
  ABC llega a los dos.
- El Kárdex de un producto con ventas: el margen y su alerta solo para quien ve montos.

## Lo que no ve

- **Que la página arranque en Google.** Solo se ve en un navegador con sesión de Google.
- **Lo que se ve en pantalla:** colores, avisos, el Excel que baja, la pantalla del reingreso.
- **Dos personas guardando a la vez.** Una corrida no puede chocar consigo misma.
- **Lo que solo hacen los usuarios 1 y 2** (cancelar un conteo, la pestaña de usuarios). Solo prueba que a PRB se le niega.

**G · las ventas con merma del Expediente son información de margen** (7 comprobaciones; desde el 01/12/2026)

- Decisión de la dirección (punto 6c): «a quien no ve montos se le quitan la lista y también su cuenta».
- Pide UN Expediente de 30 días con PRB1 (no ve montos) y con PRB2 (ve montos). El producto: uno que la prueba F vio
  vendido bajo el costo o el mínimo esta semana; si no hay, uno de los conteos del clon.
- A PRB1: la lista llega vacía, la cuenta no llega, tampoco los RD$ del resumen, y la respuesta lo dice (`sin_ventas`).
- A PRB2: la lista y su cuenta llegan y coinciden. El resto del cerco llega igual a los dos.

**S · la sesión vuelve a la hoja de usuarios como mucho cada 30 segundos** (12 comprobaciones; desde el 01/12/2026)

- Es lo que se pegaba en la consola en `tanda-2-sesion-prueba-en-el-clon.md`, punto 1. Corre la primera, con la E.
- Seis lecturas seguidas de la sesión: ninguna vuelve a la hoja. A los 25 segundos, todavía no. Pasados 30, sí, y vale
  lo que dice la hoja.
- Guardar en «Usuarios y roles» mueve el sello: una sesión recién leída vuelve a la hoja en su llamada siguiente.
- Sin token, con basura o con un token que nadie abrió, no hay sesión. Con la sesión cerrada, la puerta dice que venció.
- Mide los dos caminos en la misma corrida (sin volver a la hoja y volviendo).
- **Todo con PRB1, sin tocar la hoja de usuarios.** La lectura de verdad renueva la sesión por 6 horas: la prueba la
  vuelve a dejar por 120 segundos después de cada lectura.
- **No prueba** que un usuario inactivo pierde su sesión (pediría desactivar a alguien en la hoja): eso lo cubren las
  pruebas de esta PC. **Tampoco el reingreso** (usuario fijo, lo pendiente en orden, «No soy esa persona»): eso se ve
  con los ojos.

## Lo que enseñó el MAL del 01/12/2026 a las 4:50 p. m.: los reportes se piden sobre datos vivos

- La F dio «MAL · Auditoría de Facturación: las mismas filas para los dos». **No era del WMS.**
- El SIC iba lento: esa llamada tardó 256 segundos con montos y 188 sin ellos (lo normal son 40). En esos cuatro
  minutos entró una venta, y la segunda llamada trajo una fila más.
- **La regla se cumplió:** con un MAL no se publicó.
- **La prueba cambió:** ya no cuenta filas. Mira que cada fila que vio quien ve montos esté entre las de quien no los
  ve, y dice cuántas cambiaron entre una llamada y la otra. Tolera 2 filas o el 1 %.
- **Y no empieza la segunda llamada** si la primera tardó tanto que no le va a dar tiempo: lo deja «sin dato».
- Es el mismo error de la mañana (el tope fijo de milisegundos): una prueba que da MAL o BIEN según el rato no sirve.

## Lo que enseñó la prueba G el 01/12/2026 por la noche: la ventana del Expediente la ponen los conteos

- La G veía 0 ventas con merma en el clon. En esta PC, el mismo Expediente traía 7.
- **Sospeché del servicio del SIC y de las fechas escritas con guiones. No era.** La F lo midió: por el servicio, el
  SIC lee «2026-02-01» como el 1 de febrero (idioma de la conexión: us_english).
- **La causa:** cuando el WMS tiene un conteo con diferencia del producto, el Expediente termina su ventana en la
  fecha de ESE conteo. Los conteos del clon son viejos: la ventana terminaba antes de empezar. Mi réplica en esta PC
  no tenía conteos.
- **La G ahora teclea la diferencia,** que es la manera del Expediente de decir «usa las fechas que te doy», y dice
  qué ventana investigó.
- **La lección:** dos resultados distintos por dos caminos no señalan al camino. Antes de sospechar del servicio,
  repetir con las mismas hojas.
- La F deja siempre el dato de cómo lee el SIC las fechas. Es una consulta sin tablas.

## Lo que la autoprueba encontró el 01/12/2026: el Kárdex no da con la factura de ninguna venta

- La prueba F nunca encontró una venta con margen en el Kárdex. Mirado en el SIC (solo lectura), no era la prueba:
  **el Kárdex trae las ventas, pero a todas les pone «sin dato».**
- En dos productos vendidos esa semana: 22 y 27 ventas en 30 días, **0 con margen.**
- **La causa:** el Kárdex busca la factura comparando el número del movimiento (11 cifras: sucursal + número de
  factura) con el «DocumentoID» de la factura (12 cifras). No coinciden nunca.
- Con el número correcto (sucursal + número de factura, que es como lo liga el Expediente desde el 13/11) cruzan 22 de
  22 en un producto y 8 de 27 en el otro.
- Por el mismo motivo, el Kárdex tampoco está sacando las facturas anuladas (ese cruce también usa un número que no
  coincide): falta medir cuánto pesa.
- **Arreglado el 01/12 por la noche, con el visto bueno de la dirección:** en el clon desde la versión 142. El plan, lo
  medido y el antes y después: `planificacion/kardex/plan.md`.
- La prueba F ya lo dice como es: «trae N ventas y a ninguna le sale el margen (no da con su factura)».
