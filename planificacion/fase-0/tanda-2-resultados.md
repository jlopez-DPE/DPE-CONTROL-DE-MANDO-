# Fase 0 · Tanda 2 — resultados de la prueba dentro del clon

La prueba la hace quien entra al clon como Admin, por partes, con la hoja `tanda-2-prueba-en-el-clon.md`. Aquí queda lo
que va saliendo.

| Qué | Versión del clon | Resultado |
|---|---|---|
| Bloque A (la sesión que se renueva) | 129 | Pasó: «todo bien» (30/11/2026) |
| Bloque B y C1 a C5 · Parte 1, la consola | 131 | **Pasó: 54 de 54** (30/11/2026, 10:07 a. m.) |
| Bloque B y C1 a C5 · Parte 2, el recorrido | 131 | Pasó, dicho por quien prueba: «todo bien» (30/11/2026, 10:13 y 10:52 a. m.) |
| Bloque B y C1 a C5 · Parte 3, el usuario sale de la sesión | 131 | Pasó, dicho por quien prueba: «todo bien» (10:52 a. m.) |
| Bloque B y C1 a C5 · Parte 4, la sesión vencida | 131 | Pasó, dicho por quien prueba: «todo bien» (10:52 a. m.) |
| Bloque B y C1 a C5 · Parte 5, cifras y «Ejecuciones» | 131 | **Cifras: 140 de 140 cuadran, y la llamada del Centro de mando tarda lo mismo** (10:26 a. m.). «Ejecuciones» y el activador huérfano: «todo bien» (10:52 a. m.) |

| C6, el conteo · seis partes (`tanda-2-c6-prueba-en-el-clon.md`) | 132 y 133 | **Probado dentro del clon el 30/11/2026** (consola 39 de 39; lo demás, «todo bien.» a las 11:54 a. m.). Queda abierto lo que cuesta la sesión: 0.8 s por llamada |

| C7, C8 y C10, el Monitor y lo común (`tanda-2-c7-prueba-en-el-clon.md`) | 134 | **La consola pasó: 49 de 49** (30/11/2026, 12:21 p. m.). De las cinco cosas que se ven y de las cifras no llegó respuesta |
| Bloque F: el margen del Kárdex (`tanda-2-f-prueba-en-el-clon.md`) | — | Hecho en esta PC el 30/11/2026; **sin subir**: va con el bloque E |
| Bloque E: guardar rápido, el candado y `WMS_Auditoria` (`tanda-2-e-prueba-en-el-clon.md`) | — | Hecho en esta PC el 30/11/2026; **sin subir**: espera la respuesta por la versión 136 |
| La sesión cada 30 segundos y el reingreso (`tanda-2-sesion-prueba-en-el-clon.md`) | 136 | Pendiente. La versión 135 (12:51 p. m.) no arrancó en el clon; la 136, con la página aligerada, está desde la 1:59 p. m. |

**La ronda del bloque B y de C1 a C5 quedó probada dentro del clon el 30/11/2026 a las 10:52 a. m.** De las cinco partes,
dos dejaron evidencia que se puede volver a mirar (la consola, 54 de 54, y las cifras, 140 de 140); las otras tres
quedan con la palabra de quien las hizo, que es como se acordó.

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
recorrido entero (solo los 31 reportes llevan más): o parte ya estaba hecha de antes, o se miró una parte. Se le
preguntó en el chat a las 10:15 y otra vez a las 10:28 a. m., con las demás partes en una lista numerada.

**La respuesta, a las 10:52 a. m. (24 minutos después): «todo bien».** No detalló qué recorrió; se toma como la lista
entera. Lo que respalda a esta parte, aparte de su palabra: las cifras del Centro de mando cuadran 140 de 140 con el
código nuevo, y el recorrido local (`recorrido.js`, 71 comprobaciones) pasa. Lo que no tiene otro respaldo: los 31
reportes contra el SIC, que solo se pueden correr dentro del clon.

### Parte 3 · El usuario sale de la sesión — «todo bien» (30/11/2026, 10:52 a. m.)

