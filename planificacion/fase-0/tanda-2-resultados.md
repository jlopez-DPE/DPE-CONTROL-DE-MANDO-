# Fase 0 · Tanda 2 — resultados de la prueba dentro del clon

La prueba la hace quien entra al clon como Admin, por partes, con la hoja `tanda-2-prueba-en-el-clon.md`. Aquí queda lo
que va saliendo.

| Qué | Versión del clon | Resultado |
|---|---|---|
| Bloque A (la sesión que se renueva) | 129 | Pasó: «todo bien» (30/11/2026) |
| Bloque B y C1 a C5 · Parte 1, la consola | 131 | **Pasó: 54 de 54** (30/11/2026, 10:07 a. m.) |
| Bloque B y C1 a C5 · Parte 2, el recorrido | 131 | Dicho por quien prueba: «todo bien» (30/11/2026, 10:13 a. m.). **Falta confirmar qué alcanzó a recorrer** |
| Bloque B y C1 a C5 · Parte 3, el usuario sale de la sesión | 131 | Pendiente |
| Bloque B y C1 a C5 · Parte 4, la sesión vencida | 131 | Pendiente |
| Bloque B y C1 a C5 · Parte 5, cifras y «Ejecuciones» | 131 | **Cifras: 140 de 140 cuadran, y la llamada del Centro de mando tarda lo mismo** (30/11/2026, 10:26 a. m.). Falta mirar «Ejecuciones» |

---

## Bloque B y C1 a C5 (versión 130 a las 9:30 a. m.; versión 131 a las 9:46 a. m. del 30/11/2026)

### Lo primero que salió: un error mío en la versión 130

A los quince minutos de subir la versión 130, la consola del clon enseñó, al entrar:

```
Error init recepcion: Error: Entró otra persona: lo que estaba a medias no se guardó.
```

- **Qué era:** «Recepción» pedía la lista de sucursales al cargar la página, antes de que nadie entrara. Desde el paso C4
  esa lista pide sesión: fallaba, las sucursales no se cargaban, y el envoltorio tomaba el fallo por una sesión vencida.
- **El arreglo:** commit `8583307`, en el clon como versión 131 (83 archivos, iguales a la carpeta local).
- **Por qué no lo vieron las pruebas, y qué cambió:** está en `tanda-2-plan.md` («Cómo va», bloque C). Desde ese día
  `pruebas_wms/manual/recorrido.js` recorre la página entera antes de cada subida; contra la versión 130 falla en 35 de
  71 comprobaciones, con ese mismo texto.

También ese día: el texto de la consola pareció que «no hacía nada». No se había colgado: hace 30 llamadas al servidor,
una tras otra, y tarda unos dos minutos. La hoja de prueba ya lo dice.

### Parte 1 · La consola, sin sesión — **54 de 54, todas OK** (30/11/2026, 10:07 a. m., versión 131)

Lo que imprimió la consola del clon, tal cual:

```
OK   getWmsSheet → no existe para el navegador
OK   getWmsSheet_ → no existe para el navegador
OK   cleanID → no existe para el navegador
OK   cleanID_ → no existe para el navegador
OK   limpiarID → no existe para el navegador
OK   limpiarID_ → no existe para el navegador
OK   formatDateISO → no existe para el navegador
OK   formatDateISO_ → no existe para el navegador
OK   getPermisosUsuario → no existe para el navegador
OK   getPermisosUsuario_ → no existe para el navegador
OK   crearTareaConteo → no existe para el navegador
OK   crearTareaConteo_ → no existe para el navegador
OK   getDatosArticulosBatch → no existe para el navegador
OK   getDatosArticulosBatch_ → no existe para el navegador
OK   notificarCreacionTarea → no existe para el navegador
OK   notificarCreacionTarea_ → no existe para el navegador
OK   crearTareaInventarioGeneral → no existe para el navegador
OK   crearTareaInventarioGeneral_ → no existe para el navegador
OK   getDashboardKPIs → no existe para el navegador
OK   getDashboardKPIs_ → no existe para el navegador
OK   iaEstadoWMS → no existe para el navegador
OK   iaEstadoWMS_ → no existe para el navegador
OK   turnosEnHorario → no existe para el navegador
OK   turnosEnHorario_ → no existe para el navegador
OK   Mis tareas, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   Mis tareas, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un cíclico, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un cíclico, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un cíclico por clase, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un cíclico por clase, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un inventario general, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear un inventario general, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   buscar productos, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   buscar productos, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   buscar productos (lista), sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   buscar productos (lista), con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   órdenes pendientes, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   órdenes pendientes, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   sucursales, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   sucursales, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   productos de un proveedor, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   productos de un proveedor, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear una recepción, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   crear una recepción, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar el reporte de tránsito, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar el reporte de tránsito, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   recepciones de Logística, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   recepciones de Logística, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   detalle del cierre de Logística, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   detalle del cierre de Logística, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar en Logística, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar en Logística, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cerrar la conciliación de Compras, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cerrar la conciliación de Compras, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
FIN · 54 pruebas · todas OK · 30/11/2026, 10:07:58 a. m.
```

