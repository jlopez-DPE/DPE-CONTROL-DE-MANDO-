# modo_mixto.ps1 - Pasa la instancia SQL Server Express a modo mixto (decisión D6, etapa 5, E6) o lo revierte.
# Hace falta para el login aud_lector (solo lectura sobre las vistas aud) y para Excel por ODBC con ese login.
# Correr como ADMINISTRADOR, con el servicio de turnos parado (reinicia SQL Server):
#   powershell -ExecutionPolicy Bypass -File turnos\modo_mixto.ps1              -> LoginMode = 2 (Windows y SQL) y reinicia MSSQL$SQLEXPRESS
#   powershell -ExecutionPolicy Bypass -File turnos\modo_mixto.ps1 -Revertir    -> LoginMode = 1 (solo Windows)
# Después: turnos\.venv\Scripts\python turnos\preparar.py (crea TURNOS_AUD_CLAVE en turnos\.env si falta) y
#          turnos\.venv\Scripts\python turnos\preparar_base.py (crea el login aud_lector con esa clave y el GRANT SELECT ON SCHEMA::aud).
param([switch]$Revertir, [string]$Instancia = "SQLEXPRESS")
$ErrorActionPreference = "Stop"
$yo = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $yo.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Corra esto en una consola de administrador (clic derecho -> Ejecutar como administrador)." }
$nombre = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL").$Instancia
if (-not $nombre) { throw "No existe la instancia $Instancia en esta PC." }
$clave = "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\$nombre\MSSQLServer"
$antes = (Get-ItemProperty $clave -Name LoginMode).LoginMode
$modo = if ($Revertir) { 1 } else { 2 }
Set-ItemProperty -Path $clave -Name LoginMode -Value $modo -Type DWord
Restart-Service -Name ("MSSQL`$" + $Instancia) -Force
$despues = (Get-ItemProperty $clave -Name LoginMode).LoginMode
"LoginMode: $antes -> $despues en $clave. Servicio MSSQL`$$Instancia reiniciado."
if ($modo -eq 2) { "Siga con: turnos\.venv\Scripts\python turnos\preparar.py  y luego  turnos\.venv\Scripts\python turnos\preparar_base.py" }
