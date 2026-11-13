# programar_servicio.ps1 - El servicio de recepcion y el puente, sin depender de la sesion (10/11/2026).
#
#   En una consola de PowerShell abierta COMO ADMINISTRADOR, desde la carpeta turnos:
#     powershell -ExecutionPolicy Bypass -File programar_servicio.ps1            registra (o actualiza) las tareas
#     powershell -ExecutionPolicy Bypass -File programar_servicio.ps1 -Quitar    las borra
#
#   Recepcion - servicio           al iniciar el sistema y cada 5 minutos: vigia.py servicio   (sin sesion, S4U)
#   Recepcion - puente             al iniciar el sistema y cada 5 minutos: vigia.py puente     (sin sesion, S4U)
#   Recepcion - copia del respaldo al iniciar sesion y cada hora: copia_respaldo.py         (en la sesion; solo si hay
#                                  TURNOS_RESPALDO_COPIA_DIR en turnos\.env)
#
# POR QUE ASI (propuesta-servicio-siempre-arriba.md, con visto bueno del 10/11/2026)
#
#   El servicio y el puente corrian en pestanas de la sesion: al cerrarla o apagar la PC morian y nadie los
#   levantaba. Ahora el Programador de tareas corre el vigia sin sesion (S4U: con la cuenta del usuario, sin
#   guardar su clave) al iniciar el sistema y cada 5 minutos. El vigia mira el candado de instancia.py: si el
#   programa ya corre, no hace nada; si no, lo arranca y espera. Asi, si el programa muere, vuelve en 5 minutos
#   o menos. "Una instancia a la vez" (IgnoreNew) y sin tiempo limite: mientras el vigia espera al programa, la
#   tarea sigue "en ejecucion" y la repeticion no abre otro.
#
#   Privilegios normales (Limited): el servicio no los necesita, y asi servicio.ps1 puede pararlo sin consola
#   de administrador. Prioridad 5 (normal): el Programador da 7, por debajo de lo normal, si no se dice.
#
#   Sin sesion no hay unidad G: (Google Drive vive en la sesion): la copia del respaldo pasa a una tarea de la
#   sesion, y este script deja TURNOS_RESPALDO_COPIA_EN_SESION=1 en turnos\.env para que el servicio no la intente.
#   -Quitar lo devuelve a 0.
#
#   Para que encender sea arrancar de verdad (y "al iniciar el sistema" corra), el inicio rapido tiene que estar
#   apagado: lo hace cierre_semanal\energia_pc.ps1, que se corre antes que este.
param([switch]$Quitar)

$ErrorActionPreference = 'Stop'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Este script tiene que correr en una consola de PowerShell abierta como administrador." }

$turnos = Split-Path -Parent $MyInvocation.MyCommand.Path
$raiz = Split-Path -Parent $turnos
$py = Join-Path $turnos '.venv\Scripts\python.exe'
$envArchivo = Join-Path $turnos '.env'
$usuario = "$env:USERDOMAIN\$env:USERNAME"
$nombres = 'Recepcion - servicio', 'Recepcion - puente', 'Recepcion - copia del respaldo'

function Poner-Env($clave, $valor) {
    # Cambia (o agrega, o con $null quita) una linea CLAVE=valor de turnos\.env, sin tocar las demas ni la codificacion.
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $lineas = @()
    if (Test-Path $envArchivo) { $lineas = [IO.File]::ReadAllLines($envArchivo, $utf8) }
    $nuevas = @($lineas | Where-Object { $_ -notmatch ("^\s*" + [regex]::Escape($clave) + "\s*=") })
    if ($null -ne $valor) { $nuevas += "$clave=$valor" }
    [IO.File]::WriteAllLines($envArchivo, [string[]]$nuevas, $utf8)
}

function Leer-Env($clave) {
    if (-not (Test-Path $envArchivo)) { return '' }
    $m = Select-String -Path $envArchivo -Pattern ("^\s*" + [regex]::Escape($clave) + "\s*=\s*(.*)$") | Select-Object -Last 1
    if ($m) { return $m.Matches[0].Groups[1].Value.Trim() } else { return '' }
}

