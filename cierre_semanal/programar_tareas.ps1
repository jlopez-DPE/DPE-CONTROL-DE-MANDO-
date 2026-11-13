# programar_tareas.ps1 - Las dos vueltas del cierre, en el Programador de tareas de Windows.
#
#   Cierre semanal - pulso            lunes a viernes, cada 30 minutos de 07:30 a 18:00   ciclo.py
#   Cierre semanal - reporte del dia  lunes a viernes, 18:10                              ciclo.py --dia
#   Cierre semanal - respaldo         todos los dias, 18:45 (y al encender si se perdio)   respaldo_cierre.py
#   Cierre semanal - vuelta corta     lunes a viernes, cada 10 minutos de 07:05 a 18:55   ciclo.py --corta        (etapa 6, F5)
#   Cierre semanal - latido           siempre, al iniciar el sistema y cada 5 minutos     vigilante_salud.py      (etapa 6, F5)
#
#   La vuelta corta va a los minutos 5, 15, 25...: nunca arranca junto con la completa (a las :00 y :30). Si la completa
#   sigue corriendo, la corta no arranca; si la corta sigue corriendo, la completa la espera (ciclo.py).
#   El latido corre como el vigia del servicio (turnos\programar_servicio.ps1): sin sesion iniciada (S4U), al iniciar el
#   sistema y cada 5 minutos, todos los dias y a toda hora. Si deja de llegar en horario, n8n avisa que la PC esta
#   apagada; si llega y el cierre no corre, avisa que el cierre esta parado.
#
#   Desde el 10/11/2026 corren con el Python de su propio entorno, cierre_semanal\.venv (pythonw.exe, sin ventana),
#   armado con cierre_semanal\requirements.txt. Antes, con el Python global de la PC.
#
#   En una consola de PowerShell abierta COMO ADMINISTRADOR, desde esta carpeta:
#     powershell -ExecutionPolicy Bypass -File programar_tareas.ps1            las registra (o las actualiza)
#     powershell -ExecutionPolicy Bypass -File programar_tareas.ps1 -Quitar    las borra
#
# POR QUE ASI (10/11/2026)
#
#   Hasta el 10/11 corrian "solo con la sesion iniciada" (Interactive) y sin
#   privilegios. La PC se apaga varias veces al dia con el inicio rapido de
#   Windows (Winlogon 7002 y, dos segundos despues, Kernel-Power 42: pedido
#   apagar, efectivo hibernar; el 09/11 de 17:52 a 19:38) y, enchufada, entra
#   en espera moderna a la hora sin uso (lo corrige energia_pc.ps1, que se
#   corre junto con este). Sin sesion, la vuelta no corre y la tarea queda en 0x800710E0
#   ("el operador o el administrador rechazo la solicitud"): asi se perdieron
#   el 18:10 del 07/10 y todo desde el 06/11 18:10. Por eso:
#
#   - Corren con la cuenta del usuario SIN sesion iniciada (S4U: Windows no
#     guarda la clave) y con privilegios (RunLevel Highest).
#   - Despiertan la PC (WakeToRun), y el plan de energia permite los
#     temporizadores de activacion con corriente y con bateria.
#   - Si se perdio la hora (PC apagada), corren en cuanto se pueda
#     (StartWhenAvailable); si fallan, se reintentan 3 veces cada 5 minutos.
#   - El historial del Programador de tareas queda activado: si vuelve a
#     rechazar una vuelta, se ve por que.
#
#   Sin sesion, S4U no tiene credenciales de red de Windows. No hacen falta:
#   el SIC entra con usuario SQL y n8n por HTTPS; la base local, con la cuenta.
#   Si Google Drive no esta corriendo (vive en la sesion), no hay unidad G: y
#   esa vuelta no trae la instantanea nueva del WMS: la carga lo dice y la R00
#   avisa que el WMS es viejo. Lo demas corre igual.
param([switch]$Quitar)

$nombres = 'Cierre semanal - pulso', 'Cierre semanal - reporte del dia', 'Cierre semanal - respaldo', 'Cierre semanal - vuelta corta', 'Cierre semanal - latido'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Este script tiene que correr en una consola de PowerShell abierta como administrador." }

if ($Quitar) {
    foreach ($n in $nombres) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $n -Confirm:$false
            "quitada: $n"
        }
    }
    return
}

$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
# El Python del entorno del cierre (10/11/2026), no el global de la PC.
$pythonw = Join-Path $aqui '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) {
    throw "no esta $pythonw : arme el entorno (python -m venv cierre_semanal\.venv y pip install -r cierre_semanal\requirements.txt)"
}
$ciclo = '"' + (Join-Path $aqui 'ciclo.py') + '"'

