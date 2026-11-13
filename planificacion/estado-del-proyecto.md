# Check-in de recepción · Estado del proyecto

Al 16/10/2026.

**Qué buscamos:** que cada camión que llega quede registrado desde la puerta: chofer, placa, factura y foto. El almacén lo atiende en orden y la tarea de conteo (REC) nace con la OC correcta. Todo queda trazable para el cierre.

## El repositorio y las reglas de trabajo (desde el 10/11/2026)

- **Dónde vive:** un repositorio **privado** de GitHub en la cuenta del usuario. Más adelante se transfiere a una organización de la empresa.
- **Qué nunca entra** (`.gitignore` y el gancho `.githooks/pre-commit`; en cada clon, una vez: `git config core.hooksPath .githooks`):
  - los `.env` (van `.env.ejemplo` y `turnos/.env.ejemplo`, solo con los nombres), `destinatarios.json` e `inventario_*.txt`;
  - las bases y los respaldos (`.db`, `.sqlite`, `.mdf`, `.ldf`, `.bak`), `data/`, `turnos/datos/` y los `logs/`;
  - los PDF y los CSV;
  - lo de más de 10 MB.
- **Al cerrar cada fase con los bancos en verde:**
  1. commit;
  2. etiqueta con el nombre de la fase (por ejemplo `etapa6-F2`);
  3. push de la rama principal y de la etiqueta.
- **La mudanza al servidor se hace desde una etiqueta,** nunca desde lo que haya en la carpeta de trabajo.
- **Las credenciales** (el token del bot, las claves, las contraseñas) viven solo en los `.env` y en las Script Properties. La autenticación con GitHub queda en el Git Credential Manager o en una llave SSH, nunca en el repositorio.

## Lo que pediste y lo que se hizo

