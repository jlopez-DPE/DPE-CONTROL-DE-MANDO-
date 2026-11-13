# Etapa 1c · Inventario del servidor de la empresa (solo lectura)

El servicio de turnos y, más adelante, el bot de recepción van a correr en el servidor de la empresa (Windows Server con n8n y SQL Server). Antes de instalar nada hay que saber qué hay: cómo se publica el HTTPS de n8n, si el servidor está en una oficina o en la nube, si su SQL Server es el del SIC, y cuánto espacio y qué herramientas tiene.

Para eso está `inventario_servidor.ps1`: un script de PowerShell que **solo lee** y deja un archivo de texto en el Escritorio. Yo no tengo acceso al servidor: tú lo copias, lo corres y me traes el archivo.

## Qué hace y qué no hace el script

- Lee: sistema, red, puertos a la escucha, IP pública, indicios de nube, IIS y otros servidores web, certificados, túneles, n8n (servicio, tarea, node, docker o pm2), SQL Server (instancias, bases, autenticación, SQL Browser, disco), Python y Node, tareas programadas, servicios y firewall.
- **No instala nada, no cambia configuración, no reinicia nada.** No tiene ningún `Set-`, `New-`, `Remove-`, `Stop-`, `Start-`, `Restart-` ni `Install-`; `netsh` y `docker` se usan solo con subcomandos de consulta (`show`, `ps`, `inspect`, `version`). Puedes comprobarlo tú mismo en el servidor:

  ```powershell
  Select-String -Path .\inventario_servidor.ps1 -Pattern '\b(Set|New|Remove|Stop|Start|Restart|Install)-'
  ```

  No debe devolver ninguna línea.
- **No escribe nada** fuera de `inventario_<fecha>.txt`.
- **No muestra contraseñas, claves ni cadenas de conexión.** Las variables de entorno salen solo por su nombre; los archivos `.env` se leen solo para listar nombres; `config` de `.n8n`, `cert.pem` y los `.json` de túneles no se leen. Además, todo lo que se escribe pasa por un filtro que tapa cualquier cosa con forma de `password=`, `token=`, `Bearer …`, `usuario:clave@` o cadena de conexión.
- **Corre como usuario normal.** Lo que exija administrador (sitios de IIS, procesos y tareas de otros usuarios, algunas carpetas) se intenta y, si falla, queda anotado como `[sin permiso]`.
- **Red:** hace una sola consulta a un servicio de IP pública (`api.ipify.org`) y una a la dirección de metadatos de nube (`169.254.169.254` y `metadata.google.internal`), que solo responde dentro de Azure, AWS o Google Cloud. También intenta conectarse a las instancias locales de SQL Server con tu usuario de Windows, solo para leer nombres y tamaños de bases.
- Dura entre 1 y 3 minutos (en esta PC, 66 segundos). Necesita Windows PowerShell 5.1 o más nuevo, que trae todo Windows Server desde 2016; si el servidor dice que la versión es menor, dímelo y lo adapto.

## 1. Copiar el script al servidor por escritorio remoto

Cualquiera de estas tres formas sirve; la primera es la que siempre funciona.

**A. Por el portapapeles (texto).** En tu PC, abre `planificacion\etapa-01c\inventario_servidor.ps1` con el Bloc de notas, `Ctrl+A`, `Ctrl+C`. En el servidor, abre el Bloc de notas, `Ctrl+V`, y guárdalo en el Escritorio como `inventario_servidor.ps1` con «Tipo: Todos los archivos». La codificación da igual (el script no tiene acentos).

**B. Con la unidad de tu PC compartida en la sesión remota.** En Conexión a Escritorio remoto, antes de conectar: «Mostrar opciones» → pestaña «Recursos locales» → «Más…» → marca «Unidades» (o solo C:). Dentro de la sesión, en el Explorador verás `\\tsclient\C`. Copia desde `\\tsclient\C\Users\Owner\Desktop\App investigacion Productos\planificacion\etapa-01c\inventario_servidor.ps1` al Escritorio del servidor.

**C. Copiar y pegar el archivo.** Si el portapapeles de la sesión permite archivos, `Ctrl+C` sobre el archivo en tu PC y `Ctrl+V` en el Escritorio del servidor.

## 2. Correrlo

1. En el servidor, abre **PowerShell** (el normal, con tu usuario; no hace falta «como administrador»).
2. Escribe:

   ```powershell
   cd $env:USERPROFILE\Desktop
   powershell -NoProfile -ExecutionPolicy Bypass -File .\inventario_servidor.ps1
   ```

   `-ExecutionPolicy Bypass` vale solo para esa ejecución: **no cambia la política del equipo**. No uses `Set-ExecutionPolicy`.
3. Va mostrando el nombre de cada apartado. Al final dice `Listo. Archivo: …` y cuántos apartados quedaron sin permiso.

Si Windows muestra «La ejecución de scripts está deshabilitada en este sistema», es que faltó `-ExecutionPolicy Bypass` en la línea; vuelve a escribirla completa. Si el antivirus retiene el archivo, dímelo antes de hacer nada.

**Opcional, si tienes una cuenta con administrador:** una segunda corrida en una PowerShell «como administrador» trae lo que la primera marcó `[sin permiso]` (sitios de IIS, procesos y tareas de otros usuarios). Sigue siendo de solo lectura. Guarda los dos archivos, que llevan fecha y hora distintas.

## 3. Qué traer de vuelta

El archivo `inventario_<fecha>.txt` que quedó en el Escritorio del servidor (por ejemplo `inventario_20261016_1130.txt`). Cópialo a tu PC por el mismo camino de ida (abrirlo en el Bloc de notas y pegar el texto en un archivo nuevo, o por `\\tsclient\C`), y ponlo en `planificacion\etapa-01c\`. Esa carpeta tiene un `.gitignore` para que los inventarios no entren al repositorio: traen nombres de equipo, IP y usuarios.

Antes de pasármelo, ábrelo y revisa el apartado «10. LECTURA RÁPIDA» y, si quieres, busca `password`, `pwd` y `token`: el script los tapa, pero la última mirada es tuya. Las IP, los nombres de equipo, de servicios y de bases sí vienen, porque son lo que hace falta.

## 4. Lo que sigue

Con el archivo escribo `servidor.md`: qué hay en el servidor, qué falta para correr con HTTPS el servicio de turnos y la mini app (producción y pruebas), si la instancia de SQL Server es la del SIC y dónde conviene poner la base nueva del servicio, y los riesgos.
