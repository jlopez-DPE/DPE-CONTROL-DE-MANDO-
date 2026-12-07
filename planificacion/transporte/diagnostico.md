# Transportación · diagnóstico (etapa 1 de 3)

**Fecha:** jueves 03/12/2026. **Código:** ninguno; esta etapa no programa nada.

**Prioridad:** va detrás de M2. Si compite con M2 o con la presentación del viernes, gana M2.

**Fuentes:**

- la base del cierre, solo lectura, el 03/12 a las 11:29 y a las 11:38;
- el plan del 23/11 (`Módulo de Transportación.md`);
- la guía visual del Centro de mando (pestañas Centro de Mando y Transporte);
- el código del WMS y el de Gestión Comercial, este último solo leído.

Los otros dos entregables están en esta misma carpeta: [arquitectura.md](arquitectura.md) y [maqueta.html](maqueta.html), con sus fotos en `fotos/`. Las fotos se quedan en esta PC: desde la revisión de secretos del 13/11, las imágenes de `planificacion/` no van a GitHub.

## Lo esencial

- **Hoy el transporte se ve solo desde el packing:** qué se cargó y qué se facturó.
- **No se sabe si un envío salió, si se entregó ni cuándo volvió.**
  - 0 de 18,649 pedidos enviados desde junio de 2024 tienen fecha de entrega en el SIC.
  - De los 253 envíos desde el 01/11, ninguno tiene hora de salida.
  - Sus 1,607 renglones de pedido siguen en estado «Asignada».
- **Pants Móvil no deja rastro en las tablas de envío del SIC.** No sé dónde guarda lo que registra (pregunta 1, al final de [arquitectura.md](arquitectura.md)).
- **El cierre ya revisa parte del transporte** con 4 reglas: R05, R06, R07 y R13.
  - A las 10:26 de hoy había 20 casos del día a día y 21 de rezago.
- **La pestaña Transporte de la guía enseña más de 200 datos.** Unos 10 piden que alguien haga algo, y están repartidos en cinco lugares de la pantalla.

## 1. Lo que existe hoy y de dónde sale

### 1.1 SIC (solo se lee)

Datos al 03/12/2026. Los de «envío» salen de la copia que el cierre trae del SIC en cada pulso.

| Tabla del SIC | Qué guarda | Qué tan llena está |
| --- | --- | --- |
| `TvenFacturasEnvios` | El envío: fecha, chofer, vehículo, sucursal y estado | **Fecha:** llena, pero sin hora (0 de 253 envíos desde el 01/11).<br>**Cierre de ruta:** 9 envíos desde junio de 2024 (1 en el último año).<br>**Estado:** Completado 2,953 · Abierto 85 · Completa 7. |
| `TvenFacturasEnviosDetalle` | Cada pedido del envío y su entrega | **Fecha de entrega:** 0 de 18,649.<br>**Hora:** 0.<br>**Estado de recepción:** vacío en todos.<br>**Estado del renglón:** «Asignada» en los 1,607 desde el 01/11. |
| `TvenPedidosDetalleConfirmados` | Lo confirmado para cargar, por línea | Llena. La usan la capa de carga del WMS y el cierre. |
| `TsupChoferes` | Choferes | 37, contando falsos como «Clientes - transporte propio» y «Contratista». 21 tuvieron envíos en el año; 3 hacen el 59 %. |
| `TsupVehiculos` | Vehículos: placa, ficha, clase y tonelaje | **Total:** 15, de los cuales 13 son propios; los otros 2 son «Vehículo de cliente» y «Camión alquilado».<br>**Tonelaje:** solo en 5.<br>**Placas:** faltan 4 (2 de ellas son de los dos ficticios). |
| `TsupClaseVehiculos` | Clase de vehículo | 3 clases: Camioneta, Camión y Motores. |
| `TsupIncidenciasVehiculos` | Incidencias con monto | 0 filas. |
| `TinvTransportes` | Combustible y kilómetros, con cuenta contable | 0 filas. |
| `TvenEnviosBultosScan` | Bultos escaneados | 0 filas. |
| `MontaCargaID` (campo del envío) | Sin saber | Repite el vehículo (pregunta 6). |

