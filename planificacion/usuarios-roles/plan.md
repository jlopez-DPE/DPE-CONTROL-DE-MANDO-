# Usuarios y roles: la pestaña de administración (plan, 23/11/2026)

**Estado: aprobado el 23/11 («programa la pestaña en el clon») y programado; en el clon desde el 23/11 (V40 @118), probado allí por el usuario, y en el original desde el mismo día (versión 140). Falta la lección del Manual.** Maqueta: [maqueta.html](maqueta.html) (datos de ejemplo).

## Lo que pidió el usuario

Una pestaña nueva para administrar, crear y asignar roles a cada usuario. Solo entran el dueño del WMS (usuario 1) y quien lo opera
(usuario 2). Decisiones del 23/11:

- **Roles fijos** (los cinco que el código entiende) y, por usuario, pantallas, almacenes, montos e IA. No se crean roles.
- **Claves:** la pestaña puede quitar un bloqueo y pedir una clave nueva. Nunca muestra ni escribe una clave.
- **Bajas:** solo desactivar. Nunca se borra un usuario.

## Cómo está hoy (producción, instantánea del 23/11 14:43)

- 23 usuarios: **14 ADMIN**, 6 ALMACEN, 3 COMPRAS. Todos activos. Todos con correo de avisos (dos correos los
  comparten dos usuarios cada uno). Nadie tiene todavía correo de acceso ni ficha del SIC.
- Lo que decide el **rol** está en el código: ADMIN ve todos los almacenes, todo el Monitor, el 🔄 del Dashboard y el
  avance del equipo en el Manual; COMPRAS cierra en Logística; ALMACEN anota en Logística y no ve montos; montos e IA,
  por omisión, para ADMIN, GERENCIA, FINANZAS y COMPRAS. GERENCIA y FINANZAS existen en el código, pero nadie los tiene.
- Lo que se elige **por usuario** está en la hoja `WMS_Usuarios`: Almacenes, Rol, Activo, PermisosVista (las pantallas)
  y, si existieran, las columnas VerMoneda y VerIA (mandan sobre el rol; hoy no existen).
- Detalles encontrados: un usuario tiene el almacén escrito `101102` (el WMS lo lee como 101 y 102); una pantalla
  `compras` que no existe en el menú; los números de usuario no siguen un patrón (`A6`, `2034`).

## Qué hace la pestaña

**Lista corta** (se toca un renglón y se abre la ventana): número, nombre, rol, almacenes, pantallas, montos y estado
(activo, inactivo, bloqueado). Arriba, contadores que filtran: todos, por rol, inactivos, bloqueados. Buscador.

**La ventana de un usuario:**
1. **Datos:** nombre y correo de acceso (el de avisos se ve; el código de la clave va al de acceso o, si no hay, al de avisos).
2. **Rol:** los cinco, con una línea que dice qué hace cada uno. Al cambiar de rol se proponen sus pantallas de siempre
   (se pueden cambiar).
3. **Almacenes:** casillas con los almacenes del WMS. Se guardan como texto `101,102` (arregla el `101102`).
4. **Pantallas:** Dashboard, Mis tareas, Recepción, Conteo cíclico, Monitor, Logística. El Manual siempre.
5. **Montos e IA:** «Según el rol» (lo de hoy), «Sí» o «No».
6. **Acceso:** si tiene clave (huella), si todavía usa la clave vieja en texto o si no tiene; si está bloqueado y hasta
   cuándo. Botones: **Quitar bloqueo**, **Pedir clave nueva** y **Desactivar / Reactivar**.
7. **Historial:** los cambios de ese usuario (quién, cuándo, qué, antes y después).

**Guardar** muestra antes lo que va a cambiar («Rol: ALMACEN → COMPRAS», «Pantallas: + Monitor») y pide confirmar.

**Nuevo usuario:** número (lo escribe quien lo crea; se revisa que no exista), nombre, correo, rol, almacenes y
pantallas. Nace sin clave: la crea la persona con «¿Primera vez o se te olvidó la clave?» y el código por correo.

**Pedir clave nueva:** anula la clave actual (la huella y la vieja en texto, que queda con un valor al azar que nadie
conoce) y quita el bloqueo. La persona entra con «¿Primera vez o se te olvidó la clave?». Antes de hacerlo, la pestaña
revisa que tenga correo y que el código por correo esté encendido; si no, no deja y dice por qué.

## Reglas de seguridad

- **Quién entra:** la lista de números va en una propiedad del script (`ADMIN_USUARIOS = 1,2`), no en el código, y se
  revisa en el servidor con la sesión en cada llamada (no se confía en el navegador). El botón del menú solo se les
  muestra a ellos. Los otros 12 ADMIN no la ven.
- **Nadie se deja fuera a sí mismo:** no se puede desactivar ni quitar el rol ADMIN al usuario que está usando la
  pestaña, ni dejar el WMS sin ningún ADMIN activo.
- **Todo cambio queda anotado** en una hoja nueva, `WMS_Usuarios_Cambios`: fecha, quién, a quién, qué, antes y después.
  Nunca una clave, un código ni una huella.
- **Se escriben solo las celdas que cambian** (nunca la fila entera), con el candado del script, y releyendo la fila
  antes: si otro la cambió mientras tanto, no se guarda y se avisa.
- **La pestaña nunca lee la columna de la clave** para mostrarla; solo sabe si hay huella y si hay bloqueo.

## Lo que no hace (y por qué)

- **Los cambios valen cuando la persona vuelve a entrar** (la sesión guarda sus permisos hasta 6 horas). Desactivar sí
  corta: al recargar, el WMS la saca. Si hace falta que un cambio de permisos sea inmediato, es un paso aparte.
- **No toca las propiedades del script** (quién entra a la pestaña, el código por correo encendido o apagado).
- **Las pantallas son del menú:** quien no tiene una pantalla no ve su botón, pero el servidor no revisa pantalla por
  pantalla (es así hoy). Cerrar eso es otro trabajo.

## Qué se instala (en el clon primero)

- Nuevos: `Controller_Usuarios.js` (servidor) y `View_Usuarios.html` + `JS_Usuarios.html` (la pantalla).
- Cambios: `Index.html` (el botón bajo «Administración»), `Global_JS.html` (la vista y el botón solo para la lista).
- Hoja nueva sola, al primer uso: `WMS_Usuarios_Cambios`. Columnas nuevas en `WMS_Usuarios`, solo si se usa
  «Sí/No» en montos o IA: `VerMoneda`, `VerIA`.
- Propiedad del script: `ADMIN_USUARIOS = 1,2`.

## Cómo se prueba

- Node con el Apps Script de mentira: quién entra y quién no (con sesión de 1, 2, otro ADMIN y ALMACEN), cada cambio y
  su renglón en la bitácora, la regla de no dejarse fuera, el choque de dos cambios a la vez, que ninguna respuesta
  lleve clave, huella ni código, y que «pedir clave nueva» no deje entrar con la clave vieja.
- La pantalla en Edge sin ventana con los cinco roles, y el recorrido del Manual (más una lección para esta pestaña).
- En el clon, con cuentas de prueba. Después, al original con su «súbelo al original».

## Para decidir después (no frena este trabajo)

- Los **14 ADMIN**: con la pestaña se puede bajar a quien no lo necesite.
- El usuario con `101102` y la pantalla `compras`: la pestaña los corrige al guardar ese usuario.
- El Monitor deja pasar al usuario 1 por su número en varios lugares, aunque no fuera ADMIN.
