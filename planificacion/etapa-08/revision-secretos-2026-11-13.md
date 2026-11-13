# Revisión de secretos antes del primer push (13/11/2026)

Termina la revisión del 10/11 (repetida el 11/11) sobre lo que hay hoy. Este documento no lleva ningún valor real: los nombres van como `u<n>` o `t<n>`, y los identificadores, tapados.

## Qué se revisó

- **Los 584 archivos que entrarían en la foto:** los versionados y `banco_muestras.py`, que entra con el próximo commit.
- **Cada archivo se buscó contra 89 valores reales:**
  - 16 claves de los `.env` de la raíz y de `turnos` (más 3 que no son secretas);
  - el token del tablero;
  - de la base `Recepcion`: 4 chats y 4 nombres de Telegram, 23 correos y 26 nombres de usuarios del WMS, los códigos de las 3 puertas, las 3 pantallas y 2 vinculaciones, y 4 valores de `turnos.meta`, entre ellos la `sal`.
- **Además, patrones de claves conocidas:** tokens de bot de Telegram, claves de Google, llaves privadas, tokens de GitHub, contraseñas escritas en el código, implementaciones e ID de Apps Script, IP privadas y correos por dominio.
- **Y los archivos de más de 10 MB.**

## Limpio

- **Ninguna clave real aparece:** ni del SIC, ni de la API, ni del bot, ni de n8n, ni de la `sal`. Tampoco ningún chat de Telegram, correo de usuario ni código de puerta, pantalla o vinculación.
- **Ningún patrón de clave:** cero tokens de Telegram, Google o GitHub, cero llaves privadas y cero contraseñas escritas en el código.
- **Ningún archivo de más de 10 MB.**
- **Siguen fuera por `.gitignore`:** los `.env`, `destinatarios.json`, `TOKEN_PARA_APPS_SCRIPT.txt`, `.clasp.json`, `data/`, `entregas/`, los logs y las bases. El gancho de `pre-commit` sigue activo.
- **Los correos que aparecen** son de prueba (`prueba.test`, `x.com`) y uno real: el de `empresa.json` (punto 8).

## Lo que sí aparece: datos reales que no son claves

| # | Qué | Dónde | Propuesta |
|---|---|---|---|
| 1 | **Nombres y apellidos de personas reales del WMS** usados como datos de prueba o de ejemplo: u12 (24 veces en 13 archivos), u16 (11 en 9), u22 (5 en 3), u13 (1), u23 (1), u5 (1). Además t1, el nombre de Telegram de una persona, como aprobador de ejemplo | Bancos del bot y del cierre (`banco_bot_auditoria`, `banco_semana_auditoria`, `banco_cierre_diario`, `banco_cierre`, `n8n/probar_flujo_auditoria.js`), del servicio (`banco_rol`, `banco_viajes`, `escenario_capturas`), `turnos/preparar_funciones.py` (los dos encargados del 101), `turnos/eventos.py`, un comentario de `src/lectura.py` (con dos nombres de pila más), `DICCIONARIO_DATOS.md` y documentos de las etapas 4 a 6 | **Cambiarlos por nombres inventados** antes de la foto. Los ID de usuario (6 y 7) se quedan. Se corren otra vez las dos regresiones |
| 2 | **El nombre completo de Victor** como aprobador de ejemplo | `banco_cierre.py` (3), `DICCIONARIO_DATOS.md` (2) | Inventado también, salvo que prefieras dejarlo. En los documentos, «decisión de Victor» se queda |
| 3 | **Cuentas de correo por su usuario, sin dominio:** la que publica el original, la del clon y la de Victor (15 veces) | 7 documentos de las etapas 2, 2b y 5 | Cambiarlas por «la cuenta que publica», «la cuenta del clon» y «la de Victor» |
| 4 | **Identificadores de Google:** el ID del proyecto de Apps Script del **original**, la implementación del clon y el ID del libro del clon | `WMS - CLON/PLAN_SUBIDA_AL_ORIGINAL.md` (el del original); `planificacion/etapa-05/README.md` (la implementación); `WMS - CLON/Controller_Turnos.js`, `planificacion/etapa-02/plan.md` y `pruebas_wms/recoger.test.js` (el libro) | **Tapar los de los documentos.** El `.gitignore` ya dice que el ID del script no se versiona. El del código (`TURNOS_LIBRO_CLON`) se queda: el clon lo usa para saber que es el clon, y el libro solo se abre con una cuenta del dominio |
| 5 | **El usuario del bot viejo** (@…) | 2 documentos de las etapas 4 y 5 | Taparlo. TI crea un bot nuevo |
| 6 | **Rutas de Drive** («Mi unidad…») de los `.env`, sin correo ni nombre de usuario | Documentos y valores por omisión de `turnos/config.py` y `turnos/preparar.py` | Se quedan |
| 7 | **IP privadas de la laptop** | 36 archivos: documentos, bancos y casos de salud | Se quedan: son de la red interna y no se alcanzan desde afuera |
| 8 | **El correo de contacto de la empresa** (hotmail), el que sale impreso en el conduce | `turnos/parametros/empresa.json` | Pendiente desde el 11/11: si no lo quieres en GitHub, pasa a un archivo fuera de git |
| 9 | **121 imágenes:** capturas y maquetas de las etapas 3 a 6. No se pueden revisar por texto. Las de la etapa 5 salen de `escenario_capturas.py`, que usa a una persona real (u13) como chofer | `planificacion/etapa-03/capturas-f7` (47), `etapa-04/diseno-2026-11-02` (19), `etapa-04/informe-2026-10-29` (22), `etapa-05/capturas` (32), `etapa-06` (1) | **Dejarlas fuera de la foto de GitHub**: quedan en la PC. Rehacerlas con nombres inventados es más trabajo y no lo pide nada |

