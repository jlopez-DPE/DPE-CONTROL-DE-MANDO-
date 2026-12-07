# Transportación · arquitectura (etapa 2 de 3)

**Fecha:** jueves 03/12/2026. **Código:** ninguno; esta etapa no programa nada.

**Prioridad:** va detrás de M2. Si compite con M2 o con la presentación del viernes, gana M2.

**Base:**

- el [diagnóstico](diagnostico.md);
- lo ya decidido:
  - el chofer registra en Pants Móvil;
  - el WMS no tiene vista de chofer;
  - motor único;
  - el SIC solo se lee;
  - los montos no llegan a los niveles 1 a 3;
  - las personas van por número;
  - el contrato de la Fase 0.

**La maqueta:** [maqueta.html](maqueta.html). Se abre con el navegador; `?datos=hoy` enseña la portada con lo que existe hoy y `?nivel=3` la enseña sin montos.

**Las fotos:** en `fotos/`, una por vista, a 1440 y a 390 px. Se quedan en esta PC: desde la revisión de secretos del 13/11, las imágenes de `planificacion/` no van a GitHub.

## Lo esencial

- **Seis secciones, una función cada una.** La portada contesta «¿qué está pasando con el transporte hoy y qué tengo que hacer?».
- **Cada dato tiene un solo dueño.**
  - El **SIC** arma el envío: chofer, vehículo y pedidos.
  - **Pants Móvil** registra la salida, la entrega y el regreso.
  - El **WMS** guarda solo lo que nadie más guarda: la ficha del vehículo, los documentos y el taller.
  - El **cierre** revisa y abre los casos.
- **El viaje no se teclea:** el cierre lo arma con los envíos del SIC y la salida de Pants Móvil.
- **En la portada, 5 indicadores** de los 16 del plan. Cada uno dice qué decisión dispara y quién la toma.
  - 2 se pueden medir hoy.
  - 3 esperan a Pants Móvil o a las fichas.
- **Nueve reglas nuevas, propuestas**, sobre la misma escalera de inventario. Más las cuatro de hoy (R05, R06, R07 y R13).

## 1. Las secciones

| Sección | Su única función | Pregunta que contesta | Quién la usa más |
| --- | --- | --- | --- |
| **Seguimiento** (portada) | Decir qué pasa hoy y qué hay que hacer | ¿Qué está pasando con el transporte hoy y qué tengo que hacer? | Todos |
| **Despachos y Packing List** | Seguir cada envío del día, de la carga a la entrega y al regreso | ¿Qué envío tiene algo pendiente y qué es? | Despachador |
| **Flota** | Saber qué vehículo puede salir y cuánto se usa | ¿Qué vehículo no puede salir mañana? | Coordinador de transporte |
| **Choferes y ayudantes** | Ver la carga de trabajo de cada persona dentro de su tipo de ruta | ¿Quién pasa del límite de su ruta? ¿Dependemos de pocos? | Coordinador de transporte |
| **Mantenimiento** | Ver lo que vence (por km o por fecha) y lo que está en el taller. Es el único lugar del módulo donde se teclea algo en el WMS. | ¿Qué servicio o documento vence y quién lo resuelve? | Coordinador de transporte |
| **Estadísticas** | Ver la tendencia de cada mes y los indicadores lentos | ¿Mejoramos? ¿Flota propia o alquiler? | Gerente de Operaciones y Directiva |

**Cada vista sigue el mismo orden que el Centro de mando:**

1. una frase con el estado general;
2. pocos números, cada uno con su meta y su semáforo;
3. una bandeja con responsable y plazo;
4. el detalle, a un clic.

**Colores:** el rojo es solo para lo vencido o lo que vence hoy; el ámbar, para lo que está fuera de meta.

## 2. La cadena y la fuente de cada dato

**packing → envío → viaje → pedido → entrega → devolución** (la devolución vuelve con una recepción con conteo).