**Envíos por sucursal en noviembre de 2026 (fuente: SIC):**

| Sucursal | Envíos | Pedidos | Pedidos por envío |
| --- | ---: | ---: | ---: |
| 101 | 81 | 408 | 5.0 |
| 202 | 94 | 134 | 1.4 |
| 203 | 48 | 916 | 19.1 |
| 102 | 6 | 10 | 1.7 |
| **Total** | **229** | **1,468** | |

Cada sucursal reparte distinto: la 202 hace muchos envíos chicos y la 203 pocos y grandes. Por eso nada de transporte se compara entre sucursales, sino dentro de su tipo de ruta.

### 1.2 El cierre (esta PC)

**Lo que carga.** Cada pulso trae del SIC:

- `mod.fct_envio`: envío por pedido, con su historia.
- `mod.fct_packing`: cada línea del packing con su lectura (OK, SIN FACTURA, FACTURA ANULADA o PEDIDO DUPLICADO) y la sobreventa.

**Lo que revisa: cuatro reglas que ya tocan el transporte.**

| Regla | Qué revisa | Área dueña | Hoy a las 10:26: día a día | Hoy a las 10:26: rezago |
| --- | --- | --- | ---: | ---: |
| R05 | Tránsito de ruta: envío abierto, o cerrado sin reverso | Despacho | 4 | 4 |
| R06 | Packing sin factura, facturado de más y sobreventa | Facturación | 10 | 13 |
| R07 | Devolución en tres vías | Facturación | 0 | 4 |
| R13 | Descuadre de un envío | Sistemas | 6 | — |

El rezago de R13 es de existencia descuadrada, no de envíos.

**Lo que carga y no usa:**

- `chofer_id`, `vehiculo_id`, `fecha_entrega` y `estado_recepcion` llegan al cierre, pero ninguna regla los mira.
- No lee `TsupChoferes` ni `TsupVehiculos`: no tiene ficha de chofer ni de vehículo.

**La hora se pierde.** `mod.fct_envio` guarda la fecha del envío como fecha sin hora. Hoy no importa, porque el SIC tampoco trae hora. Si un día la trae, el cierre la perdería: hay que cambiar el tipo antes de usarla.

**Cómo llega al WMS.** Lo que el cierre encuentra llega por `centro_mando.json`; es el motor único.

### 1.3 El WMS

**Lo que hay**, todo en Monitor › Logística:

- **«Auditoría de Rutas (Packing)».**
  - Lee el SIC por el servicio web, de las dos bases.
  - Da una calidad: NO ENTREGADO, 100% COMPLETO, PENDIENTE FACT, CORTE o EXCEDENTE.
  - Da una auditoría: OK, «ALERTA: Fact s/Conf», «ALERTA: Cargado NO Cobrado» o «ALERTA: Fact > Cargado».
  - Ojo: **«NO ENTREGADO» no mide una entrega.** Es una ruta completada sin nada confirmado ni facturado.
- **Capa de sobreventa.** Junta el 101 y el 102 como un solo edificio.
- **Capa de carga**, con cuatro columnas:
  - CARGA: COMPLETA, A MEDIAS o NO CARGÓ;
  - EXIST: HABÍA, NO ALCANZABA o SIN EXISTENCIA;
  - PLAZO: A TIEMPO (2 días hábiles o menos), TARDE o SIN FACTURA;
  - CONTADO: EN CONTEO, DIFERENCIA, CUADRÓ o SIN CONTAR.
  - Sus feriados solo cubren 2026.
- **Cuatro vistas:** Productos, Packing list, Choferes y Facturación.
  - La vista Choferes da el % de completos por chofer y marca «muestra chica» con menos de 5.
- **Botón «Mandar a contar»:** crea un cíclico desde la línea mal cargada.
- **Expediente de producto:** lee el packing y la clase 26.

**Falla conocida.** El correo «Alerta Packing List» sale vacío:

- lee llaves con prefijo (`01_CHOFER`…) que el reporte no produce;
- ignora el plazo de 2 días.

**Lo que no hay:**