$dias = 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'
$ajustes = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 40) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun -StartWhenAvailable `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
$usuario = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$quien = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U -RunLevel Highest

# El pulso: un disparador semanal que se repite cada 30 minutos durante 10 h 45 min (07:30 ... 18:00).
$cada = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $dias -At '07:30'
$cada.Repetition = (New-ScheduledTaskTrigger -Once -At '07:30' -RepetitionInterval (New-TimeSpan -Minutes 30) `
    -RepetitionDuration (New-TimeSpan -Hours 10 -Minutes 45)).Repetition
Register-ScheduledTask -TaskName $nombres[0] -Force -Settings $ajustes -Principal $quien -Trigger $cada `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument $ciclo -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: carga, reglas y paquete del bot, cada media hora (sin sesion iniciada)' | Out-Null

Register-ScheduledTask -TaskName $nombres[1] -Force -Settings $ajustes -Principal $quien `
    -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek $dias -At '18:10') `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument ($ciclo + ' --dia') -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: carga, reglas, reporte del dia y PDF (sin sesion iniciada)' | Out-Null

# El respaldo diario de AuditoriaCierre (10/11/2026): todos los dias a las 18:45, despues del reporte; si la PC estaba
# apagada, al encender (StartWhenAvailable). respaldo_cierre.py no hace nada si el ultimo bueno tiene menos de 23 horas.
$ajustesRespaldo = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10)
$respaldo = '"' + (Join-Path $aqui 'respaldo_cierre.py') + '"'
Register-ScheduledTask -TaskName $nombres[2] -Force -Settings $ajustesRespaldo -Principal $quien `
    -Trigger (New-ScheduledTaskTrigger -Daily -At '18:45') `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument $respaldo -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: respaldo diario de AuditoriaCierre (COPY_ONLY, CHECKSUM, verificado, 7 aqui y 30 en la copia)' | Out-Null

# La vuelta corta (etapa 6, F5): de lunes a viernes, cada 10 minutos de 07:05 a 18:55 (11 h 50 min). Sin sesion, como las
# otras vueltas. No despierta la PC (la despierta el pulso de cada media hora) y no se reintenta: en 10 minutos viene otra.
$ajustesCorta = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 9) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$cadaDiez = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $dias -At '07:05'
$cadaDiez.Repetition = (New-ScheduledTaskTrigger -Once -At '07:05' -RepetitionInterval (New-TimeSpan -Minutes 10) `
    -RepetitionDuration (New-TimeSpan -Hours 11 -Minutes 55)).Repetition
Register-ScheduledTask -TaskName $nombres[3] -Force -Settings $ajustesCorta -Principal $quien -Trigger $cadaDiez `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument ($ciclo + ' --corta') -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: la vuelta corta, solo la recepcion del servicio, cada 10 minutos (sin sesion iniciada)' | Out-Null

# El latido (etapa 6, F5): como el vigia del servicio. Sin sesion (S4U), al iniciar el sistema y cada 5 minutos, siempre.
# Sin privilegios (no los necesita), una instancia a la vez, dos minutos de tope y sin reintentos: en 5 minutos viene otro.
$latido = '"' + (Join-Path $aqui 'vigilante_salud.py') + '"'
$cadaCinco = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
$alIniciar = New-ScheduledTaskTrigger -AtStartup
$alIniciar.Repetition = $cadaCinco
$desdeAhora = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$ajustesLatido = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$sinSesion = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $nombres[4] -Force -Settings $ajustesLatido -Principal $sinSesion -Trigger @($alIniciar, $desdeAhora) `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument $latido -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: el latido a n8n (como esta el servicio de recepcion y si el cierre corre), cada 5 minutos, sin sesion iniciada' | Out-Null

# El historial del Programador de tareas (estaba apagado: no habia como ver por que rechazaba).
wevtutil set-log 'Microsoft-Windows-TaskScheduler/Operational' /enabled:true | Out-Null
"historial del Programador de tareas: " + (Get-WinEvent -ListLog 'Microsoft-Windows-TaskScheduler/Operational').IsEnabled

# Los temporizadores de activacion del plan de energia activo (con corriente y con bateria), para que WakeToRun despierte la PC.
powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP RTCWAKE 1
powercfg /setdcvalueindex SCHEME_CURRENT SUB_SLEEP RTCWAKE 1
powercfg /setactive SCHEME_CURRENT
"temporizadores de activacion:"
powercfg /query SCHEME_CURRENT SUB_SLEEP RTCWAKE | Select-String 'ndice|Index'

Get-ScheduledTask -TaskName 'Cierre semanal*' | ForEach-Object {
    $i = Get-ScheduledTaskInfo -TaskName $_.TaskName
    [PSCustomObject]@{ Tarea = $_.TaskName; Inicio = $_.Principal.LogonType; Nivel = $_.Principal.RunLevel; Despierta = $_.Settings.WakeToRun
                       Recupera = $_.Settings.StartWhenAvailable; Reintentos = $_.Settings.RestartCount; Proxima = $i.NextRunTime }
} | Format-Table -AutoSize