| Eslabón | Qué es | Fuente única | Se une por | Quién lo crea | Hoy |
| --- | --- | --- | --- | --- | --- |
| Packing | Lo pedido, confirmado y cargado, por línea | SIC (`TvenPedidosDetalleConfirmados`, envío) | Pedido y artículo | Almacén, en el SIC | Existe |
| Envío | El documento de ruta, con chofer, vehículo y pedidos | SIC (`TvenFacturasEnvios`) | Empresa y `EnvioID` | Despacho, en el SIC | Existe, sin hora |
| Viaje | Una salida de un vehículo, con uno o más envíos | Lo calcula el cierre: los envíos del mismo vehículo y día, más la salida y el regreso de Pants Móvil | Vehículo, fecha y hora de salida | Nadie lo teclea | Todavía no se mide |
| Pedido en el envío | Cada pedido que va en el envío | SIC (`TvenFacturasEnviosDetalle`) | `EnvioID` y `DocumentoID` | Despacho, en el SIC | Existe |
| Entrega | El estado de cada pedido (entregado, parcial o rechazado), el motivo, quién recibe, la hora y la foto | Pants Móvil | `EnvioID` y `DocumentoID` | El chofer | Todavía no se mide |
| Devolución | Lo que vuelve, contado, y su documento | WMS (recepción con conteo) y SIC (documento de devolución); la R07 cruza los tres | Pedido o factura | Encargado de Almacén y Facturación | Existe en parte |

**Cada dato, un solo dueño:**

| Dato | Fuente | Quién lo registra | Quién lo lee |
| --- | --- | --- | --- |
| Chofer y vehículo del envío | SIC | Despacho | Cierre, WMS |
| Placa, clase y tonelaje | SIC | Quien mantiene el maestro del SIC | Cierre, WMS |
| Pedidos, líneas confirmadas, cargadas y facturadas | SIC | Almacén y Facturación | Cierre (capa de carga), WMS |
| Hora y km de salida y de regreso | Pants Móvil (pregunta 1) | Chofer | Cierre |
| Estado de entrega, motivo, quién recibe, hora y foto | Pants Móvil | Chofer | Cierre, WMS (la foto se abre adentro, nunca con enlace público) |
| Ayudantes de cada salida | Donde se registre la salida (pregunta 2) | Chofer o despachador | Cierre |
| Recepción con conteo de lo que vuelve | WMS | Encargado de Almacén | Cierre (R07) |
| Ficha del vehículo: m³ de la caja, si es propio o externo, plan de servicio y odómetro inicial | WMS (`WMS_TR_Vehiculos`) | Coordinador de transporte | Cierre, WMS |
| Ficha de la persona: número, puesto, sucursal y tipo de ruta (sin nombre) | WMS (`WMS_TR_Personal`); el chofer se une al SIC por `ChoferID` | Coordinador de transporte | Cierre, WMS |
| Documentos con vencimiento: seguro, marbete, inspección y licencia | WMS (`WMS_TR_Documentos`) | Coordinador de transporte | Cierre, WMS |
| Orden de trabajo del taller | WMS (`WMS_TR_Mantenimiento`) | Coordinador de transporte; el costo, quien recibe la factura (pregunta 10) | Cierre, WMS; el costo solo a nivel 4 o más |
| Combustible | SIC (`TinvTransportes`) o WMS (pregunta 9) | Pregunta 9 | Cierre; el monto solo a nivel 4 o más |
| Costo del transporte externo | Pregunta 9 | Compras o Finanzas | Cierre; solo a nivel 4 o más |

**Frescura.** Si lo que llega de Pants Móvil está más viejo que el envío del SIC, las reglas que lo usan no juzgan ese día. Es la misma guarda que ya tiene el cierre.

## 3. Los flujos

Cada paso dice quién lo hace, dónde y qué queda registrado.

**Carga**

1. Almacén confirma y carga en el SIC.
2. El cierre compara lo cargado con lo confirmado: es la capa de carga, llevada al cierre.
3. Si una línea va a medias, abre un caso al Encargado de Almacén, con el botón «Mandar a contar».
4. Si el pedido no se factura en 2 días hábiles, la R06 abre un caso a Facturación.

