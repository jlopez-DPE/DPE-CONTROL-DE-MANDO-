# Revisión de la historia antes del primer push (25/11/2026)

La pidió la dirección el 25/11: «revisa toda la historia: claves, `.env`, tokens y los CSV del paquete. Lo que no deba ir,
sácalo de la historia antes de subir». Sigue a la del 13/11 (`revision-secretos-2026-11-13.md`). Este documento no lleva
ningún valor real: las personas van como `u<n>` y los identificadores, tapados.

## Qué se revisó

- **Lo que se subiría:** `main` (la foto del 13/11) y `login-wms` (43 commits encima al empezar la revisión). Eran 44
  commits, 534 archivos y **699 versiones de archivos**: se leyó cada versión, no solo la última. Los commits de este
  mismo día (la valoración, el latido, estas correcciones) se revisaron igual al terminar.
- **Por el nombre del archivo:** `.env`, tokens, credenciales, `.clasp.json`, `Setup_Conexion.js`, `destinatarios.json`,
  `encargados.json`, CSV, Excel, respaldos, comprimidos, PDF e imágenes.
- **Por patrones:** tokens de bot de Telegram, claves de Google, llaves privadas, implementaciones e identificadores de
  Apps Script, direcciones con `/webhook/`, contraseñas escritas, cadenas de conexión, IP, correos, teléfonos y chats.
- **Contra 69 valores reales y 67 nombres de personas**, sin mostrarlos:
  - 29 valores de los `.env` de la raíz y de `turnos` (y sus pedazos: servidor, usuario, ruta);
  - el token del tablero, los números de proyecto de los `.clasp.json` y lo que hay en `Setup_Conexion.js`;
  - la implementación del clon;
  - de la base `Recepcion`: los nombres y correos de los 26 usuarios del WMS, los chats y nombres de Telegram, los
    choferes, las placas, los códigos de puertas, pantallas y vinculaciones, y lo que guarda `turnos.meta` (la sal).
- **Los mensajes de los 44 commits.**

## Limpio

- **Ninguna clave real aparece** en ninguna versión de ningún archivo: ni del SIC, ni de n8n, ni del bot, ni el token del
  tablero, ni la sal, ni un código de puerta, pantalla o vinculación.
- **Ningún patrón de clave:** cero tokens de Telegram, claves de Google, llaves privadas, implementaciones de Apps Script,
  direcciones de webhook o contraseñas escritas.
- **Ningún archivo que no deba ir por su nombre:** ni `.env`, ni `.clasp.json`, ni `Setup_Conexion.js`, ni
  `destinatarios.json`, ni `encargados.json`. **Ningún CSV, Excel, respaldo, comprimido, PDF ni imagen.** El paquete
  (`Handoff_CentroMando_WMS/`) está fuera por `.gitignore`.
- **Ningún apellido, correo ni chat de una persona.**
- **Las fotos del manual** (`ManImg_*.html`) salen del simulador, con datos inventados (`pruebas_wms/manual/capturas.js`).

## Lo que apareció

| # | Qué | Dónde | Qué hice |
|---|---|---|---|
| 1 | **El nombre del servidor de n8n** de la empresa (no su ruta ni su token) | 3 documentos: el diccionario del cierre y los planes de las etapas 6 y 7 | **Quitado de los archivos** (25/11). Sigue en la historia hasta que se reescriba |
| 2 | **Los nombres de pila de los usuarios 1 y 2**, nuevos desde el 13/11 | `WMS - CLON/Controller_Usuarios.js` (un comentario), su guía y `planificacion/usuarios-roles/plan.md` | **Cambiados por su función** (25/11). Siguen en la historia hasta que se reescriba |
| 3 | **Los nombres de pila de tres usuarios reales** (u6, u7 y la persona de compras) como personajes de las pruebas | 13, 45 y 11 archivos: bancos y documentos de las etapas 2 a 6. Ya estaban en la foto del 13/11 | **Nada.** El 13/11 se cambiaron los apellidos y se dejaron los nombres de pila. Cambiarlos toca unos 60 archivos y pide correr las dos regresiones: decisión pendiente |
| 4 | El nombre de pila del dueño del WMS («decisión de …») | 17 archivos | Se queda (decidido el 13/11) |
| 5 | El número del libro del clon | `WMS - CLON/Controller_Turnos.js` y su prueba | Se queda (decidido el 13/11): el clon lo usa para saber que es el clon |
| 6 | El correo y el teléfono de contacto de la empresa | `turnos/parametros/empresa.json` y cuatro bancos | Se queda (decidido el 13/11): van impresos en el conduce |
| 7 | IP privadas de la laptop y de ejemplo | 39 archivos | Se quedan (decidido el 13/11) |
| 8 | Nombres de proveedores (empresas) | 75 archivos: pruebas y documentos | Se quedan: son empresas, no personas |

## Decidido el 26/11/2026

- **Los nombres de pila se quedan en la historia** (puntos 2 y 3 de la tabla). En los archivos, los de los usuarios 1 y 2
  ya van por su función.
- **Confirmado ese día, sobre 711 versiones de archivos** (cada versión de `main` y de la rama de trabajo):
  - **Chats de Telegram:** ninguno de verdad. El único número con esa forma es el de ejemplo de `destinatarios.ejemplo.json`.
  - **Teléfonos:** ninguno de una persona. Hay dos: uno de mentira en cuatro bancos y el de contacto de la empresa en
    `turnos/parametros/empresa.json` (punto 6).
  - **Correos:** ninguno de una persona. 37 de prueba (`prueba.test`, `x.com`) y el de contacto de la empresa en
    `turnos/parametros/empresa.json` (punto 6).
  - **`destinatarios.json`:** fuera. Lo ignora `.gitignore`, ningún commit lo tocó y hoy ni siquiera existe en la PC.

## Lo que no sube nunca

- **Las otras 9 ramas y 35 de las 37 etiquetas** (el historial viejo). Revisadas por encima: 2,197 versiones de archivos
  y 75.6 MB, con `Setup_Conexion.js`, 3 CSV, 3 PDF, 120 imágenes y una implementación de Apps Script. Se quedan en la PC.
- Por eso el push es **por nombre**: `main`, la rama de trabajo y las dos etiquetas que están en esta historia
  (`base-2026-11-13` y `recepcion-2026-11-19`). Nunca `--all` ni `--tags`.

## Lo que falta para subir

1. **La dirección del repositorio y la firma** (nombre y correo `…@users.noreply.github.com`). Llegaron en blanco tres
   veces (25/11 por la tarde y por la noche, y 26/11).
2. **Reescribir los commits una sola vez**, con la firma de verdad (hoy van como «Pendiente») y sin el nombre del
   servidor de n8n (punto 1 de la tabla). Los nombres de pila se quedan. Cambian todos los identificadores de commit:
   los que citan los documentos se corrigen en la misma pasada. Antes, una copia del repositorio.
3. Volver a pasar esta revisión sobre el resultado, y subir **por nombre** (nunca todo).
