# Plan para subir el clon al WMS original

Estado: **ejecutado**. Leído (solo leer) el 08/10/2026: producción tiene los
49 archivos del clon, idénticos salvo `WMS_Setup.js`, `appsscript.json` y
`Setup_Clon.js`, que no se suben; el link del personal (`AKfycbyYpnI2…GFow`)
estaba en la **versión 124** («V10- Reportes de auditoria y expediente»). El
08/10/2026 se subió «Mandar a contar» por el camino de abajo y quedó en la
**versión 125** («V10.1- Mandar a contar desde Conteos y cierre»): bajar
producción, carpeta aparte con los 2 archivos que cambian, `clasp push`,
verificar bajando de nuevo, y `clasp deploy -i AKfycbyYpnI2…` con
la cuenta que implementa, la que publicó la 124 (la app
corre como quien la implementa: con otra cuenta cambian permisos y correo).
Cada cambio nuevo en el clon se sube igual.
Lo que sigue salió de leer el proyecto original el 02/10/2026, antes de subir.

## Cómo está producción hoy

| | |
|---|---|
| Proyecto | `‹el ID del proyecto de Apps Script (en .clasp.json, fuera de git)›` |
| El link que usa el personal | implementación `AKfycbyYpnI2…GFow`, hoy en la **versión 123** («V9.1- Reporte mejoras») |
| Código sin publicar | `Auth.js` (+5 −1) y `Setup_Conexion.js` están en el editor y **no** en la versión 123 |
| Archivos | 40; 32 son idénticos a los del clon |

El link no cambia al subir: se **edita la implementación que ya existe** para
que apunte a una versión nueva (`clasp deploy -i <ese ID>`). Es lo mismo que se
hace con la V40 del clon. Al refrescar la pantalla, el personal ve lo nuevo.

## Qué se sube y qué no

**Archivos nuevos (9):** `Controller_Expediente`, `Controller_Cartera`,
`Controller_AuditoriaRecepciones`, `Controller_Traslados`,
`Controller_Sobreventa`, `Controller_Saldos`, `Controller_ConteosCierre`,
`Controller_Exportador`, `Controller_IA_Privacidad`.

**Archivos que ya existen y cambian (6):** `Controller_Reportes`,
`Controller_IA`, `Controller_Automation`, `JS_Monitor.html`,
`View_Monitor.html`, `PDF_Template_Reporte.html`.

**No se suben:**

* `Setup_Clon.js` — es del entorno de pruebas;
* `WMS_Setup.js` — la única diferencia es el menú «Entorno de pruebas»;
* `appsscript.json` — el del clon dice acceso «solo yo» y no declara permisos;
  el de producción dice «cualquiera» y declara los suyos. **Subir el del clon
  dejaría al personal sin entrar.**

## Cómo se hace, en orden

1. **Fuera de horario.** El personal trabaja sobre el mismo link.
2. Bajar producción **de nuevo** a una carpeta aparte (puede haber cambiado
   desde este plan) y comprobar que los 32 archivos comunes siguen idénticos.
3. Armar la carpeta de subida: producción tal como está + los 9 nuevos + los 6
   que cambian. Nunca se sube desde la carpeta del clon.
4. Correr los bancos contra esa carpeta.
5. `clasp push` — deja el código en el editor de producción. **El personal
   todavía no lo ve**: sigue en la versión 123.
6. Probar en el link de desarrollo (`/dev`, solo editores): entrar, abrir cada
   reporte nuevo, y los de siempre.
7. `clasp deploy -i AKfycbyYpnI2…` — ahora sí lo ve el personal, en el mismo link.
8. Si algo falla: `clasp deploy -i AKfycbyYpnI2… -V 123` y vuelve a lo de hoy
   en segundos. Las versiones no se borran.

## Lo que hay que saber antes

* **La cuenta.** La aplicación corre «como quien la implementó». Hay que subir
  con la misma cuenta que publicó la versión 123; con otra, los correos y los
  permisos pasan a ser de esa otra. `clasp` está hoy con
  la cuenta que implementa, que sí ve el proyecto original.
* **Al publicar se va también lo que está sin publicar** en el editor de
  producción (`Auth.js`, `Setup_Conexion.js`). Hay que saber qué son.
* **El Expediente escribe en el libro real:** la primera vez que alguien
  registra una acción crea las hojas `WMS_Expediente_Acciones` y
  `WMS_Cruces_Frecuentes`. Los demás reportes solo leen.
* **El exportador** necesita, ya en producción, la propiedad `EXPORT_FOLDER_ID`
  y su disparador. El proyecto original declara sus permisos a mano y no
  incluye el de administrar disparadores: se crea desde el menú **Activadores**
  (función `exportarInstantaneaADrive`, diario, de 19:00 a 20:00).
* **El cierre semanal** pasa al libro real después, en la PC:
  `cargar.py --cambiar-libro-wms` (ver `INSTALAR_EN_WMS_ORIGINAL.md`).