**Salida**

1. El chofer marca la salida en Pants Móvil, con la hora y los km.
2. El cierre arma el viaje con los envíos del SIC de ese vehículo y ese día.
3. Si el vehículo o el chofer tienen algo vencido, abre un caso crítico (RT-4).

**Entrega**

1. En cada parada, el chofer registra en Pants Móvil el estado, el motivo, quién recibe y la foto.
2. El WMS lo muestra en Despachos. Nadie lo vuelve a teclear.

**Regreso**

1. El chofer marca el regreso en Pants Móvil, con la hora y los km.
2. Lo que volvió entra por recepción con conteo en el WMS.

**Cierre del viaje.** No se teclea: el cierre lo da por cerrado cuando tiene salida y regreso, todos sus pedidos tienen estado y lo devuelto está contado. Si al día hábil siguiente le falta algo, se abre un caso (RT-1, RT-2 o RT-3).

**Vehículo vencido**

1. **Por vencer** (500 km o 15 días antes del servicio; 30 días antes de un documento): es un aviso en Mantenimiento, no un caso.
2. **Vence hoy:** caso al coordinador de transporte (RT-5), en rojo.
3. **Sale vencido:** caso crítico (RT-4) que sube el mismo día al nivel 4.

El WMS no bloquea la salida, porque no la registra.

**Devolución**

1. El chofer marca el rechazo o el parcial en Pants Móvil.
2. La mercancía vuelve en el camión.
3. El Encargado de Almacén la recibe con conteo en el WMS.
4. Facturación hace el documento de devolución en el SIC.
5. La R07 cruza las tres vías.
6. Si a 1 día hábil no hay conteo, se abre un caso (RT-3).

## 4. Indicadores: cinco en la portada

Los 16 del plan del 23/11, uno por uno. **El que no dispara una decisión, sale.**

| # | Indicador (plan) | Dónde queda | Decisión que dispara | Quién la toma | Meta | Se mide desde |
| --- | --- | --- | --- | --- | --- | --- |
| 4 | Entrega confirmada el mismo día | **Portada** | Llamar al chofer y completar el registro antes de cerrar el día | Despachador | 95 % | Cuando Pants Móvil registre la entrega y el cierre la pueda leer (pregunta 1) |
| 2 | Carga completa | **Portada** | Mandar a contar lo que no se cargó | Encargado de Almacén | 98 % | **Hoy.** La capa de carga ya lo calcula en el WMS; falta llevarla al cierre. |
| 3 | Factura a tiempo (2 días hábiles o menos) | **Portada** | Facturar o anular el packing | Facturación (nivel 3 de su área) | 95 % | **Hoy**, igual que la carga completa |
| 6 | Rechazos y devoluciones | **Portada** (el número del mes) y Estadísticas (por motivo y por cliente) | Revisar el motivo con Ventas | Coordinador de Operaciones | Baja cada mes | El conteo, con la R07. El motivo, cuando lo registre Pants Móvil. |
| 11 y 16 | **Flota al día**: mantenimiento a tiempo y documentos vigentes, juntos | **Portada** | No asignar ese vehículo (o esa persona) hasta renovar o dar el servicio | Coordinador de transporte | 100 % | Cuando cada vehículo y cada persona tenga su ficha y sus documentos (T0) |
| 1 | Viajes con salida y regreso registrados | Regla RT-2 y, durante el arranque, Estadísticas | Completar el registro (es de cada viaje, no de un promedio) | Despachador | 100 % | Con Pants Móvil |
| 14 | Carga por persona | Choferes y ayudantes, más la regla RT-8 | Repartir clientes o poner un relevo | Coordinador de transporte | Nadie 20 % sobre el promedio de su tipo de ruta | **Hoy** para choferes (del SIC). Ayudantes, cuando se registren. |
| 10 | Rendimiento de combustible | Flota, más la regla RT-6 | Revisar el vehículo (avería o pérdida de combustible) | Coordinador de transporte | Alerta si cae 20 % bajo su propio promedio | Con km y combustible |
| 8 | Uso de la flota | Estadísticas (mensual) | Vender, mover de sucursal o dejar de alquilar | Directiva | Se fija tras 8 semanas | **Hoy**: 56 % a 86 % en los 4 principales |
| 15 | Dependencia de pocos choferes | Estadísticas (mensual) | Entrenar relevos | Directiva | 45 % o menos | **Hoy**: 59 % |
| 9 | Ocupación por volumen | Estadísticas | Juntar envíos | Coordinador de transporte | 70 % o más | Cuando se mida el m³ de cada caja (pregunta 5) |
| 12 | Días fuera de servicio | Mantenimiento y Estadísticas | Cambiar de taller o reemplazar el vehículo | Gerente de Operaciones | Baja cada trimestre | Con las órdenes de trabajo |
| 13 | Costo por envío (monto) | Estadísticas, solo a nivel 4 o más | Flota propia o alquiler | Directiva | Línea base en marzo de 2027 | Con el combustible, el taller y el costo externo (pregunta 9) |
| 5 | Entrega perfecta | **Fuera** | — | — | — | No hay hora prometida al cliente. Sin ella, repite al 4 y al 6, y no dispara nada propio. |
| 7 | Tiempo en ruta | **Fuera de los indicadores**; queda como dato del viaje en Despachos | — | — | El plan decía «según ruta», que no es una meta | Con Pants Móvil |

