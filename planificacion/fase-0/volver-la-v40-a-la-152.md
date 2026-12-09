# Volver la V40 del clon a la 152 (media página, 2 minutos)

**Cuándo:** si la 153 no abre, si el Centro de mando no pinta las portadas, o si la pantalla de un conteo no abre.

**Qué pasa al volver:**
- «Pedir el ajuste» vuelve a mandarse sin causa. **Avísame:** el cierre ya pide la causa desde que se publicó la 153, y
  lo regreso a como estaba para que el ajuste sin causa entre otra vez.
- La ventana del caso deja de decir en qué va el recuento. El cierre lo sigue igual.
- La pantalla del conteo vuelve a aceptar el número del SIC en un conteo «Cerrado con ajuste», y «Cerrar con ajuste»,
  «Cerrar con recuento» y el número ya no miran el almacén.
- Las tareas de recuento ya creadas se quedan. Las que el cierre acepte después se siguen creando: las crea el reloj del
  Centro de mando, que corre el código subido, no la versión publicada.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **152**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como en la 152, y «Pedir el ajuste» sin lista de causas.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que ellos también vuelvan a lo de la 152 hay que subir otra vez lo de la 152: eso lo hago yo.

## Si quieres volver a la 153

Los mismos pasos, y en el paso 5 eliges la **153**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