Crear un cíclico de prueba con un producto («PRUEBA TANDA 2»), verlo en «Mis Tareas», y con el usuario de almacén ver
solo lo de su almacén. La tarea de prueba se queda en el clon. Se puede volver a mirar en la copia a Drive de esa noche
(la hoja de conteos trae quién la creó).

### Parte 4 · La sesión vencida no saca a nadie — «todo bien» (30/11/2026, 10:52 a. m.)

Cerrar la sesión en el servidor desde la consola, volver a pulsar «Mis Tareas», ver el acceso con «Tu sesión venció»,
escribir la clave y quedar en «Mis Tareas» con su lista. Es el mismo recorrido que `recorrido.js` hace en esta PC.

### Parte 5 · Cifras y «Ejecuciones» — las cifras, **140 de 140**; «Ejecuciones», «todo bien»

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

**«Ejecuciones» y el activador huérfano (`motorImportarAutomatico`):** «todo bien» (10:52 a. m.), a las dos preguntas
(`turnosRecoger` sin rojo y ningún rojo que no sea de las pruebas; el activador, borrado). Desde aquí no se puede ver el
editor del clon: queda con la palabra de quien entró.

**Lo que falta de esta ronda y no depende de nadie:** la copia a Drive de la noche del 30/11 sale con las funciones
renombradas del bloque B. Se revisa el 01/12 con la misma revisión del cierre que pasó la del 26/11.

---

## Paso C6, el conteo (versión 132, en el clon desde el 30/11/2026 a las 11:11 a. m.)

La hoja es `tanda-2-c6-prueba-en-el-clon.md`, seis partes.

| Parte | Resultado |
|---|---|
| 1 · La consola, sin sesión | **Pasó: 39 de 39** (30/11/2026, 11:20 a. m.) |
| 2 · Un conteo, hasta dejarlo contando | Pasó, dicho por quien prueba: «todo bien.» (30/11/2026, 11:54 a. m.) |
| 3 · La sesión vence a mitad del conteo | Pasó, dicho por quien prueba: «todo bien.» (11:54 a. m.) |
| 4 · Cuánto tarda guardar un renglón | **Medido** (11:34 a. m., versión 132): la sesión agrega unos 0.8 s por llamada. La medida paso por paso (versión 133), pendiente |
| 5 · Cerrar el conteo | Pasó, dicho por quien prueba: «todo bien.» (11:54 a. m.) |
| 6 · «Ejecuciones» | Pasó, dicho por quien prueba: «todo bien.» (11:54 a. m.) |

### Parte 1 · La consola, sin sesión — **39 de 39, todas OK** (30/11/2026, 11:20 a. m.)

Lo que imprimió la consola del clon, tal cual:

```
OK   obtenerDetalleConteo_ → no existe para el navegador
OK   getEstadoLogistico_ → no existe para el navegador
OK   getHeaderInfoRapido_ → no existe para el navegador
OK   guardarAvanceConteo_ → no existe para el navegador
OK   registrarImpresionConteo_ → no existe para el navegador
OK   agregarProductoExtraConteo_ → no existe para el navegador
OK   calcularDiferencias_ → no existe para el navegador
OK   guardarYFinalizar_ → no existe para el navegador
OK   cerrarConRecuento_ → no existe para el navegador
OK   cerrarConAjuste_ → no existe para el navegador
OK   guardarReferenciaSIC_ → no existe para el navegador
OK   cancelarConteo_ → no existe para el navegador
OK   enviarHojaConteoManual_ → no existe para el navegador
OK   el detalle de un conteo, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el detalle de un conteo, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el estado logístico de un conteo, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el estado logístico de un conteo, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el encabezado de un conteo, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el encabezado de un conteo, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar un renglón, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar un renglón, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   imprimir la hoja, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   imprimir la hoja, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   agregar un producto, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   agregar un producto, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el reporte de discrepancias, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   el reporte de discrepancias, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   finalizar, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   finalizar, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar a recuento, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar a recuento, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cerrar con ajuste, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cerrar con ajuste, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar la referencia del SIC, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   guardar la referencia del SIC, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cancelar un conteo, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   cancelar un conteo, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar el reporte por correo, sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   mandar el reporte por correo, con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
FIN · 39 pruebas · todas OK · 30/11/2026, 11:20:20 a. m.
```