**Hoy, con datos reales, la portada mediría 2 de 5:** carga completa y factura a tiempo. Las otras tres dicen «todavía no se mide» y por qué (foto `00-portada-hoy`).

**«Transporte externo»** (9.5 % de los envíos, sin costo) no es uno de los 16. Se muestra en Flota y en Estadísticas como la parte del costo por envío que hoy no tiene costo. Su decisión es pedir el costo.

## 5. Quién ve qué

**Escala de niveles:** la del Centro de mando, de 1 Operarios a 6 Directiva.

**Montos:** combustible, mantenimiento, costo por envío y transporte externo son montos. Solo se ven desde el nivel 4; el servidor no los manda a los niveles 1 a 3.

| Rol | Nivel (propuesta) | Seguimiento | Despachos | Flota | Choferes | Mantenimiento | Estadísticas | Montos | Recibe casos de |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Despachador | 3, como dueño de Despacho (pregunta 8) | ✓ | ✓ | ver | — | — | — | No | RT-1, RT-2, R05 |
| Encargado de Almacén | 3 | ✓ | ✓ | — | — | — | — | No | Carga a medias, RT-3, R05 si no hay despachador |
| Facturación | 3 de su área | ✓ | ✓ | — | — | — | — | No (como hoy) | R06, R07 |
| Coordinador de transporte | 3 de un área nueva, «Flota» (pregunta 12) | ✓ | ✓ | ✓ | ✓ | ✓ (teclea) | ✓ | No (pregunta 10) | RT-4, RT-5, RT-6, RT-7, RT-8 |
| Gerente de Operaciones | 4, si es el Coordinador de Operaciones (pregunta 11) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | Sí | Lo vencido de todas; RT-4 el mismo día; RT-9 |
| Encargado de Sucursal | 5 | ✓ (su sucursal) | ✓ | ✓ | ✓ | ✓ | ✓ | Sí | Lo vencido en el nivel 4 |
| Directiva | 6 | ✓ | — | — | — | — | ✓ | Sí | Lo que la escalera suba |

**Al cargar la pantalla:**

- Cada rol abre en Seguimiento. La bandeja muestra primero sus casos y después los de los demás.
- El despachador abre directamente en Despachos si no tiene nada vencido.

## 6. Qué se vuelve caso

**Cómo funcionan las reglas:**

- Las alertas de transporte son **reglas del cierre**, en la misma escalera de inventario:
  - el dueño, en el nivel 3;
  - si vence, sube al nivel 4, después al 5 y después al 6;
  - con el alterno para la firma vencida, decidido el 03/12.
