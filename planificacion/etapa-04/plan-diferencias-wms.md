# Corte 3 · C5 · Las diferencias se deciden en el WMS (propuesta para el visto bueno, 28/10/2026)

**Lo que pediste:** dejar la decisión de las diferencias para un módulo aparte en el WMS, con una pestaña propia para esos casos y cómo se cierran. Es más práctico (se trabaja en la PC, con la pantalla grande), se lee mejor y es más seguro. Esta fue la propuesta; **visto bueno del 28/10** (la mini app sigue avisando y mostrando; solo deja de gestionar) y **construida el mismo día** (clon V40 @95; `etapa-02/resultados-pruebas.md`, sección C5). Supuestos tomados: la pestaña se llama `WMS_Diferencias`; lo no esperado y el sobrante siguen en la mini app hasta que digas (decisión 4).

## 1. Qué cambia y qué no

| Hoy (corte 2, F4) | Propuesta |
|---|---|
| El recuento confirma una diferencia mayor → el encargado la **decide en la mini app** (`/app/diferencia/<id>`): motivo, y salida «ajuste» o «investigación»; gerencia aprueba los ajustes de más de RD$ 5,000 desde Telegram; el auditor investiga en la mini app | La diferencia **se decide en el WMS**, en un módulo «Diferencias» del menú de Recepción, en la PC. El servicio sigue siendo el dueño de la regla: valida y guarda, como hoy, y manda las copias |
| Avisos por Telegram con botones «Decidir», «Aprobar», «Rechazar», «Investigar» | Los avisos siguen (quién, cuándo, recordatorio, escalamiento), pero **sin botones de decisión**: dicen «se decide en el WMS» y llevan el enlace del módulo |
| La mini app muestra y decide | La mini app **solo muestra** (la ficha de la REC y la lista de diferencias, de lectura) y conserva lo que es del piso: conteo, recuento, llegada |
| El cierre llega al Header del WMS por copias (`conteo.cerrado_ajuste`, `conteo.referencia_sic`, `conteo.investigacion`) | Igual, y además una **pestaña `WMS_Diferencias`**: una fila por diferencia con su historia completa, para leerla, filtrarla y auditarla en la hoja |

Lo que **no** cambia: las reglas (umbral RD$ 200 de menores, recuento por otra persona, tope de gerencia RD$ 5,000, referencia del SIC obligatoria en el ajuste, plazo de 3 días hábiles de la investigación, quien contó no decide: ajuste de control 1), el SIC solo se lee, y nada se escribe en el ERP.

## 2. El módulo «Diferencias» en el WMS

**Entrada:** menú Recepción → «Diferencias». Filtro por almacén (el activo del sidebar), estado y proveedor. Lo pendiente arriba.

**Lista:** una fila por diferencia: REC, proveedor, producto, cantidad (−/+), RD$, quién contó y quién recontó, cuándo, estado (`Persistente` → `Ajuste propuesto` → `Ajuste aprobado` → `Ajustada`, o `En investigación` → `Investigada`), días abierta.

**Detalle (al abrir una fila):** la foto del SIC al iniciar (stock y costo), el físico del conteo y del recuento, las fotos del conteo si las hay, el historial de la REC. Y los botones que hoy están en la mini app, **con las mismas reglas**:
- **Decidir** (encargado del almacén): motivo de la lista (`rec.motivo_diferencia`) y salida: ajuste o investigación. No puede decidir quien contó o recontó esa línea.
- **Aprobar / Rechazar** (gerencia o función `aprobador_ajustes`, solo ajustes de más de RD$ 5,000). No aprueba quien lo propuso.
- **Referencia del SIC** (quien hizo el ajuste en el ERP): el número del ajuste; sin ella el ajuste no se cierra.
- **Investigación** (auditor): tomar, nota y cierre con conclusión.

**Cómo viaja la decisión:** el WMS la manda al servicio como manda hoy los eventos del turno: por HTTP (`POST /api/v1/diferencias/<id>/<accion>` con la clave de la API y el `UsuarioID` del WMS) o por el puente DRIVE (`decisiones/<seq>.json`) en el clon. El servicio aplica la misma función que hoy usa la mini app (`resolucion.decidir / aprobar / rechazar / referencia / investigar`) con el perfil de ese usuario: si no puede, el WMS recibe el motivo y lo muestra. Nada se decide dos veces: la decisión es idempotente por diferencia y acción.

**Seguridad:** la sesión del WMS ya identifica a la persona (`WMS_Usuarios`, rol y almacenes); el servicio vuelve a comprobar el permiso con su copia de usuarios y funciones (`identidad.puede`). Lo que se decide queda en la bitácora del servicio con el usuario, la hora y el origen «wms».

## 3. La pestaña `WMS_Diferencias`

La escribe el servicio por copias (`diferencia.nueva`, `diferencia.decidida`, `diferencia.cerrada`), nunca a mano. Columnas propuestas:

`DifID · ConteoID (REC) · Proveedor · AlmacenID · ArticuloID · Descripcion · Cantidad · ImpactoRD · ContadoPor · RecontadoPor · FechaMedida · Estado · Motivo · Salida · DecididoPor · FechaDecision · AprobadoPor · FechaAprobacion · ReferenciaSIC · Auditor · VenceInvestigacion · Conclusion · FechaCierre`

Es la misma información que hoy vive en `rec.diferencia`, `rec.ajuste` y `rec.investigacion` del servicio, puesta en una hoja para leerla en la PC. La columna P/K del Header sigue como hoy.

## 4. Lo que toca en el código

- **Servicio:** rutas `POST /api/v1/diferencias/<id>/decidir | aprobar | rechazar | referencia | investigar` (y las mismas por el puente), que llaman a `resolucion.*` con el perfil del `UsuarioID` recibido; copias nuevas `diferencia.*` para la pestaña; `avisos.json`: los eventos de diferencias sin botones de decisión, con el enlace al módulo; la mini app: `diferencia.html` en solo lectura con el texto «se decide en el WMS».
- **WMS (clon):** `Controller_Diferencias.js` + `View_Diferencias.html` + `JS_Diferencias.html` (lista, detalle, botones, llamada al servicio), la pestaña `WMS_Diferencias` en `WMS_Setup.js`, la aplicación de las copias `diferencia.*` en `Controller_Turnos.js`, la lógica pura (filas, estados, qué botón ve cada rol) en `Turnos_Logica.js` para probarla en Node.
- **Pruebas:** `banco_diferencias` (las acciones por la API con permisos y con «quien contó no decide»), Node (`turnos_logica.test.js` y `recoger.test.js` para las copias), `banco_render` (rutas de la mini app), recorrido en el clon.

Estimación: **2 días**, con push al clon y recorrido al final.

## 5. Lo que necesito que decidas

1. **¿La mini app conserva la vista de solo lectura** de la diferencia (para que el encargado vea desde el piso qué pasó) o se quita del todo?
2. **¿Mantener los avisos por Telegram** (sin botones, con el enlace al WMS) o solo la lista en el WMS? Propongo mantenerlos: los plazos y el escalamiento viven ahí.
3. **El nombre de la pestaña** (`WMS_Diferencias`) y si va en el libro del WMS o en uno aparte.
4. ¿Se decide también desde el WMS lo **no esperado** y el **sobrante** (hoy Compras lo hace en la mini app)? Es el mismo patrón; sumaría medio día.