**Qué prueba:** en el clon, las trece funciones del conteo no contestan sin sesión ni con una sesión inventada (ni
guardar, ni cancelar, ni mandar el correo), y la parte interna de cada una no existe para el navegador.

### Parte 4 · Cuánto tarda guardar un renglón — medido (30/11/2026, 11:34 a. m.)

Lo que imprimió la consola del clon, tal cual (cinco guardados seguidos del primer renglón de la tarea de prueba):

```
guardar 1: ida y vuelta 12711 ms · en el servidor: sesión 859 ms + guardar 5608 ms
guardar 2: ida y vuelta 9296 ms · en el servidor: sesión 778 ms + guardar 2444 ms
guardar 3: ida y vuelta 6418 ms · en el servidor: sesión 628 ms + guardar 3255 ms
guardar 4: ida y vuelta 7628 ms · en el servidor: sesión 1159 ms + guardar 3374 ms
guardar 5: ida y vuelta 6649 ms · en el servidor: sesión 678 ms + guardar 3079 ms
FIN · el renglón quedó como estaba en pantalla · 30/11/2026, 11:34:35 a. m.
```

| | Mínimo | Mediana | Máximo |
|---|---|---|---|
| Ida y vuelta (lo que tarda en volver la respuesta) | 6.4 s | 7.6 s | 12.7 s |
| En el servidor, guardar (lo que ya tardaba) | 2.4 s | 3.3 s | 5.6 s |
| En el servidor, la sesión (lo que agrega la tanda 2) | 0.6 s | 0.8 s | 1.2 s |
| Lo demás: el viaje y el arranque de Apps Script | 2.5 s | 3.1 s | 6.2 s |

**Lo que dice, sin adornos:**

1. **La sesión cuesta unos 0.8 segundos por llamada. Es más de lo que yo suponía** (no lo había medido; el plan pedía
   medirlo aquí y por eso está medido). Sobre los 3.3 s que ya tardaba guardar en el servidor, es un 25 % más.
2. **Guardar un renglón ya era lento antes de este cambio:** unos 3 segundos en el servidor y de 6 a 13 de ida y vuelta.
   La función lee enteras las dos hojas de conteos (encabezados y renglones) para escribir dos celdas.
3. **Quien cuenta no espera ese tiempo:** la pantalla manda el renglón y deja seguir escribiendo. Lo que crece es el
   tiempo que cada guardado ocupa el servidor; con mucha gente contando a la vez, eso suma.
4. **Lo que esta medida no separa:** una parte de «sesión» puede ser el costo de abrir el libro, que el guardado pagaba
   de todos modos (antes lo pagaba dentro de «guardar»). La sesión hace siete u ocho llamadas a los servicios de Google
   (la caché, la hoja de usuarios, cuántas filas y columnas tiene, dos lecturas, y volver a guardar la sesión).

**Qué sigue:** medir paso por paso en qué se van esos 0.8 s y recortarlos sin tocar la decisión de la dirección (releer
los usuarios en cada llamada). Después, repetir esta misma medida. Las partes 2 y 3 quedan por confirmar: la medida
enseña que el conteo estaba abierto y que guardar con sesión funciona (cinco guardados sin error), nada más.

**30/11/2026, 11:46 a. m.: versión 133 en el clon (commit `47f65c0`), solo para medir.** La sesión y el guardado anotan
cuánto tarda cada paso, y guardar un renglón lo devuelve. No cambia lo que hace el WMS (83 archivos, iguales a la carpeta
local; antes de subir, el clon tenía exactamente lo de la 132). El texto de la Parte 4 de la hoja ya imprime los pasos.
Con esa medida se decide qué recortar; lo que salga se anota aquí debajo.