- Llegan al WMS por `centro_mando.json`.
- **Los plazos van en días hábiles.**
- **Lo crítico sube el mismo día.**

**Numeración.** Los números «RT-n» son provisionales: cada regla toma su número R cuando se programe.

| Regla | Qué revisa | Dato que necesita (fuente) | Dueño | Plazo | Crítico | Se puede desde |
| --- | --- | --- | --- | --- | --- | --- |
| R05 (ya existe) | Tránsito de ruta: envío abierto, o cerrado sin reverso | SIC | Despacho | El de hoy | — | Hoy |
| R06 (ya existe) | Packing sin factura, facturado de más, sobreventa | SIC | Facturación | El de hoy | — | Hoy |
| R07 (ya existe) | Devolución en tres vías | SIC y WMS | Facturación | El de hoy | — | Hoy |
| R13 (ya existe) | Descuadre de un envío | SIC | Sistemas | El de hoy | — | Hoy |
| Carga a medias | Línea cargada menos de lo confirmado y sin contar | SIC (la capa de carga, llevada al cierre) | Encargado de Almacén | 1 día hábil | — | Hoy, cuando se programe |
| RT-1 | Pedido de un envío que salió y sigue sin estado de entrega al cerrar el día | Pants Móvil | Despachador | 1 día hábil | — | Con Pants Móvil |
| RT-2 | Viaje con salida y sin regreso | Pants Móvil | Despachador | 1 día hábil | — | Con Pants Móvil |
| RT-3 | Rechazo o parcial sin recepción con conteo | Pants Móvil y WMS | Encargado de Almacén | 1 día hábil | — | Con Pants Móvil |
| RT-4 | Salió con un vehículo con servicio o documento vencido, o con un chofer con la licencia vencida | WMS (fichas y documentos), y la salida de Pants Móvil o el envío del SIC | Coordinador de transporte | El mismo día | **Sí:** sube el mismo día al nivel 4 | Con las fichas (T0); con el envío del SIC, aun sin Pants Móvil |
| RT-5 | Servicio o documento que vence hoy | WMS | Coordinador de transporte | El mismo día | — | Con las fichas (T0) |
| RT-6 | Rendimiento 20 % bajo su propio promedio de 8 semanas | Km (Pants Móvil) y combustible (pregunta 9) | Coordinador de transporte | 3 días hábiles | — | Con km y combustible |
| RT-7 | Km sin explicar: los recorridos entre el regreso de un viaje y la salida del siguiente | Pants Móvil | Coordinador de transporte | 2 días hábiles | — | Con Pants Móvil |
| RT-8 | Persona sobre el límite de su tipo de ruta en la semana (promedio + 20 %) | SIC (clientes por día) y WMS (tipo de ruta) | Coordinador de transporte | 5 días hábiles | — | **Choferes, apenas tengan su tipo de ruta.** Ayudantes, después. |
| RT-9 | Envío externo (de cliente, alquilado o contratista) sin costo a los 5 días hábiles | SIC y la pregunta 9 | Coordinador de Operaciones (es un monto) | 5 días hábiles | — | Cuando se sepa dónde se registra el costo |

**Lo que no es caso:**

- los avisos de «por vencer»;
- los indicadores fuera de meta, que se ven en ámbar en la portada;
- las tendencias de Estadísticas.

Un caso se abre por un hecho con dueño y plazo, no por un promedio.

## 7. Qué se usa y qué se descarta del plan del 23/11

