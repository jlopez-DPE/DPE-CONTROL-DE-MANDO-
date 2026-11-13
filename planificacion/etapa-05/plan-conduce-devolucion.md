# El conduce de devolución lo decide el encargado (plan, 04/11/2026)

Lo pediste probando el rol de Compras: el formato del conduce se queda, pero con un número propio y consecutivo, y la decisión de devolver es del almacén, que es quien ve la mercancía al recibirla. Los encargados escogen el motivo de una lista y no tienen que escribir.

## Decisiones del 04/11

| Pregunta | Decisión |
|---|---|
| El número | **DEV-101-000123**: una secuencia por almacén que nunca vuelve a empezar |
| Quién decide devolver | **El encargado del almacén** (función `encargado`; el ADMIN también). El equipo cuenta, pero no devuelve |
| Hasta cuándo | **Al confirmar la llegada y después, en la ficha, mientras el camión no haya salido** |
| Los motivos | La lista de abajo, tal cual; «Otro» con una nota |
| Cómo queda lo que vuelve | **Como en el WMS** (ver abajo) |

### Cómo lo hace el WMS (Logística), y cómo lo copio

En la confirmación de Logística, el WMS guarda dos cifras por producto en el detalle de la recepción. **Recibido** (columna Q) es lo que se queda; de ahí sale la entrada en el ERP. **Avería** (columna K) es una casilla con su cantidad: esa mercancía también se queda y se ajusta después. El WMS no tiene devolución: lo que no se acepta no se cuenta como recibido, queda como diferencia contra lo esperado y la OC sigue con ese pendiente.

Lo copio así:

- **Lo que vuelve en el camión se resta de lo recibido.** Lo recibido queda como lo que se queda: es la columna Q que viaja al WMS.
- Si lo que vuelve era avería, **se resta también de la avería** (la columna K). La avería que se queda sigue anotada como hoy.
- Lo que vuelve **queda como faltante de la OC**. Otro camión puede traer el completivo, y el servicio ya deja ese pendiente libre: una REC recibida reserva solo lo recibido.
- Lo que se contó de verdad no se pierde: queda en la línea (recibido + devuelto), en el conduce y en la bitácora.

## Los motivos

Quedan en `turnos/parametros/devoluciones.json`, para agregar o quitar sin tocar el código:

1. Avería en el transporte
2. Empaque roto o mojado
3. Producto aplastado o mal estibado
4. Producto vencido o por vencer
5. Producto equivocado (no es el de la OC)
6. Presentación o medida distinta
7. Defecto de calidad
8. Llegó de más (no se recibe)
9. No esperado rechazado por Compras
10. Otro: pide una nota

## Qué cambia

**1. La pantalla del encargado al confirmar la llegada.** Debajo de «Esperado contra recibido» aparece **«¿Algo vuelve en el camión?»**. Por producto: cuántos vuelven y el motivo, de la lista. Ya vienen puestos:

- el **no esperado que Compras rechazó**: vuelve todo, con el motivo 9, y no se puede quitar;
- **lo que llegó de más y se marcó «no se recibe»** en la puerta: con el motivo 8.

Lo **averiado** no se pone solo: el producto muestra «2 averiados: ¿vuelven?» con un botón que llena la cantidad y el motivo 1, porque una avería puede quedarse. Si nada vuelve, no hay conduce.

**2. Después de confirmar.** En la ficha de la recepción, mientras el camión siga en el patio, el encargado tiene **«Crear conduce de devolución»** con la misma lista, para lo que se descubre al estibar. Cuando se marca «Camión salió», el botón desaparece.

**3. El número.** Cada conduce toma el siguiente número de su almacén: DEV-101-000001, DEV-101-000002… Lo da la base dentro de la misma transacción que guarda el conduce, así que dos encargados a la vez nunca reciben el mismo. El PDF lleva el número grande arriba y la REC como referencia, y el archivo se llama `DEV-101-000001.pdf`.

**4. Compras.** Sigue autorizando o rechazando el no esperado, que es la decisión comercial. Ya no emite el conduce: su rechazo aparece puesto en la lista del encargado. El aviso «Conduce de devolución · DEV-101-000001» con el PDF sigue llegando a los encargados y a Compras de ese almacén, y también por correo.

**5. Lo que se recalcula al devolver.** La entrega queda incompleta y el conduce firmado es obligatorio, como hoy. El RD$ faltante a precio de la OC incluye lo devuelto. La reserva de la OC suelta lo devuelto. «Lo recibido sin entrada en el SIC», que suman los recuentos, usa lo que se quedó.

**6. El WMS.** Las columnas Q y K de la REC quedan con lo que se quedó. Si el conduce sale después de confirmar, viaja una copia nueva que las corrige. El número DEV aparece en los documentos de la REC y en `WMS_Logistica_Historial`.

**7. El expediente y la ficha de oficina.** Muestran el conduce con su número, sus líneas y sus motivos, y quién lo emitió y cuándo.

## Lo técnico

- **`sql/017_conduce_folio.sql`**:
  - `rec.documento` gana la columna `folio`, con un índice único.
  - La tabla `rec.folio (serie, ultimo)` lleva la secuencia de cada almacén.
  - `rec.linea` gana `devuelto`, `devuelto_motivo` y `devuelto_nota`.
  - Como todo script nuevo, se aplica con `turnos\preparar_base.py` en la base real.
- Los conduces que ya existen, que son los de la prueba de hoy, se quedan sin número DEV; nadie los va a reimprimir.
- **Pruebas:**
  - `banco_devolucion` nuevo: el número por almacén y concurrente; quién puede (encargado sí, equipo y Compras no); el no esperado rechazado puesto y fijo; la avería que vuelve y la que se queda; el conduce después de confirmar y no después de la salida; Q/K y la reserva de la OC; el PDF con su número; los avisos.
  - Los bancos de llegada, oficina, avisos y expediente, adaptados.
  - La regresión completa.

## Riesgos

- **El conduce después de confirmar cambia una REC ya recibida.** Si su entrada en el SIC ya se registró con la cantidad vieja, el SIC queda con más de lo que se quedó. Por eso el botón solo está mientras el camión siga en el patio.
  - **Cambio al programarlo:** si la entrada ya está ligada, el conduce no se crea. La pantalla dice «La entrada ya está en el SIC: la devolución la coordina Compras con el proveedor». No armé un visto bueno de Compras porque el caso casi no pasa: Compras registra la entrada días después, cuando el camión ya se fue.
- **Lo que se resta de lo recibido cambia una diferencia del estante que ya se calculó** con lo recibido sin entrada. El recuento siguiente la toma bien. Las que ya están cerradas no se tocan.