**30/11/2026, 11:54 a. m.: «todo bien.»** a las cuatro preguntas numeradas que quedaban del paso C6 (la Parte 2: agregar un item, imprimir y
los `1` guardados al volver a abrir; la Parte 3: «Tu sesión venció» y el `2` guardado; la Parte 5: finalizar, recuento, ajustar,
Discrepancias, Ref. SIC y Enviar; la Parte 6: «Ejecuciones» sin rojos que no sean de las pruebas). En el mismo mensaje se le había pedido
repetir la medida con el texto nuevo (el que imprime los pasos): **eso no llegó**, y se le volvió a pedir.

**30/11/2026, hacia las 11:55 a. m.:** en vez de la medida, quien prueba escribió que no siente avances en el proyecto. Se le
contestó para qué es esto y dónde va, y se cambió la forma de trabajar: una sola prueba corta por bloque. La medida paso por
paso ya no se le pide: desde la versión 134 sale con las «Cifras para el cotejo».

**30/11/2026, 12:21 p. m.: la consola del cierre del bloque C, 49 de 49** (versión 134): las 15 funciones del Monitor y de lo
común rechazan sin sesión y con una sesión inventada, sus trabajos son privados, y `formatMoney` y `_stripMoney` ya no
existen para el navegador. Llegó junto con las respuestas de la dirección al informe; de la parte 2 (cinco cosas que se
ven) y de la 3 (las cifras) no llegó nada, y no se volvió a pedir: la dirección ordenó un solo mensaje por bloque.

**30/11/2026, poco antes de la 1:26 p. m.: la versión 135 no arranca en el clon.** Lo vio quien prueba: la pantalla se
queda en el esqueleto, sin el acceso. En la consola: «Uncaught SyntaxError: Failed to execute 'write' on 'Document':
Invalid or unexpected token», justo después de «Carga Vistas Completa.»; el último guion de la página (`Global_JS`) no
corre. **A la 1:26 p. m. la V40 volvió a la versión 133.**

- **Lo que se sabe:** con la 135 la página entera (Index con todo lo que incluye) llegó a 1,048,542 bytes: le faltaban 34
  para el mebibyte (1,048,576). La 131 pesaba 1,043,768; la 132 y la 133, 1,044,548; la 134, 1,045,252. Lo que cambió en
  la página entre la 133 y la 135 es código corriente (el envoltorio, el reingreso, un enlace). Armada en esta PC, la
  misma página corre bien en Edge (el recorrido, 86 de 86), y ahí pesa más de un mebibyte: al navegador el peso no le
  estorba. El daño aparece al servirla Apps Script.
- **Lo que no se sabe:** que el peso sea la causa. Google no documenta un tope para la página, y en dos búsquedas no
  encontré a nadie que lo cuente. Es la explicación que mejor casa con lo visto (el daño está al final de la página, donde
  va `Global_JS`, y aparece justo al llegar al mebibyte), no una causa probada. Tampoco se sabe si la página de la versión
  134 cargaba: nadie la recargó.
- **Lo hecho (commit `3966725`; versión 136, en el clon desde la 1:59 p. m.):** `include()` entrega lo incluido aligerado
  (`_aligerar_`, en `Main.js`): quita del marcado los comentarios, la sangría, los espacios del final y los renglones en
  blanco. Los guiones y los estilos salen byte por byte. La página baja a 1,009,687 bytes (38,715 menos). El contenido es
  el de la 135: la sesión cada 30 segundos y el reingreso.
- **Cómo sé que no cambia nada más:** los 34 guiones y estilos son los mismos, byte por byte; el marcado es el mismo
  salvo espacio en blanco y comentarios; y las 14 pantallas del recorrido se pintan igual que antes, elemento por
  elemento (dónde queda cada uno, cuánto mide y el texto que se ve). 398 pruebas de Node, 86 del recorrido y 131 del
  Centro de mando.