- hojas de transporte;
- captura de salida, entrega o regreso;
- una «confirmación doble»: solo se lee lo confirmado del SIC;
- una sección de transporte en el Centro de mando.

Los campos de chofer y placa que hay en el WMS son de los camiones de proveedores (Turnos y Logística), no de los repartos.

### 1.4 Pants Móvil

**Lo decidido:** el chofer registra la entrega en Pants Móvil. El WMS no tendrá vista de chofer.

**Lo que no sé:**

- **Dónde guarda Pants Móvil.** Ninguna línea de código de este repositorio la menciona.
- **Si escribe en el SIC.** Hoy no deja rastro en las tablas de envío: sin hora de salida, sin fecha de entrega, sin hora y sin estado de recepción, y todos los renglones en «Asignada».
- **Qué registra:** salida, entrega por pedido, motivo, quién recibe, foto, kilómetros o ayudantes.

**Un indicio:** Gestión Comercial (solo leída) tiene un comentario que dice que la app móvil guarda la hora real en `FechaEnvio`. Pero los 253 envíos desde el 01/11 tienen esa hora en 00:00. Hay dos posibilidades:

- el comentario quedó viejo;
- la app todavía no registra salidas.

**No supongo nada.** Todo lo que depende de Pants Móvil dice «todavía no se mide» y queda en la pregunta 1.

### 1.5 Gestión Comercial (solo se lee)

Lee `TvenFacturasEnvios.FechaSalida` y `TvenFacturasEnviosDetalle.FechaEntrega` para poner a cada pedido en EN_RUTA o ENTREGADO; tiene `conEnvio` en la 101 y la 203.

Si la entrega llega al SIC, Gestión Comercial la ve sin cambiar nada. Si se queda en Pants Móvil, la tendrían que leer el cierre y Gestión Comercial por separado.

## 2. La pestaña Transporte de la guía, pantalla por pantalla

La guía es de ejemplo («Datos de ejemplo», lunes 23-nov-2026). La pregunta para cada pantalla es si ayuda a decidir, si repite algo o si es detalle.

| Pantalla | Datos | Ayuda a decidir | Repite | Es detalle | En la propuesta |
| --- | ---: | --- | --- | --- | --- |
| **Barra de pestañas:** Centro de Mando · Recepción y conteos · Transporte · App del chofer | — | — | — | — | La pestaña «App del chofer» **se va**: el chofer registra en Pants Móvil. |
| **Seis cuadros:** viajes hoy 9, pedidos entregados 38 de 52, rechazos 2, vehículos disponibles 10 de 11, km 356, transporte externo 1 | 18 | Solo dos: entregados (si faltan, se llama al chofer) y disponibles (si uno no puede salir) | Viajes hoy y rechazos repiten la tabla y las paradas | Km y transporte externo: no hay nada que decidir con ellos a diario | Cinco indicadores, cada uno con meta, semáforo y la decisión que dispara. El conteo del día va en una sola línea («Hoy en la calle»). |
| **Viajes del día:** 9 viajes × 8 columnas | 72 | El viaje que «regresó con 3 no entregados» | Salida y regreso repiten lo de los cuadros | Km por viaje | Despachos, con una columna «Pendiente» que dice qué falta. |
| **Paradas V-1128:** 9 paradas con el nombre del cliente y «foto del conduce» | 27 | El rechazo y lo que sigue pendiente | — | Las paradas entregadas | Detalle a un clic. El cliente va por su número. La foto se abre dentro del WMS, nunca con un enlace público. |
| **Flota:** 10 tarjetas con ficha, placa, capacidad, odómetro, servicio, rendimiento y documentos | unos 70 | Solo la tarjeta que tiene algo vencido o por vencer | — | Todo lo demás es ficha | Una tabla con lo que no puede salir primero; la ficha, a un clic. |
| **Carga por persona · semana:** 8 personas con barra y límite | 24 | La persona sobre el límite | — | Las que están bajo el límite | Choferes y ayudantes: se compara solo dentro de su tipo de ruta (esto la guía ya lo hace bien). Lo que pasa del límite va en ámbar, no en rojo. |
| **Mantenimiento y vencimientos:** 6 renglones | 18 | Los 6: es una agenda | — | — | Mantenimiento: la agenda se queda; lo vencido sube a la portada como caso. El monto, solo a nivel 4 o más. |
| **En la pestaña Centro de Mando:** «Transporte hoy» (4 números) y el semáforo con «Entregas confirmadas» | 8 | — | El mismo indicador con dos valores: 82 % en el semáforo y «4 de 7 · 57 %» en «Transporte hoy» | — | Un indicador, un número, un solo lugar. |

