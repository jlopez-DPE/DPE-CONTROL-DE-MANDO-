# La historia rehecha, antes del primer push (02/12/2026)

Sigue a `revision-secretos-2026-11-25.md`. Este documento no lleva ningún valor real.

## Qué pidió la dirección

- 01/12: «usa el nombre y el correo privado de la cuenta de GitHub con que vas a subir (jlopez-DPE), sacados de la cuenta
  misma. Enséñamelos antes del primer push y espera mi «sí».»
- 02/12: «Firma de los commits: sí. jlopez-DPE <282310103+jlopez-DPE@users.noreply.github.com>. Rehaz la historia una
  vez, repite la revisión y avísame antes de subir.»

## Qué se hizo, una sola vez

| Qué | Antes | Ahora |
|---|---|---|
| Firma de cada commit (autor y quien lo guardó) | `Pendiente <pendiente@users.noreply.github.com>` | `jlopez-DPE <282310103+jlopez-DPE@users.noreply.github.com>` |
| El nombre del servidor de n8n | En 13 versiones de 3 documentos | En ninguna: dice `[servidor de n8n]` |
| Identificadores de commit | Los de antes | Otros: cambian todos |

- **Ramas rehechas:** `main` (1 commit), `login-wms` (230) y `reporte-packing` (2, que es parte de `login-wms`).
- **Etiquetas movidas a la historia nueva:** `base-2026-11-13` y `recepcion-2026-11-19`.
- **Lo que no se tocó:** las otras ramas y etiquetas del historial viejo, que no suben nunca.
- Los tres documentos: `cierre_semanal/DICCIONARIO_DATOS.md`, `planificacion/etapa-06/plan.md` y
  `planificacion/etapa-07/migracion-servidor.md`. En sus versiones de hoy el nombre ya no estaba (se quitó el 25/11).
- **Los nombres de pila se quedan en la historia** (decidido el 26/11).

## Lo que se comprobó, commit por commit, contra la historia de antes

- Los mismos 230 commits, en el mismo orden.
- Las mismas fechas y los mismos mensajes, en los 230.
- Una sola firma en toda la historia que se sube.
- El mismo contenido, salvo los tres documentos, en los 47 commits que traían alguna de esas 13 versiones.
- **La rama de trabajo, hoy, tiene exactamente el mismo contenido que antes.**
- El nombre del servidor de n8n no está en ninguna de las 1,333 versiones de archivos, ni en ningún mensaje.

## La revisión, repetida sobre la historia nueva

Los mismos dos guiones de las revisiones del 25/11 y del 30/11. Ninguno imprime un valor.

- **Por el nombre del archivo y por patrones** (1,333 versiones, 595 archivos): nada nuevo. Lo que sale es lo que ya
  estaba decidido que se queda: las fotos del manual (del simulador), el número del libro del clon, las IP privadas y de
  ejemplo, los correos de prueba, el teléfono y el correo de contacto de la empresa y el chat de ejemplo.
- **Contra 69 valores reales y 67 nombres de personas:** ninguna clave, ningún token, ningún apellido, correo ni chat de
  una persona.
- **Dos «aparece» que no estaban explicados, y lo que son:**

| Qué | Dónde | Qué es |
|---|---|---|
| Un tramo de la dirección de n8n | `cierre_semanal/DICCIONARIO_DATOS.md`, en sus 11 versiones | **El nombre del webhook** (la última parte de su ruta). Sin el servidor y sin el secreto, que va en la cabecera. Estaba desde siempre |
| El nombre de un usuario del WMS | `pruebas_wms/autoprueba.test.js` | El del usuario de prueba PRB3. No es una persona |

- **Pregunta a la dirección, antes de subir:** el nombre del webhook, ¿se queda? Si no, sale del documento y de la
  historia en una pasada más, antes del primer push.

## Lo que queda en esta PC y no sube

- **Dos copias del repositorio como estaba antes,** fuera de él, en el Escritorio: la carpeta
  «App investigacion Productos - respaldo git 2026-12-02» (un paquete de git comprobado y la carpeta `.git` entera).
- Dentro del repositorio, las ramas de antes quedan bajo `refs/original/`. No suben: el push es por nombre.
- El mapa de identificadores, de antes a ahora: `historia-rehecha-mapa.txt`, junto a este documento.
- Los identificadores que citaban los documentos (56 citas en 5 archivos) se pusieron al día en el commit siguiente.

## Lo que falta para subir

1. **El «sí» de la dirección para el push** («avísame antes de subir»).
2. La respuesta sobre el nombre del webhook.
3. El push, **por nombre:** `main` y `login-wms`. Nunca `--all` ni `--tags`.