| Etapa | Pedido | Resultado |
|---|---|---|
| **1** · 12-13/10 | Levantar cómo funciona hoy la recepción en el WMS, solo lectura | [levantamiento-recepcion.md](etapa-01/levantamiento-recepcion.md) y [consultas.sql](etapa-01/consultas.sql) (ver hallazgos debajo) |
| **1b** · 13/10 | Mapa del WMS y de la infraestructura para un bot | [mapa-wms.md](etapa-01b/mapa-wms.md) (ver hallazgos debajo) |
| **2 · corte 1** · 13/10 | Turnos con QR y atención del turno en el WMS: plan, visto bueno con ajustes, y desarrollo solo en el clon | [plan](etapa-02/plan.md), [README](etapa-02/README.md), [contrato de la API](etapa-02/contrato-api.md), [paso a producción](etapa-02/subida-produccion.md) (sin ejecutar), [resultados](etapa-02/resultados-pruebas.md) |
| **Ajustes** · 14/10 | Lo que encontraste en el clon | Sin NCF (el documento de la factura es obligatorio), fotos sin tope, OC por mes con el botón «un mes más atrás», producto no esperado corregido, diagnóstico del QR |
| **2 · corte 1.1** · 14–15/10 | Salida por QR, hora estimada de atención, empresa opcional, estados en vivo y pantalla de TV. Antes, los datos: Parte B de la etapa 1 y duración de una recepción | [tiempos-proveedor.md](etapa-01/tiempos-proveedor.md), [duraciones.md](etapa-02b/duraciones.md), [plan](etapa-02b/plan.md) con visto bueno del 15/10 (D11–D16). **En el clon V40 @86**, con el puente DRIVE montado y el recorrido casi completo (faltan las respuestas del paso 8); horarios 10:00–17:00 cargados el 16/10 con apertura real por día ([mini-pc.md](etapa-02b/mini-pc.md) para la TV) |
| **1c** · 16/10 | Inventario de solo lectura del servidor de la empresa (script de PowerShell e instrucciones) | [README](etapa-01c/README.md) e [inventario_servidor.ps1](etapa-01c/inventario_servidor.ps1); `servidor.md` cuando llegue el inventario |
| **3 · corte 2** · 16/10 | Bot de recepción, mini app y conteos, con el servicio como dueño del registro: plan técnico con visto bueno y cinco ajustes | [plan](etapa-03/plan.md); rama `corte-2`. **F0 hecha:** el servicio corre sobre SQL Server (`Recepcion`, compat 120) con los datos migrados ([migracion.md](etapa-03/migracion.md)). **F1 a F5 hechas el 19/10; F6 y F7 el 20/10:** identidad, bot de Telegram (único receptor) y avisos; la atención del turno en la mini app con la REC creada en el servicio y copiada al WMS, que la deja de solo lectura; el interruptor `atencion_en` por almacén decide dónde se atiende; el conteo de existencia a ciegas con la foto del SIC, el umbral de RD$ 200 y el recuento para otra persona; las diferencias con motivo, ajuste (gerencia desde RD$ 5,000, referencia del SIC obligatoria) o investigación (auditor, 3 días hábiles), reflejadas en el Header del WMS con `FechaCierre` (el banco del cierre lo confirma con R12); la llegada a ciegas con averías, conduce, entrega incompleta o con sobrante retenido y lo recibido en Q, K y el historial de Logística; el resumen diario de las 18:30 (correo a compras y contabilidad, Telegram al aprobador), el catálogo entero de avisos probado con los plazos reales, y el flujo de n8n exportado con su prueba; el WMS en solo lectura con la insignia «mini app» y la cola retirada para los almacenes en la mini app («Camión salió» pasa a la mini app); las pantallas de trabajo rediseñadas (una lista con un producto abierto, guardar por línea, ceros y olvidos, la diferencia con su evidencia y sus motivos como botones, Telegram con MainButton y tema claro/oscuro) con capturas en `etapa-03/capturas-f7/`; el diccionario de datos (`etapa-03/diccionario.md`). **El corte 2 está construido entero;** faltan los recorridos de F2 a F7 en el clon. **Pendientes de producción:** los ocho ajustes de control de la revisión del 20/10 (`subida-produccion.md`, paso 0b)  **21/10:** la regla de las entregas (el servicio clasifica sin discutir; el conduce obligatorio si falta mercancía; lo que llega de más lo decide el almacén en la puerta: bonificación o no se recibe) y la navegación de la mini app (21/10): «Para usted ahora» por urgencia, «Hoy en el almacén», la ficha de la recepción con sus pasos, atrás siempre, selector de almacén recordado. **28/10:** el análisis OC → entrada en el ERP por proveedor (Excel) y la TV con la agenda de hoy por franjas y citas por proveedor (C1); C2 (citas acordadas) pendiente. |
| **4 · corte 3** · 28/10 | La OC con QR impresa desde el WMS, el aviso «voy de camino» del chofer (viaje con varias OC), el conteo provisional antes de la llegada y la entrada del ERP ligada a la REC por Referencia | [plan](etapa-04/plan.md): visto bueno del 28/10; **C2 construida el 28/10** (la OC con QR desde el WMS, la página del chofer con la hora estimada por ubicación, la TV con «en camino», el turno que cumple el viaje); **C3 construida el 28/10** (el conteo provisional nace con el aviso, se cuenta con las pantallas de siempre, nunca viaja al WMS y, al nacer la REC, se confirma si el stock del SIC no cambió o se descarta con su motivo); **C4 construida el 28/10** (la recepción del SIC con el id de la REC en Referencia —o por la OC si es única— liga la REC, termina la reserva de la OC y cierra el paso de Logística en el WMS; Compras recibe la tarea a los 2 días hábiles). **C5 construida el 28/10** (las diferencias se deciden en el WMS: pestaña «Diferencias» en Recepción con lista, evidencia y acciones; la mini app avisa y muestra; `WMS_Diferencias` la escribe el servicio). **29/10 (C6):** el recuento ya no frena la recepción (se hace después de recibir o al día siguiente; paso propio en la ficha con su trazabilidad; una REC recibida no retrocede) y ningún operario ve montos de diferencias (la mini app, los textos y los avisos al piso van en cantidades; el RD$ queda en `WMS_Diferencias` y en el aviso a gerencia). **29/10 (C7, C8):** el teórico del recuento suma lo recibido por REC sin entrada en el SIC (aviso sin cantidades al que recuenta; el detalle en la evidencia del WMS y de la ficha); el QR de la OC lleva `/oc/<número de OC>-<código al azar>` con solo la huella SHA-256 en el servicio, un código por OC conservado en `WMS_OC_Enlaces`, revocación desde el WMS y «Esta orden ya fue recibida». Queda el recorrido en el clon y las condiciones P1, P2 y P3. Condiciones P1 (Compras emite la OC antes del despacho), P2 (servicio con nombre fijo y HTTPS) y P3 (ajustes de control) |

