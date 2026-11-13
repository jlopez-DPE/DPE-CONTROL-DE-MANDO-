# Pruebas por rol: limpieza y rol de prueba (plan, 03/11/2026)

Lo que pediste: borrar todas las pruebas hechas hasta hoy y probar, rol por rol, lo que cambió ayer en el bot y en la mini app de recepción. Para eso tu usuario (Raúl Patrón, 2) toma el rol que me pidas, y solo ese, cuando me lo pidas.

Decidido el 03/11:

- Solo recepción. El bot del cierre se prueba cuando hagamos su documento. Ayer no se tocó: sigue como el 07/10.
- Se borran la base de desarrollo, las pruebas del WMS clon y los correos y archivos de prueba.
- En el WMS clon tu usuario sigue siendo ADMIN.

---

## 1. La limpieza

### Lo que se borra

| Dónde | Qué | Filas o archivos hoy |
|---|---|---|
| Base `Recepcion`, esquema `turnos` | turnos, sus fotos, eventos y cambios, viajes y sus OC, enlaces de OC, intentos (límites por IP), aperturas reales (salieron de los «Atender» de prueba) | 25 turnos, 31 fotos, 12 viajes, 10 enlaces de OC, 679 intentos… |
| esquema `rec` | recepciones, líneas, líneas de OC, conteos y sus líneas, diferencias, ajustes, investigaciones, entregas, fotos, documentos, REC manuales abiertas del WMS (se vuelven a llenar solas) | 9 REC, 29 conteos, 15 diferencias… |
| esquema `av` | eventos y avisos del bot | 89 eventos, 151 avisos |
| esquema `copia` | las copias al WMS | 84 |
| esquema `bit` | movimientos (la bitácora) y errores | 233 |
| esquema `id` | sesiones de la mini app y de la PC, códigos de vinculación sin usar y enlaces del expediente | 130 sesiones |
| WMS clon | `WMS_Recepcion_Llegada`, `WMS_Diferencias` y `WMS_OC_Enlaces`: todas las filas (solo las escribe el servicio). `WMS_Conteos_Header`, `WMS_Conteos_Detalle` y `WMS_Logistica_Historial`: **solo** las filas de las REC del servicio, por su número | se cuentan en el modo «ver» |
| Archivos | los correos y su resumen en `turnos\datos\salida\`; las fotos y lo `hecho/` de la carpeta del puente | 23 correos, 33 fotos, 25 hechos |

### Lo que se queda

- Los usuarios (la copia de `WMS_Usuarios`) y las funciones de cada uno, con las de Santa, Pedro y Casandra.
- **Tu vínculo de Telegram.**
- Los códigos de las puertas y de la TV: los QR impresos siguen sirviendo.
- Los parámetros (`turnos\parametros\`), las versiones de la base (`bit.version`) y `turnos.meta`, que guarda dónde va la lectura de Telegram y las marcas del día. Si se borra `turnos.meta`, el bot vuelve a mandar hoy «Hoy en el 101».
- En la carpeta del puente, `estado\cursor.json` y `estado\copias.json`. Los números de las copias siguen creciendo, porque **se borra con `DELETE`, nunca con `TRUNCATE`**. Si la numeración volviera a 1, el WMS creería que las copias nuevas ya las aplicó y las saltaría.
- En el clon, las REC manuales que se crearon en el WMS y no en el servicio. Sus filas no se tocan.
- Las fotos de prueba que el WMS guardó en Drive quedan donde están: se borran sus filas, no los archivos.
- El chat de Telegram. Lo viejo lo borras tú en Telegram si quieres. Un botón viejo de un aviso borrado tiene que contestar «ya no existe» sin romperse. Lo pruebo antes de borrar.

### Cómo se puede deshacer

1. Antes de nada, un respaldo de la base: `respaldo.py`, que lo deja en `C:\ProgramData\Recepcion\respaldos` y lo copia a Drive.
2. Los archivos no se borran: se mueven a `turnos\datos\pruebas_hasta_2026-11-03\`.
3. En el clon, la función copia las filas a una hoja `_pruebas_hasta_2026-11-03` antes de borrarlas.

### El orden

1. **Tú:** paras el servicio y el puente con Ctrl-C en [Terminal 1](#terminal/0) y [Terminal 27](#terminal/1). Si siguen corriendo, el despachador manda avisos y el puente copia filas a mitad del borrado.
2. Yo: el respaldo, y la lista de los números de REC, turnos, diferencias y enlaces de OC que se van a borrar. La lista queda en un archivo de la carpeta del puente, `limpieza\ids.json`, para que el clon la lea.
3. Yo: el borrado de la base, en una sola transacción, con `turnos\limpiar_pruebas.py`. Primero corre `--ver`, que solo cuenta, y después el borrado de verdad.
4. Yo: muevo los archivos de prueba.
5. Yo: subo al clon la función `turnosLimpiarPruebas(ver)`, con push y deploy en la V40 con la cuenta del clon **Tú** la corres desde el editor de Apps Script: primero con `ver = true`, que solo cuenta, y después con `ver = false`. Te dejo los pasos exactos.
6. **Tú:** arrancas el servicio y el puente. Ese arranque también activa el candado de una sola instancia y el arreglo del botón del paso 3.
7. Yo: compruebo que todo quedó en cero, que el servicio y el puente corren bien y que tus vínculos siguen.

## 2. El rol de prueba

Hoy tu usuario tiene todos los roles a la vez (`TURNOS_DEV_TODAS_FUNCIONES=2`). Por eso te llega todo junto. Con el rol de prueba tienes **uno solo** a la vez: la mini app te enseña las pantallas y opciones de ese rol, y el bot te manda lo que recibe ese rol, nada más.

Te lo cambio yo cuando me pidas un rol, con una orden que entra en efecto al instante, sin reiniciar:

```bash
turnos\.venv\Scripts\python turnos\probar_rol.py compras
```

`probar_rol.py` sin nada dice qué rol tienes. `probar_rol.py todo` te devuelve a lo de hoy, con todos los roles.

| Rol de prueba | Rol del WMS que toma | Funciones | Lo que debe ver y recibir (documento de la etapa 5) |
|---|---|---|---|
| `encargado` | ALMACEN, almacén 101 | encargado del 101 | Operativo completo: «Atender», estante, llegada, confirmar la llegada, «¿Ya salió?», turnos al cierre, «Hoy en el 101». Ningún RD$ |
| `equipo` | ALMACEN, almacén 101 | ninguna | Operativo sin lo del encargado: cuenta, pero no confirma la llegada ni cierra el día |
| `compras` | COMPRAS | compras | Los anuncios de etapa con sus excepciones, «No esperado» con Autorizar y Rechazar, los correos. La oficina y la ficha de oficina |
| `contabilidad` | FINANZAS | contabilidad | Solo los anuncios y los correos. La oficina, sin tareas |
| `gerencial` | GERENCIA | ninguna | Nada por el bot de recepción (la meta es cero). El expediente con su enlace |
| `auditor` | ninguno | auditor | Nada por el bot mientras dure la transición: lo de auditoría va al ADMIN. En la mini app, el expediente; las diferencias se deciden en el WMS |
| `admin` | ADMIN | auditor | Vínculos y funciones. En el bot, solo lo de la transición con «(auditoría)»: decidir la diferencia, aprobar el ajuste, las investigaciones, la diferencia menor acumulada y «Registrar la entrada en el SIC» |
| `todo` | lo de hoy | todas | Todo junto, como ahora |

- **Solo en desarrollo.** Si el servicio está en producción (`TURNOS_ENTORNO=produccion` o una dirección https), el rol de prueba no se lee. Solo vale para tu usuario.
- El rol queda en `turnos\datos\rol_de_prueba.json`. El servicio lo relee en cada consulta, así que el cambio entra en efecto enseguida. Lo único que se adapta es cómo el servicio ve tu usuario. La copia de `WMS_Usuarios` no se toca, porque el puente la sobrescribe cada vuelta.
- El WMS clon no cambia: allí sigues siendo ADMIN. La prueba de permisos en el WMS (Diferencias) se hace aparte, con un usuario que no sea ADMIN.
- Para la llegada en dos pasos te cambio de `equipo` (cuentas y te sale «Terminé de contar») a `encargado` (te llega «Confirmar la llegada» y confirmas), sin tocar las funciones de Pedro.

### Las pruebas del rol

`banco_rol.py`:

- con cada rol, qué acciones puede hacer tu usuario y qué avisos le llegan;
- que el cambio entra en efecto sin reiniciar;
- que `todo` vuelve a lo de hoy;
- que en producción el rol de prueba no se lee;
- que los demás usuarios no cambian.

Después corro la regresión completa.

Para cada rol te doy la lista de lo que debe salir, sacada del catálogo de mensajes, y lo vamos marcando.

## 3. Riesgos

- **Un borrado a medias.** El borrado de la base va en una transacción: queda todo o nada. El clon va hoja por hoja, después de copiar cada una a su hoja de respaldo. Si algo falla, se vuelve a correr: lo que ya se borró no aparece en el recuento.
- **Filas mezcladas en el clon.** `WMS_Conteos_Header`, `WMS_Conteos_Detalle` y `WMS_Logistica_Historial` también tienen conteos y recepciones que no son del servicio. Solo se borran las filas cuyos números estén en `limpieza\ids.json`. El modo «ver» dice cuántas son antes de borrar.
- **Botones viejos en Telegram.** Van a apuntar a cosas que ya no existen. Se prueba antes de borrar que el bot conteste sin romperse.
- **El candado.** Si queda un servicio viejo corriendo, el nuevo no arranca y lo dice. Eso es justo lo que queremos.
