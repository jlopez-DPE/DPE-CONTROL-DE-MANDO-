# Volver la V40 del clon a la 148 (media página, 2 minutos)

**Cuándo:** si la 149 no abre, o si el Centro de mando se queda en «Cargando…» o dice «No se pudo cargar esta pantalla»
aunque toques «Intentar de nuevo».

**Qué pasa al volver:**
- El Centro de mando vuelve a viajar dentro de la página principal, como en la 148. Se ve igual.
- Del arreglo del buzón se pierde solo una parte:
  - Cuando alguien manda una acción desde la página, la 148 escribe en uno solo de los dos archivos del buzón que hay
    en Drive. La carga de cada vuelta corre lo subido y sigue escribiendo en los dos.
  - No pasa nada malo: desde el 08/12 a las 9:31 a. m. el cierre de esta PC lee el más nuevo de los dos.
- Lo que ya está en `WMS_Mando_Buzon` se queda donde está, y el cierre lo sigue contestando. El cierre no se toca.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **148**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como siempre, sin «Cargando…», con «Actualizado …» arriba a la derecha.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que ellos también vuelvan a lo de la 148 hay que subir otra vez lo de la 148: eso lo hago yo.

## Si quieres volver a la 149

Los mismos pasos, y en el paso 5 eliges la **149**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