**Capacidad de la base (ajuste 4 del corte 2, medido el 16/10):** SQL Server Express topa cada base en 10 GB. Las 14 fotos migradas pesan 2.6 MB de imagen (unos 195 KB cada una; la tabla `turnos.fotos`, 3.0 MB); la base entera reserva 80 MB. A 10 turnos por día con 2 fotos y 30 días de retención quedan unas 600 fotos vivas, alrededor de 120 MB; el tope queda a más de 50,000 fotos. Se vuelve a medir con `preparar_base.py` (lista filas y MB por tabla) cuando entren las fotos de conteos y averías.

**Hallazgos de la etapa 1:**
- la búsqueda de OC solo ve 30 días;
- la misma OC se puede cargar dos veces;
- la hora de llegada comparte columna con el contador de recuentos;
- placa y documentos son texto libre;
- hay riesgos de seguridad del WMS anotados para otra etapa.

**Hallazgos de la etapa 1b:**
- una pestaña `WMS_*` nueva detenía el cierre;
- Logística rehacía el transporte;
- en casi la mitad de las recepciones el motivo se escribía en lugar de la placa;
- no había forma de que algo externo escribiera en el WMS.

**Lo que se construyó en la etapa 2:**
- **Servicio de turnos (`turnos/`, Python):** página del chofer por QR y API privada con clave.
- **WMS de pruebas:**
  - pestaña `WMS_Recepcion_Llegada`;
  - recogida cada minuto;
  - cola de llegadas dentro de Recepción;
  - atención hasta crear la REC;
  - rechazo sin OC con correo a Compras;
  - Logística en solo lectura para las REC de turno.
- **Cierre:** la pestaña nueva declarada como opcional.
- **Para Compras:** 529 OC abiertas con más de 180 días, en `oc-abiertas-antiguas.csv` (local, fuera del repositorio: datos del SIC).

## Cómo vamos

- **Código:** commits pequeños. Desde el 10/11/2026, al cerrar cada fase con los bancos en verde: commit, etiqueta (por ejemplo `etapa6-F2`) y push al repositorio privado de GitHub. La mudanza al servidor se hace desde una etiqueta. Ver «El repositorio y las reglas de trabajo» en el [README](../README.md).
- **Pruebas en verde:**
  - 71 comprobaciones del servicio;
  - 16 del simulador;
  - 16 + 39 del cierre;
  - 47 pruebas Node sobre el código real del WMS, una de ellas contra el servicio Python en esta PC.
- **Clon (implementación V40):** en **@79** (corte 1). El corte 1.1 está en la rama `corte-1-1`, con sus pruebas en verde (77 + 75 + 49 + 16 + 30 del servicio, 16 del cierre, 65 del WMS), a la espera del push.
- **Producción:** sin tocar.

## Lo que falta

1. **QR desde el celular.** El servicio está arriba otra vez y el QR se regeneró con la IP nueva (`192.168.4.47`). Falta que marques **Privada** para Python en el firewall de Windows (el paso exacto está en el [README](etapa-02/README.md), sección 1).
2. **Push del corte 1.1 al clon** con la evidencia de la regla 2 y tu visto bueno; después el recorrido con el puente DRIVE (empresa, hora estimada, llamado en el celular, salida por QR y por «Camión salió», Logística, «me voy», un turno fuera de horario).
3. **Los horarios de cada almacén** (apertura, cierre de recepción y almuerzo) en `turnos/parametros/almacenes.json`: vinieron en blanco.
3b. **La Mini PC y el televisor** para la pantalla ([mini-pc.md](etapa-02b/mini-pc.md)).
4. **Terminar el recorrido en el clon:**
   - entrega parcial;
   - no esperado;
   - factura repetida;
   - sin placa;
   - rechazo con correo;
   - Logística;
   - recogida por el puente DRIVE.
5. **Antes de producción:**
   - servicio en el servidor de la empresa, con dirección fija y HTTPS;
   - medir las cuotas del exportador;
   - seguir los pasos de [subida-produccion.md](etapa-02/subida-produccion.md).
6. **Pendiente de la etapa 1:** la parte B, los tiempos de entrega por proveedor (consultas Q2 a Q5).