- **Para que no vuelva a pasar sin aviso:** `pruebas_wms/pagina.test.js` falla cuando a la página le faltan 8 KB para el
  mebibyte. Hoy quedan 30 KB hasta ahí. Las pruebas de esta PC no podían ver esta avería: la página es correcta; se daña
  al servirla.
- **Lo que dirá la versión 136:** si carga, la avería de la 135 no estaba en el código de los guiones (son los mismos,
  byte por byte): era el peso, o algo que pasa al llegar ahí. Si no carga, la V40 vuelve a la 133 y se busca por partes
  entre la 134 y la 135.
- **Queda para la dirección:** 30 KB no alcanzan para E, F y M2 (la página creció 78 KB entre el 23 y el 30/11). Hay que
  decidir cómo se saca peso de la carga inicial. Lo más grande es el Monitor: 516 KB, la mitad de la página.

**30/11/2026, 2:40 p. m.: cuatro bancos estaban rotos desde el bloque B y nadie lo había visto.** Al correr el banco de
extracción (para comprobar que el cierre ignora `WMS_Auditoria`) falló otra comprobación suya: llamaba a
`exportarInstantanea`, que desde el 26/11 se llama `exportarInstantanea_`. Miré los demás: el de conteos en la base, el de
devoluciones y el del packing también llamaban a funciones del WMS por el nombre de antes. **La producción nunca estuvo
afectada:** son herramientas de comprobación, y no corren con las pruebas. Corregidos los cuatro y corridos entre dos
vueltas del cierre: todos pasan. `pruebas_wms/bancos.test.js` vigila desde hoy que lo que los bancos nombran exista en el
WMS (commit `a66b610`).

## La 135 y la 136 no arrancaron en el clon: dos barras dentro de un texto (30/11/2026)

**No era el peso de la página.** La versión 136, 39 KB más liviana que la 133, tampoco arrancó (quien prueba la recargó
a las 5 p. m.). Lo del mebibyte fue una coincidencia: la 135 quedó a 34 bytes.

**Lo que se encontró** comparando lo bajado de la 133 (carga) con la 135 y la 136 (no cargan):

- La 135 trajo el primer «//» dentro de un texto de todos los guiones de la página: `destino.indexOf('https://')`, en
  `Global_JS.html` (el enlace «No soy esa persona» del reingreso).
- Antes no había ninguno. Lo único parecido eran dos expresiones regulares del Monitor con las barras escapadas, que
  siempre han cargado.
- Al servir la página, Apps Script quita los comentarios `//` de los guiones, y corta también ese texto. Queda un texto
  sin cerrar: «Invalid or unexpected token», el error que salió en la consola del clon. El guion entero (el último de la
  página) no corre, y por eso no aparecía el acceso.
- En esta PC nadie le quita nada a la página: es correcta, y ni las pruebas ni el recorrido lo veían.

**La prueba de que era eso:** la versión 137 fue la 136 tal cual más ese único renglón (se compara `'https:'`, sin las
dos barras). Subió a las 5:22 p. m. desde una carpeta aparte, sin los bloques E y F. **Cargó.**

**Para que no vuelva a pasar:** `pruebas_wms/pagina_barras.test.js` recorre los guiones de la página sabiendo qué es
código, texto, plantilla, expresión regular o comentario, y falla si hay «//» dentro de un texto o de una plantilla.
Comprobado que falla contra la 136. Regla: una dirección se compara por `'https:'` o se arma por partes.

**Lo que queda por decidir:** lo que aligera la página al servirla (versión 136) se hizo para una causa que no era. No
hace daño y la página pesa 39 KB menos, pero ya no hay prueba de que haga falta para cargar. La dirección dijo quitarlo
cuando el Monitor cargue al abrirlo: sigue así salvo que diga otra cosa.

**Después, la versión 138 (5:33 p. m.):** los bloques E y F juntos, la medida del aligerado y el arreglo. Antes de
subir: la orden completa de antes de subir («LISTO PARA SUBIR», 12 pasos) y las 436 pruebas de Node. Quien prueba tiene
las dos pruebas en un solo mensaje.