| Del plan del 23/11 | Qué pasa | Por qué |
| --- | --- | --- |
| El diagnóstico del SIC (tablas, vehículos, choferes) | **Se usa**, puesto al día al 03/12 | Es real y sigue vigente |
| La lista de 16 indicadores con sus metas | **Se usa, reordenada:** 5 en la portada, el resto en Estadísticas, en una regla o fuera | Primera vista con 5 o menos, y fuera el que no decide |
| El mantenimiento por km o por fecha, lo que llegue primero, y el plan preventivo por tipo de vehículo | **Se usa** | Funciona sin teclear km si los da Pants Móvil |
| Las alertas: servicio próximo, documento por vencer, rendimiento bajo y km sin explicar | **Se usan como reglas del cierre**: RT-5, RT-6 y RT-7; «por vencer» queda como aviso | Motor único |
| Comparar a cada persona dentro de su tipo de ruta | **Se usa** | Detalle (~32 clientes por día) y mayoristas (6 a 9) no se comparan entre sí |
| Los vehículos y choferes ficticios del SIC marcados como transporte externo | **Se usa**: «propio o externo» va en la ficha del vehículo en el WMS | No se cambia el maestro del SIC |
| Fase T0 de datos maestros | **Se usa**, y puede empezar antes de M2 porque no es código. Lo del SIC lo hace quien mantiene el maestro (pregunta 5). | Sin fichas no hay «flota al día» |
| `WMS_TR_Vehiculos`, `WMS_TR_Documentos`, `WMS_TR_Mantenimiento` | **Se usan**. `WMS_TR_Planes` entra en `WMS_TR_Vehiculos` (el plan, por tipo de vehículo). | Son lo único que nadie más guarda |
| `WMS_TR_Personal` | **Se usa sin la columna `Nombre`** | Las personas, solo por número |
| `WMS_TR_Viajes` | **Se descarta** | El viaje lo arma el cierre; la salida y el regreso vienen de Pants Móvil |
| `WMS_TR_Entregas` | **Se descarta** | La entrega se registra en Pants Móvil |
| `WMS_TR_Combustible` | **En espera** (pregunta 9) | Puede ir en `TinvTransportes` del SIC si Finanzas lo quiere en la contabilidad. No en dos lugares. |
| La pantalla de despacho que arma el viaje y teclea hora y km (T1) | **Se descarta** | Lo mismo que `WMS_TR_Viajes` |
| La pantalla móvil del chofer (T2) | **Se descarta** | El chofer usa Pants Móvil |
| «El viaje no se cierra con pedidos sin estado» | **Se usa como cálculo del cierre** y como las reglas RT-1 y RT-2 | Nadie «cierra» el viaje a mano |
| «Bloquear la salida de un vehículo vencido» (T3) | **Cambia** a: caso el día que vence, y caso crítico si sale | El WMS no registra la salida |
| `WMS_KPI_Diario`, `WMS_Casos` y los detectores (T4) | **Se descartan** | Motor único: el cierre calcula y abre los casos |
| «Calcular cada noche los 16 indicadores» | **Se descarta** | El cierre corre cada 30 minutos |
| Zona de transporte en la pantalla del Centro de mando | **Se usa**: una línea en la portada del Centro de mando que lleva a Seguimiento | Un solo Centro de mando |
| Las fechas de las fases (diciembre de 2026 a abril de 2027) | **Se rehacen** después de M2 | Va detrás de M2 y después de M4 |

**Lo que se quita de la guía visual del 23/11, con su razón:**

| Se quita | Razón |
| --- | --- |
| Pestaña «App del chofer» | El chofer registra en Pants Móvil; el WMS no tiene vista de chofer |
| Cuadro «Viajes hoy» | Repite la tabla de despachos; queda como un número en «Hoy en la calle» |
| Cuadro «Kilómetros recorridos» | No dispara ninguna decisión del día; el km sirve para el mantenimiento y para la RT-7 |
| Cuadro «Transporte externo» del día | Se decide por mes y por costo, no por día; pasa a Flota y a Estadísticas |
| Cuadro «Vehículos disponibles 10 de 11» | Lo reemplaza «Flota al día», con meta, y el caso del vehículo que no puede salir |
| La lista de las 9 paradas en la primera vista | Es detalle: a un clic, desde el envío |
| Nombres de clientes en las paradas | El cliente va por su número |
| Las 10 tarjetas de flota con todos sus datos | Primero lo que no puede salir; la ficha, a un clic |
| Rendimiento «12.9 km/gal» y los km del día | Son cifras que no existen: dicen «todavía no se mide» |
| El rojo de «Ayudante 01 · sobre el límite» | El rojo es solo para lo vencido o lo que vence hoy; esto va en ámbar y abre la RT-8 |
| «RD$18,500 estimado» a la vista de todos | Es un monto: solo a nivel 4 o más |
| «Un vehículo vencido no puede salir sin autorización del gerente» | El WMS no puede bloquear una salida que registra otro sistema: pasa a RT-4 y RT-5 |
| «Entregas confirmadas 82 %» en el semáforo junto a «4 de 7 · 57 %» | Un indicador, un número, un solo lugar |
| «Motor nocturno 02:00–02:40» y «Lo que encontraron los detectores 02:14» | Motor único: el cierre, cada 30 minutos |
| Nombres de estado distintos para lo mismo («Facturado sin confirmar», «ALERTA: Fact s/Conf») | Se usan los nombres del cierre |

