# programar_latido.ps1 - Solo la tarea del latido (25/11/2026).
#
#   Cierre semanal - latido    siempre, al iniciar el sistema y cada 5 minutos    vigilante_salud.py
#
#   Es el mismo bloque de programar_tareas.ps1, aparte: registra (o quita) SOLO el latido y no toca las otras tareas del
#   cierre. programar_tareas.ps1 las registra todas, tambien la vuelta corta, que no debe correr mientras la recepcion del
#   servicio este en pausa, y vuelve a registrar el pulso y el reporte del dia.
#
#   ANTES de registrar comprueba, y si algo falta lo dice y no registra nada (una tarea que no puede mandar correria cada
#   5 minutos para nada y la R00 lo repetiria en cada vuelta):
#     1. que en el .env de la raiz esten N8N_SALUD_WEBHOOK y N8N_SALUD_TOKEN (el flujo salud_recepcion.json importado y
#        activo en n8n: cierre_semanal\n8n\README.md, "Importarlo");
#     2. que haya a quien avisar: cierre_semanal\parametros\destinatarios.json con el Admin o la lista de fallas
#        (-SinDestinos lo salta, para cuando la lista esta en "destinos_respaldo" del flujo);
#     3. que un latido de prueba llegue a n8n (lo manda de verdad; con la recepcion en pausa va con ok y sin alertas).
#
#   En una consola de PowerShell abierta COMO ADMINISTRADOR, desde esta carpeta:
#     powershell -ExecutionPolicy Bypass -File programar_latido.ps1            la registra (o la actualiza)
#     powershell -ExecutionPolicy Bypass -File programar_latido.ps1 -Quitar    la borra
#
#   Corre como el vigia del servicio: sin sesion iniciada (S4U: Windows no guarda la clave), sin privilegios, una
#   instancia a la vez, dos minutos de tope y sin reintentos (en 5 minutos viene otro). No despierta la PC: si la PC
#   duerme en horario, n8n avisa del silencio, que es lo que se quiere saber.
param([switch]$Quitar, [switch]$SinDestinos)

$nombre = 'Cierre semanal - latido'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Este script tiene que correr en una consola de PowerShell abierta como administrador." }

if ($Quitar) {
    if (Get-ScheduledTask -TaskName $nombre -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nombre -Confirm:$false
        "quitada: $nombre"
    } else {
        "no estaba: $nombre"
    }
    return
}

$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $aqui '.venv\Scripts\python.exe'
$pythonw = Join-Path $aqui '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw) -or -not (Test-Path $python)) {
    throw "no esta el entorno del cierre ($pythonw): arme el entorno (python -m venv cierre_semanal\.venv y pip install -r cierre_semanal\requirements.txt)"
}

Push-Location $aqui
try {
    # 1. Lo que le falta al latido en el .env, por su nombre (nunca el valor).
    $falta = & $python -c "import base as B; print(','.join(v for v, _ in B.CFG.faltantes('recepcion', 'salud')))"
    if ($LASTEXITCODE -ne 0) { throw "no se pudo leer la configuracion del cierre (el .env de la raiz)" }
    if ("$falta".Trim()) {
        throw "al latido le falta en el .env: $("$falta".Trim()). No se registra la tarea. Ver cierre_semanal\n8n\README.md, 'Importarlo'."
    }

    # 2. A quien avisa n8n (solo cuantos son; los chats no se muestran).
    $cuantos = & $python -c "import vigilante_salud as V; print(len(V.destinos()))"
    if ($LASTEXITCODE -ne 0) { throw "no se pudo leer a quien avisar (cierre_semanal\parametros\destinatarios.json)" }
    if ([int]"$cuantos".Trim() -eq 0 -and -not $SinDestinos) {
        throw "no hay a quien avisar: falta el Admin o la lista de fallas en cierre_semanal\parametros\destinatarios.json (copie destinatarios.ejemplo.json y ponga los chats). Con -SinDestinos se registra igual."
    }
    "a quien avisar: $("$cuantos".Trim()) destinos"

    # 3. Un latido de verdad: si n8n no lo recibe, la tarea tampoco podria.
    $prueba = & $python (Join-Path $aqui 'vigilante_salud.py')
    if ($LASTEXITCODE -ne 0) {
        throw "n8n no recibio el latido de prueba ($prueba). Revise que el flujo de salud este ACTIVO y que N8N_SALUD_TOKEN sea el mismo en n8n y en el .env. No se registra la tarea."
    }
    "latido de prueba: $prueba"
} finally {
    Pop-Location
}

$usuario = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$latido = '"' + (Join-Path $aqui 'vigilante_salud.py') + '"'
$cadaCinco = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
$alIniciar = New-ScheduledTaskTrigger -AtStartup
$alIniciar.Repetition = $cadaCinco
$desdeAhora = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$ajustesLatido = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$sinSesion = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $nombre -Force -Settings $ajustesLatido -Principal $sinSesion -Trigger @($alIniciar, $desdeAhora) `
    -Action (New-ScheduledTaskAction -Execute $pythonw -Argument $latido -WorkingDirectory $aqui) `
    -Description 'Cierre semanal: el latido a n8n (si el cierre corre y, cuando no esta en pausa, como esta el servicio de recepcion), cada 5 minutos, sin sesion iniciada' | Out-Null

Get-ScheduledTask -TaskName $nombre | ForEach-Object {
    $i = Get-ScheduledTaskInfo -TaskName $_.TaskName
    [PSCustomObject]@{ Tarea = $_.TaskName; Inicio = $_.Principal.LogonType; Nivel = $_.Principal.RunLevel; Recupera = $_.Settings.StartWhenAvailable; Proxima = $i.NextRunTime }
} | Format-Table -AutoSize
"El registro de cada latido queda en cierre_semanal\logs\latido_<dia>.log (un renglon cada 5 minutos, sin claves)."
