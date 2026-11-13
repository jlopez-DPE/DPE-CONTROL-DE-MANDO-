# servicio.ps1 - Ver, parar y arrancar el servicio de recepcion y el puente (10/11/2026). Sin consola de administrador.
#
#   Desde la carpeta turnos:
#     powershell -ExecutionPolicy Bypass -File servicio.ps1               el estado (lo mismo que "estado")
#     powershell -ExecutionPolicy Bypass -File servicio.ps1 parar         para los dos y deja la pausa: el vigia no los levanta
#     powershell -ExecutionPolicy Bypass -File servicio.ps1 arrancar      quita la pausa y pide a las tareas que corran ya
#
# Para que hace falta "parar": preparar_base.py exige el servicio detenido, y con el vigia matar el proceso no
# basta (vuelve en 5 minutos). "parar" deja turnos\datos\vigia.pausa, que el vigia respeta, y detiene los procesos
# de correr.py y puente.py (los de la tarea y los de una pestana abierta a mano). "arrancar" quita la pausa; si no
# tiene permiso para iniciar la tarea, la repeticion de 5 minutos la levanta igual.
param([ValidateSet('estado', 'parar', 'arrancar')][string]$Accion = 'estado')

$turnos = Split-Path -Parent $MyInvocation.MyCommand.Path
$pausa = Join-Path $turnos 'datos\vigia.pausa'
$logs = Join-Path $turnos 'datos\logs'
$tareas = 'Recepcion - servicio', 'Recepcion - puente'

function Procesos {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'turnos[\\/](correr|puente|vigia)\.py' }
}

function Mostrar-Estado {
    Write-Host ""
    if (Test-Path $pausa) { Write-Host "PAUSA: el vigia no arranca nada (" (Get-Content $pausa -Raw).Trim() ")" } else { Write-Host "Sin pausa: el vigia levanta lo que no corra." }
    Write-Host ""
    foreach ($n in $tareas) {
        $t = Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
        if (-not $t) { Write-Host ("  {0,-22} no registrada (turnos\programar_servicio.ps1, como administrador)" -f $n); continue }
        $i = Get-ScheduledTaskInfo -TaskName $n -ErrorAction SilentlyContinue
        Write-Host ("  {0,-22} {1,-9} ultima {2} (0x{3:X}) - proxima {4}" -f $n, $t.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    }
    Write-Host ""
    $ps = @(Procesos)
    if (-not $ps) { Write-Host "  Ningun proceso del servicio ni del puente." }
    foreach ($p in $ps) {
        $que = [regex]::Match($p.CommandLine, '(correr|puente|vigia)\.py.*$').Value
        Write-Host ("  PID {0,-6} sesion {1} - desde {2:dd/MM HH:mm} - {3}" -f $p.ProcessId, $p.SessionId, $p.CreationDate, $que)
    }
    $v = Join-Path $logs 'vigia.log'
    if (Test-Path $v) {
        Write-Host ""
        Write-Host "  vigia.log (lo ultimo):"
        Get-Content $v -Tail 4 | ForEach-Object { Write-Host "    $_" }
    }
    foreach ($prog in 'servicio', 'puente') {
        $ultimo = Get-ChildItem $logs -Filter "${prog}_*.log" -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
        if ($ultimo) {
            Write-Host ""
            Write-Host "  $($ultimo.Name) (lo ultimo):"
            Get-Content $ultimo.FullName -Tail 3 | ForEach-Object { Write-Host "    $_" }
        }
    }
}

if ($Accion -eq 'parar') {
    New-Item -ItemType Directory -Force (Split-Path $pausa) | Out-Null
    Set-Content -Path $pausa -Value ("parado por $env:USERNAME el {0:dd/MM/yyyy HH:mm}" -f (Get-Date)) -Encoding ASCII
    foreach ($n in $tareas) { try { Stop-ScheduledTask -TaskName $n -ErrorAction Stop } catch { } }
    $ps = @(Procesos)
    foreach ($p in $ps) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop } catch { if (Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue) { Write-Host "No se pudo parar el PID $($p.ProcessId): $($_.Exception.Message)" } } }
    $hasta = (Get-Date).AddSeconds(20)
    while ((@(Procesos).Count -gt 0) -and ((Get-Date) -lt $hasta)) { Start-Sleep -Milliseconds 500 }
    if (@(Procesos).Count -gt 0) { Write-Host "Todavia quedan procesos: mire el estado."; Mostrar-Estado; exit 1 }
    Write-Host "Parados el servicio y el puente, con la pausa puesta. Para volver: turnos\servicio.ps1 arrancar"
    exit 0
}

if ($Accion -eq 'arrancar') {
    if (Test-Path $pausa) { Remove-Item $pausa -Force }
    $registradas = 0
    foreach ($n in $tareas) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            $registradas++
            try { Start-ScheduledTask -TaskName $n -ErrorAction Stop; Write-Host "Pedido: $n" }
            catch { Write-Host "$n : sin permiso para iniciarla ahora; la repeticion la levanta en 5 minutos o menos." }
        }
    }
    if ($registradas -eq 0) {
        Write-Host "Las tareas no estan registradas (turnos\programar_servicio.ps1, como administrador). A mano, en dos pestanas:"
        Write-Host "  turnos\.venv\Scripts\python turnos\correr.py"
        Write-Host "  turnos\.venv\Scripts\python turnos\puente.py"
    }
    Start-Sleep -Seconds 3
    Mostrar-Estado
    exit 0
}

Mostrar-Estado