## 8. Lo que no cambia cuando haya código

**Contrato de la Fase 0:**

- `_sesion_`;
- un renglón en `WMS_Auditoria` por cada cambio;
- escritura con candado;
- el módulo se carga al abrirlo.

**Las hojas nuevas** (`WMS_TR_Vehiculos`, `WMS_TR_Personal`, `WMS_TR_Documentos`, `WMS_TR_Mantenimiento`) se declaran en el cierre en el mismo cambio que las crea. Si no, la carga del cierre rechaza la instantánea.

**El SIC no se toca:**

- el WMS solo lo lee;
- no se cambian sus datos maestros;
- las placas y el tonelaje los completa quien mantiene el maestro.

**Las personas, por número** en las hojas y en el repositorio. El seudónimo de los choferes se queda.

**Las fotos se abren dentro del WMS.** Nunca con un enlace público.

**Los ejemplos llevan su etiqueta.** Lo que no se mide dice «todavía no se mide».

## Lo que necesito de ti

**Pants Móvil**

1. **Pants Móvil:** acceso a su código, o una descripción de qué guarda y dónde. ¿Registra la salida, la entrega por pedido, el motivo, quién recibe, la foto y los km? Hoy no deja nada en las tablas de envío del SIC.

**Las preguntas del 23/11, todavía abiertas**

2. **Ayudantes:** ¿quiénes son y cómo se asignan, fijos por camión o por día? ¿Dónde se registra que salieron?
3. **GPS:** ¿los vehículos tienen? ¿De qué proveedor?
4. **Coordinación y taller:** ¿quién coordina el transporte en cada sucursal? ¿Quién hace hoy el mantenimiento: taller propio o externo?
5. **Medidas y maestro:** ¿quién mide los m³ de la caja de cada vehículo? ¿Quién completa en el SIC las 2 placas y el tonelaje de 8 de los 13 vehículos propios?
6. **`MontaCargaID`:** ¿para qué se usa ese campo del envío? Hoy repite el vehículo.
7. **La 102:** ¿entra al módulo? Con la 101 es un solo edificio. En noviembre tuvo 6 envíos.

**Preguntas abiertas** (una por renglón; ninguna está decidida)

8. ¿El despachador es una persona aparte en cada sucursal, o lo hace el Encargado de Almacén, como dice la tabla de responsables del 30/11 para Despacho?
9. El combustible y el costo del transporte externo, ¿se registran en el SIC (`TinvTransportes`, para que entren a la contabilidad) o en el WMS?
10. El costo del taller, ¿quién lo registra, si el coordinador de transporte (nivel 3) no ve montos?
11. El «gerente de Operaciones» de la guía, ¿es el Coordinador de Operaciones (nivel 4) o es otra persona?
12. ¿Se crea un área «Flota» en la escalera, con el coordinador de transporte como dueño en el nivel 3?
13. ¿La entrega va a llegar al SIC (`FechaEntrega`, que Gestión Comercial ya lee) o se queda solo en Pants Móvil?
14. ¿Qué tipo de ruta tiene cada chofer: detalle, mayorista o motor? Hoy se deduce de los clientes por día.
15. ¿La hora en que se cierra el día para la RT-1 es la de corte del cierre (18:00) o la del último regreso?