**En total son más de 200 datos en una pantalla.** Unos 10 piden que alguien haga algo:

- un viaje con 3 no entregados;
- 2 rechazos;
- un vehículo en taller;
- una persona sobre el límite;
- un seguro;
- un aceite;
- un servicio;
- una licencia;
- y los pedidos sin estado.

**Están en cinco lugares distintos**, sin responsable ni plazo. La propuesta los junta en una sola bandeja.

## 3. Datos que faltan y quién podría registrarlos

Cada dato se registra **una sola vez**, en un solo lugar.

| Dato | Hoy | Quién lo registraría | Dónde | Para qué decisión |
| --- | --- | --- | --- | --- |
| Hora de salida y de regreso | No existe: 0 de 253 envíos con hora | El chofer, al salir y al llegar | Pants Móvil (pregunta 1) | Viaje sin regreso; tiempo en ruta |
| Estado de entrega por pedido (entregado, parcial o rechazado), motivo, quién recibe, hora y foto del conduce | No existe: 0 de 18,649 | El chofer, en cada parada | Pants Móvil | Entrega confirmada; rechazos por motivo |
| Lo que vuelve, contado | Existe en parte: la recepción con conteo del WMS y la R07 | El Encargado de Almacén | WMS (recepción con conteo) | Rechazo no contado |
| Kilómetros (odómetro al salir y al regresar) | No existe | El chofer | Pants Móvil, junto con la salida y el regreso (pregunta 1) | Mantenimiento por km; rendimiento; km sin explicar |
| Ayudantes de cada salida | No existen en ningún sistema | El chofer o el despachador | Donde se registre la salida (pregunta 2) | Carga por persona |
| Combustible: galones, monto y recibo | `TinvTransportes` vacía | Quien carga o Finanzas | Pregunta 9: el SIC (si Finanzas lo quiere en la contabilidad) o el WMS | Rendimiento; costo por envío |
| Órdenes de trabajo del taller: tarea, días fuera y costo | `TsupIncidenciasVehiculos` vacía | El coordinador de transporte. El costo lo registra quien recibe la factura (pregunta 10) | WMS | Flota al día; días fuera; costo |
| Documentos con vencimiento: seguro, marbete, inspección y licencias | No existen | El coordinador de transporte | WMS | Flota al día; salió vencido |
| m³ de la caja de cada vehículo | No existe | Quien la mida (pregunta 5) | WMS (ficha del vehículo) | Ocupación por volumen |
| Placas (2 propias) y tonelaje (8 de 13) | Incompletos en el SIC | Quien mantiene el maestro del SIC (pregunta 5). Yo no lo cambio. | SIC | Capacidad en kilos |
| Si el vehículo es propio o externo, y el costo del externo | Hay vehículos y choferes ficticios; sin costo | Compras o Finanzas | Pregunta 9 | Costo por envío |
| Tipo de ruta de cada chofer y ayudante (detalle, mayorista o motor) | No existe; hoy se deduce de los clientes por día | El coordinador de transporte | WMS (ficha de la persona) | Comparar solo dentro de su tipo de ruta |
| Hora prometida al cliente | No existe | Ventas | — | Sin ella, «entrega a tiempo» no se puede medir |
| GPS | No sé si hay | — | Pregunta 3 | Kilómetros sin depender del odómetro |

## 4. Choques del plan del 23/11 y de la guía con lo ya decidido