## Lo que se hizo (visto bueno del 13/11/2026)

1. **Nombres reales → inventados** en bancos, scripts y documentos: 24 personas y 3 nombres de pila sueltos, comparando sin tildes ni mayúsculas y con límites de palabra.
   - **Los encargados del 101** salieron de `turnos/preparar_funciones.py`. Pasaron a `turnos/parametros/encargados.json`, que no se versiona; se versiona `encargados.ejemplo.json`. Sin el archivo, el script lo dice y termina con 78.
   - **Además,** los apellidos de tres operadores en un comentario de `src/auditoria_wms.py` pasaron a «el operador A, B y C», y el nombre de pila de un usuario real que hacía de Admin en los bancos, a uno inventado.
   - **Se quedan:** «D' Plásticos Edison» (la empresa), el nombre del almacén 203 en `src/ajustes.py` y los nombres de pila comunes (Ana, Carla, Pablo…) que son personajes genéricos de las pruebas.
2. **El nombre completo de Victor** pasó a uno inventado en los bancos y en el diccionario. En el «aprobado por» de los parámetros iniciales (`cierre_semanal/cargar.py`, código) quedó «Victor». En los documentos, «decisión de Victor» se queda.
3. **Las cuentas de correo** pasaron a su función: «la cuenta del clon», «la cuenta que publica el original», «la cuenta de Victor».
4. **Los ID de Google de los documentos**, tapados. `TURNOS_LIBRO_CLON` y su prueba se quedan.
5. **El usuario del bot viejo**, tapado.
6. y 7. Las rutas de Drive y las IP privadas se quedan.
8. El correo de `empresa.json` se queda.
9. **Las 121 imágenes de `planificacion/`** pasaron al `.gitignore` y salieron del índice. Siguen en la PC.

**Además:**
- **`Documents/Respaldos-git` no se sincroniza con nada.** Windows no redirige Documentos a OneDrive, sus archivos no tienen marcas de OneDrive y Google Drive para escritorio no respalda carpetas locales (solo monta G:). No hubo que moverla.
- **`migracion-servidor.md`** tiene una sección nueva, la 9b: en producción todos los secretos son nuevos.

## Cómo se sube (lo aprobado el 10/11)

1. Se aplican las propuestas que apruebes y se corren las dos regresiones: la del cierre y la del servicio.
2. Se hace una rama `main` nueva, sin historia, con una sola foto del código, firmada con el nombre y el correo `…@users.noreply.github.com` que digas. Se le pone la etiqueta `base-2026-11-13`.
3. Se agrega el remoto privado y se suben **solo** `main` y esa etiqueta.
   - El historial viejo, que sí tuvo claves, nunca sube. Queda en esta PC y en el respaldo `Documents/Respaldos-git` del 10/11.
4. Después se trabaja sobre `main`: commit, etiqueta y push por fase. Las ramas viejas quedan solo en la PC.

## Lo que necesito de ti

- **El repositorio privado, creado en GitHub, y su dirección.** En esta PC no está `gh`, así que no lo puedo crear yo.
- **El nombre y el correo `…@users.noreply.github.com`** con que salen los commits.
- **Tu visto bueno a las propuestas 1 a 9,** sobre todo la 1, la 4, la 8 y la 9.
- **El primer push pide entrar a GitHub** en una ventana del navegador (Git Credential Manager). Esa entrada la haces tú.
