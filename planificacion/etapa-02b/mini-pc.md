# La pantalla de turnos en la TV: preparar la Mini PC

Corte 1.1. Una pantalla por almacén, servida por el servicio de turnos en `TURNOS_BASE_URL/pantalla/<almacén>-<código>`. Muestra solo el **número y la hora** de los turnos (en espera, en atención y el llamado, con sonido), y las **llegadas probables de hoy** con proveedor, OC y mercancía (D14). Se actualiza sola cada 10 s y avisa si pierde la conexión.

## El equipo

- Cualquier Mini PC sencilla con Windows 10/11 (por ejemplo, Intel N100 o parecido, 8 GB de memoria, 128 GB de disco) y salida HDMI. No corre nada pesado: solo una página.
- Conectada **por cable** a la red donde está el servicio de turnos (la misma que el WMS alcanza). Por Wi-Fi también funciona, pero se cae más.
- Un televisor con HDMI y bocinas (el llamado suena por HDMI).
- **Sin cuenta de Google** ni sesión del WMS: la pantalla no entra al WMS; solo abre la página del servicio.

## 1. La dirección de la pantalla

En la PC del servicio:

```powershell
turnos\.venv\Scripts\python turnos\qr.py --tv
```

Deja las direcciones en `turnos\qr\pantallas.txt`, una por almacén. Copie la del almacén que corresponda. El código es parte de la dirección: no la publique; si se filtra, `--rotar-tv 101` la cambia.

## 2. Chrome en modo quiosco

1. Instale Google Chrome (o Microsoft Edge, que viene con Windows; los pasos son los mismos cambiando `chrome.exe` por `msedge.exe`).
2. Cree un acceso directo en el escritorio con este destino (una sola línea; cambie la dirección):

   ```text
   "C:\Program Files\Google\Chrome\Application\chrome.exe" --kiosk --autoplay-policy=no-user-gesture-required --noerrdialogs --disable-infobars --disable-session-crashed-bubble --user-data-dir=C:\pantalla-turnos "http://SERVIDOR:8080/pantalla/101-CODIGO"
   ```

   - `--kiosk`: pantalla completa sin barras; se sale con Alt+F4.
   - `--autoplay-policy=no-user-gesture-required`: el sonido del llamado suena sin que nadie toque la pantalla. Si por alguna razón el navegador lo bloquea, la página muestra un botón «Tocar una vez para activar el sonido»: un clic con el ratón y listo hasta el próximo arranque.
   - `--user-data-dir`: un perfil propio, sin extensiones ni sesiones de nadie.
3. Pruebe el acceso directo. Debe verse la pantalla oscura con «Recepción · Almacén 101» y la hora.

## 3. Arranque automático

1. Cree una cuenta **local** para la pantalla (Configuración → Cuentas → Otros usuarios → «Agregar otro usuario» → «No tengo la información de inicio de sesión» → «Agregar un usuario sin cuenta Microsoft»), por ejemplo `pantalla`, y déjela como **usuario estándar, sin permisos de administrador**. La cuenta de administrador queda aparte para el mantenimiento.
2. Configure el inicio de sesión automático con esa cuenta: Win+R, `netplwiz`, elija `pantalla`, desmarque «Los usuarios deben escribir su nombre y contraseña», Aceptar (le pide la contraseña de esa cuenta una vez).
3. Entre con `pantalla`, cree el acceso directo del paso 2 y cópielo a su carpeta de inicio: Win+R, `shell:startup`, Enter, y pegue ahí el acceso directo.
4. Reinicie. Chrome debe abrir solo en pantalla completa.

**Alternativa sin acceso directo: el modo quiosco de Windows (Acceso asignado).** Configuración → Cuentas → Otros usuarios → «Configurar un quiosco» → elija o cree la cuenta local `pantalla` → aplicación **Microsoft Edge** → «Como una pantalla digital o pantalla interactiva» → pegue la dirección de la pantalla. Windows entra solo con esa cuenta y abre Edge a pantalla completa, sin barra ni escritorio; para salir, Ctrl+Alt+Supr. En este modo el sonido también necesita el primer clic (el botón verde de la página) si Edge lo bloquea.

## 3b. Que Windows no reinicie en horario de recepción

Configuración → Windows Update → Opciones avanzadas → **Horas activas**: ponga el horario de recepción con margen (por ejemplo, de 06:00 a 20:00, el máximo son 18 horas). Las actualizaciones se instalan igual, pero el reinicio queda para fuera de ese horario. Con el inicio de sesión automático y el acceso directo en inicio, la pantalla vuelve sola después de reiniciar.

## 4. Que la pantalla no se apague

- Configuración → Sistema → Energía: pantalla «Nunca» y suspensión «Nunca» (con corriente).
- En el televisor, desactive el apagado automático por inactividad (cada marca lo llama distinto: «temporizador de apagado», «ahorro de energía», «sin señal»).
- Si la Mini PC tiene BIOS con «Restore on AC power loss» o «Power on after power failure», actívelo: al volver la luz, enciende sola.

## 5. Volumen y sonido

- Salida de audio: HDMI al televisor (Configuración → Sistema → Sonido).
- Volumen de Windows al 80 % y el del televisor donde se oiga en el muelle. El llamado son seis tonos cortos; se repite solo cuando el WMS llama a otro turno.

## 6. Si algo falla

| Síntoma | Qué mirar |
|---|---|
| Franja roja «Sin conexión con el servicio de turnos» | El servicio está apagado o la Mini PC no llega a él. En la PC del servicio: `turnos\.venv\Scripts\python turnos\correr.py`. Pruebe la dirección desde otro equipo |
| «Esta dirección no existe» | El código cambió (`--rotar-tv`) o se copió mal. Vuelva a `pantallas.txt` |
| No suena | Clic en la pantalla una vez (botón verde). Revise la salida HDMI y el volumen |
| Las llegadas probables no aparecen | Es normal hasta que el WMS mande la lista de proveedores (cada 15 min, `TURNOS_PROVEEDORES_MIN`) y haya OC abiertas recientes |
| Se ve una barra de Chrome arriba | No se abrió con `--kiosk`: revise el acceso directo |

## Lo que la pantalla no hace

- No muestra chofer, placa ni factura de ningún turno.
- No permite hacer nada: es solo lectura. Las acciones (atender, cancelar, «Camión salió») van en el WMS.