| # | Lo que dicen | Dónde | Con qué choca | Qué propongo |
| --- | --- | --- | --- | --- |
| 1 | Pestaña «App del chofer» y la pantalla móvil para el chofer (fase T2) | Guía y plan | El chofer registra en Pants Móvil; el WMS no tiene vista de chofer | Se quitan las dos. |
| 2 | `WMS_TR_Entregas`: la entrega se guarda en el WMS | Plan | Ningún dato se registra dos veces | La entrega vive en Pants Móvil. El cierre la lee y el WMS la muestra. |
| 3 | `WMS_TR_Viajes`: el despachador arma el viaje y teclea la hora y los km de salida y de regreso | Plan (T1) | Lo mismo, si Pants Móvil ya registra la salida | El viaje no se teclea: el cierre lo arma con los envíos del SIC y la salida de Pants Móvil. Si Pants Móvil no registra salida ni km, se decide dónde (pregunta 1), pero en un solo lugar. |
| 4 | Detectores, `WMS_Casos`, `WMS_KPI_Diario`, «motor nocturno 02:00–02:40», «calcular cada noche los 16 indicadores» | Guía (Centro de Mando) y plan (T4) | Motor único: las alertas de transporte son reglas del cierre y llegan por `centro_mando.json` | Reglas del cierre, que corre cada 30 minutos. Nada de esto en Apps Script. |
| 5 | Columna `Nombre` en `WMS_TR_Personal` | Plan | En las hojas y en el repositorio, las personas van solo por su número; no se revierte el seudónimo de los choferes | La ficha lleva número, puesto, sucursal y tipo de ruta. Sin nombre. |
| 6 | «RD$18,500 estimado» a la vista de todos | Guía (Mantenimiento) | Combustible, mantenimiento, costo por envío y transporte externo son montos: el servidor no los manda a los niveles 1 a 3 | Solo a nivel 4 o más. En la maqueta, `?nivel=3` lo esconde. |
| 7 | Nombres de clientes en las paradas; «foto del conduce» | Guía | Personas solo por número; las fotos nunca con enlace público | El cliente, por su número. La foto se abre dentro del WMS. |
| 8 | Rojo para «sobre el límite» y para lo que está fuera de meta | Guía | Rojo solo para lo vencido o lo que vence hoy | Ámbar. |
| 9 | Cifras que no existen: 356 km, 12.9 km/gal, los límites de los choferes 07 a 09, «73 % confirmados en el teléfono» | Guía | Lo que no se mide dice «todavía no se mide» | Así lo marca la maqueta. Los ejemplos llevan su etiqueta. |
| 10 | «El despacho lo bloquea y pide autorización del gerente de Operaciones» | Plan (T3) y guía (Flota) | El WMS no registra la salida (la registra Pants Móvil), así que no puede bloquear lo que pasa fuera de él | Dos pasos: el día que vence, un caso; si el vehículo sale vencido, un caso crítico que sube el mismo día al nivel 4 ([arquitectura.md](arquitectura.md) §6). |
| 11 | Estados con nombres distintos para lo mismo: «Facturado sin confirmar», «ALERTA: Fact s/Conf», SIN FACTURA… | Guía, plan y WMS | Una cosa, un nombre | Se usan los nombres del cierre. |
| 12 | El mismo indicador con dos valores (82 % y 57 %) | Guía | — | Un indicador, un número, un solo lugar. |
| 13 | 16 indicadores con meta, todos en el tablero | Plan | Cinco como máximo en la primera vista | 5 en la portada; el resto, en Estadísticas, en una regla o fuera ([arquitectura.md](arquitectura.md) §4). |
| 14 | Ocho hojas `WMS_TR_*` | Plan | Una hoja nueva del WMS tumba la carga del cierre si no se declara en el mismo cambio | Cuatro hojas, declaradas en el mismo cambio que las crea ([arquitectura.md](arquitectura.md) §7). |
| 15 | «Corregir el correo de packing list, que sale vacío» (T0) | Plan | — | Se queda, pero como arreglo del WMS aparte, con su prueba. No es parte de este módulo. |
| 16 | Fechas de las fases, de diciembre de 2026 a abril de 2027 | Plan | Transportación va después de M4 (plan del Centro de mando) y detrás de M2 | Las fechas se rehacen cuando M2 termine. T0 (datos maestros) puede avanzar antes, porque no es código. |