if ($Quitar) {
    foreach ($n in $nombres) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName $n -Confirm:$false
            Write-Host "Quitada: $n"
        }
    }
    Poner-Env 'TURNOS_RESPALDO_COPIA_EN_SESION' $null
    Write-Host "TURNOS_RESPALDO_COPIA_EN_SESION quitado de turnos\.env: el servicio vuelve a copiar el respaldo el mismo."
    Write-Host "El servicio y el puente que la tarea arranco siguen corriendo hasta que los pare: turnos\servicio.ps1 parar"
    exit 0
}

if (-not (Test-Path $py)) { throw "No esta $py (el entorno del servicio)." }
foreach ($f in 'vigia.py', 'copia_respaldo.py', 'correr.py', 'puente.py') {
    if (-not (Test-Path (Join-Path $turnos $f))) { throw "Falta turnos\$f" }
}

# El historial del Programador de tareas, para ver por que una tarea no corrio.
& wevtutil set-log Microsoft-Windows-TaskScheduler/Operational /enabled:true

$repeticion = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
$alIniciar = New-ScheduledTaskTrigger -AtStartup
$alIniciar.Repetition = $repeticion
$desdeAhora = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)

$ajustes = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -Priority 5
$sinSesion = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U -RunLevel Limited

foreach ($prog in 'servicio', 'puente') {
    $n = "Recepcion - $prog"
    $accion = New-ScheduledTaskAction -Execute $py -Argument "turnos\vigia.py $prog" -WorkingDirectory $raiz
    Register-ScheduledTask -TaskName $n -Action $accion -Trigger @($alIniciar, $desdeAhora) -Settings $ajustes -Principal $sinSesion `
        -Description "vigia.py ${prog}: lo arranca si no corre (propuesta-servicio-siempre-arriba.md). Parar: turnos\servicio.ps1 parar" -Force | Out-Null
    Write-Host "Registrada: $n (sin sesion, cada 5 minutos)"
}

$copiaDir = Leer-Env 'TURNOS_RESPALDO_COPIA_DIR'
if ($copiaDir) {
    $repHora = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 1)).Repetition
    $alEntrar = New-ScheduledTaskTrigger -AtLogOn -User $usuario
    $alEntrar.Repetition = $repHora
    $cadaHora = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
    $ajustesCopia = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -StartWhenAvailable
    $enSesion = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
    $accionCopia = New-ScheduledTaskAction -Execute $py -Argument "turnos\copia_respaldo.py" -WorkingDirectory $raiz
    Register-ScheduledTask -TaskName 'Recepcion - copia del respaldo' -Action $accionCopia -Trigger @($alEntrar, $cadaHora) -Settings $ajustesCopia `
        -Principal $enSesion -Description "copia_respaldo.py: los .bak que falten en TURNOS_RESPALDO_COPIA_DIR (Google Drive vive en la sesion)" -Force | Out-Null
    Poner-Env 'TURNOS_RESPALDO_COPIA_EN_SESION' '1'
    Write-Host "Registrada: Recepcion - copia del respaldo (en la sesion, cada hora) y TURNOS_RESPALDO_COPIA_EN_SESION=1 en turnos\.env"
} else {
    Write-Host "Sin TURNOS_RESPALDO_COPIA_DIR en turnos\.env: no hay copia del respaldo que programar."
}

Write-Host ""
foreach ($n in $nombres) {
    $t = Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    if ($t) { Write-Host ("  {0,-32} {1,-12} {2}" -f $n, $t.Principal.LogonType, $t.State) }
}
Write-Host ""
Write-Host "Listo. Si el servicio y el puente corren en pestanas de la terminal, cierrelos (Ctrl+C):"
Write-Host "el vigia los arranca en menos de 5 minutos. Para ver como estan: turnos\servicio.ps1 estado"
