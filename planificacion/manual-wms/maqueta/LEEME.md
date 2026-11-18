# Maqueta del Manual de uso del WMS

> **Aprobada el 18/11/2026 y ya programada en el clon.** Desde entonces el manual de verdad vive en `WMS - CLON/`
> (`Controller_Manual.js`, `View_Manual.html`, `ManImg_*.html`, `Manual_Capturas.html`) y sus herramientas en
> `pruebas_wms/manual/`. Esta carpeta queda como constancia de lo que se aprobó: no se edita ni se arma de nuevo.

Propuesta del 18/11/2026: poner en el WMS el mismo manual de la Plataforma Comercial (lecciones con fotos numeradas,
casos prácticos, prueba final y avance). **Nada de esto está instalado en el WMS**: es la maqueta para aprobar cómo se
ve y el tono, con una sola lección completa («Contar una tarea»).

## Qué hay

- `fuente/Controller_Manual.js`: el servidor, adaptado de `77_Manual.gs` de la Comercial (borrador, sin pruebas todavía).
- `fuente/cabecera.txt`, `estilos_wms.txt`, `contenido.txt`: lo propio del WMS (las cuatro ayudas, los colores y las lecciones).
- `fuente/View_Manual.html`: la vista ya armada. El motor es el de la Comercial, copiado con tres cambios.
- `ManImg_conteo.html` y `Manual_Capturas.html`: la foto de la pantalla de conteo y sus marcas.

## Cómo se rehace

```
node armar_pantalla.js   # la pantalla de conteo del WMS de verdad, con datos inventados → pantalla_conteo.html
node capturar.js         # la foto y sus marcas (Edge sin ventana) → ManImg_conteo.html y Manual_Capturas.html
node armar_vista.js      # la vista del WMS con el motor de la Comercial → fuente/View_Manual.html
node armar_maqueta.js    # el WMS de verdad con la pestaña «Manual» → salida/manual.html
node fotos_maqueta.js    # las capturas de la maqueta → capturas/
```

`armar_vista.js` lee `C:/Users/Owner/Desktop/Gestion Comercial/Vista_Manual.html` (el proyecto de la Comercial bajado a
esta PC). Solo se lee: de esa carpeta no se sube nada.

No usa librerías: Node y el Edge que ya está instalado. Los nombres de persona son inventados; los productos son del
catálogo, con cantidades inventadas.