**Qué prueba:**

- Las doce funciones internas de la muestra (y su nombre nuevo, terminado en `_`) no existen para el navegador: el
  bloque B está en el clon.
- Las quince funciones de Mis tareas, Cíclico, Recepción y Logística no contestan sin sesión ni con una sesión
  inventada. Ninguna llegó a crear, guardar ni mandar nada.
- El servidor de verdad manda el texto con «Error: » delante. El envoltorio de la página busca el texto dentro del
  mensaje, no el mensaje exacto, así que lo reconoce igual (la Parte 4 lo comprueba con la pantalla abierta).

### Parte 2 · El recorrido por pantalla — «todo bien» (30/11/2026, 10:13 a. m.), por confirmar su alcance

La lista se entregó en el chat a las 10:11 a. m.: 13 pantallas y los 31 reportes como Admin, y después las pantallas del
usuario de almacén, sin montos. La respuesta, «todo bien», llegó unos dos minutos después. En dos minutos no cabe el
recorrido entero (solo los 31 reportes llevan más): o parte ya estaba hecha de antes, o se miró una parte. **Hasta que
quien prueba diga qué recorrió, esta parte no se da por completa.** Se le preguntó en el chat a las 10:15 a. m.

### Parte 3 · El usuario sale de la sesión — pendiente

### Parte 4 · La sesión vencida no saca a nadie — pendiente

### Parte 5 · Cifras y «Ejecuciones» — las cifras, **140 de 140**; «Ejecuciones», pendiente

**Las cifras** («Centro de mando» → «Mantenimiento» → «Cifras para el cotejo»), pegadas en el chat hacia las 10:25 a. m.
y cotejadas a las 10:26 con `cierre_semanal/cotejo_mando.py`, antes de la vuelta siguiente del cierre:

- **Revisión de las 10:08 (ejecución 4154): 140 cifras, todas cuadran** con la base del cierre, el archivo publicado y la
  línea base. Es el mismo cotejo de M1 (`planificacion/centro-de-mando/cotejo_m1.md`), ahora con el bloque B dentro: 451
  funciones cambiaron de nombre y el Centro de mando arma exactamente lo mismo.
- **El cargador corre con el código nuevo:** un disparador, última corrida a las 10:24:52, con el sobre de un disparador de
  verdad, señal al día y sin falla. El dato tenía 17 minutos y no salió ninguna banda.
- **Lo que tarda una llamada, igual que antes de la tanda 2:**

| Medida | Antes de la tanda 2 (26/11, versión 127, tres medidas) | Ahora (versión 131, una medida) |
|---|---|---|
| Llamada vacía, ida y vuelta | 3.3 a 3.7 s | 3.7 s |
| Llamada vacía, en el servidor | 0.4 a 0.8 s | 0.7 s |
| Portada sin recargar la página | 3.8 a 4.9 s (0.8 a 1.4 s en el servidor) | 4.0 y 4.1 s (0.9 y 1.1 s en el servidor) |

Las medidas de ahora caen dentro de lo que ya se medía. Ojo con lo que esto prueba: las llamadas del Centro de mando ya
releían los usuarios antes del bloque A, así que aquí no se ve lo que cuesta esa relectura en las pantallas que antes no
miraban la sesión (Mis tareas, Cíclico, Recepción, Logística). Eso no está medido: no hay una medida de la versión 129
ni un «antes y después» de esas pantallas. Queda para el paso C6, donde se va a medir cuánto tarda guardar un renglón de
un conteo. Las cifras llevan montos: no se guardan en el repositorio.

**«Ejecuciones» y el activador huérfano (`motorImportarAutomatico`):** pendientes de quien entra al editor del clon.
