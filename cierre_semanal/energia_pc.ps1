# energia_pc.ps1 - Que la PC no se duerma enchufada y que encender sea arrancar de verdad.
#
#   En una consola de PowerShell abierta COMO ADMINISTRADOR, desde esta carpeta
#   (se corre una vez, junto con programar_tareas.ps1):
#     powershell -ExecutionPolicy Bypass -File energia_pc.ps1                            aplica
#     powershell -ExecutionPolicy Bypass -File energia_pc.ps1 -DesactivarEsperaModerna   aplica y ademas apaga la espera moderna (pide reiniciar)
#     powershell -ExecutionPolicy Bypass -File energia_pc.ps1 -Revertir                  deja todo como estaba antes de la primera vez
#
# POR QUE (10/11/2026)
#
#   Los huecos del servicio y del cierre no eran solo la sesion cerrada. En el
#   registro del sistema cada hueco empieza igual: el usuario cierra sesion
#   (Winlogon 7002) y dos segundos despues Kernel-Power 42 "entrando en
#   suspension" con estado pedido 6 (apagar) y efectivo 5 (hibernar), motivo
#   "Application API". Es el "Apagar" del menu Inicio con el inicio rapido de
#   Windows: cierra la sesion e hiberna el nucleo. Al encender (Kernel-Boot 27,
#   tipo 0x1) no es un arranque nuevo, asi que una tarea "al iniciar el
#   sistema" no se dispara. Ademas, enchufada, la PC se duerme a la hora sin
#   uso (STANDBYIDLE AC = 3600 s) y entra en espera moderna, donde Windows
#   congela los programas de escritorio como el servicio.
#
# QUE HACE
#
#   Solo con la PC enchufada (con bateria no cambia nada):
#     - no se suspende ni hiberna por tiempo sin uso;
#     - cerrar la tapa no hace nada (ni suspende ni apaga).
#   En las dos:
#     - apaga el inicio rapido (HiberbootEnabled = 0): "Apagar" apaga de
#       verdad y "encender" es un arranque nuevo, en el que la tarea del
#       servicio "al iniciar el sistema" si corre. El arranque tarda unos
#       segundos mas.
#     - deja permitidos los temporizadores de activacion (las tareas del
#       cierre despiertan la PC).
#   Con -DesactivarEsperaModerna, ademas, PlatformAoAcOverride = 0 (necesita
#   reiniciar). OJO: esta PC es una laptop que viaja todos los dias. Esta
#   maquina no tiene el modo S3 en su lista: sin la espera moderna puede
#   quedarse sin "suspender", y una laptop que antes se dormia al cerrar la
#   tapa con bateria podria quedarse encendida en el bulto. Por eso, con esta
#   opcion la tapa con bateria pasa a "hibernar". Se deshace con -Revertir.
#
#   Lo de antes queda en cierre_semanal\logs\energia_antes.json (la primera
#   vez; no se pisa) y cada corrida escribe cierre_semanal\logs\energia_<fecha>.txt.
#
#   El monitor se sigue apagando a la hora sin uso: eso no detiene programas.
#   Para comprobar despues de un dia enchufada y con la tapa abierta: no debe
#   haber eventos 506 ("entrando en el modo de espera moderno") ni 42.
param([switch]$DesactivarEsperaModerna, [switch]$Revertir)

$ErrorActionPreference = 'Stop'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Este script tiene que correr en una consola de PowerShell abierta como administrador." }

$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $aqui 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$antesArchivo = Join-Path $logs 'energia_antes.json'
$registro = Join-Path $logs ('energia_{0:yyyyMMdd_HHmmss}.txt' -f (Get-Date))
Start-Transcript -Path $registro | Out-Null

$PWR = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power'
$SM = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
$SUB_SLEEP = '238c9fa8-0aad-41ed-83f4-97be242c8f20'
$SUB_BUTTONS = '4f971e89-eebd-4455-a8de-9e59040e7347'
$STANDBY = '29f6c1db-86da-48c5-9fdb-f2b67b1f44da'
$HIBERNATE = '9d7815a6-7ee4-497e-8888-515a05f02364'
$RTCWAKE = 'bd3b718a-0680-4d9d-8ab2-e1d2b4ac806d'
$LID = '5ca83367-6e45-459f-a27b-476b1d01c936'

function Esquema { ((powercfg /getactivescheme) -replace '.*:\s*([0-9a-fA-F-]{36}).*', '$1').Trim() }

function Indice($sub, $set, $cual) {
    # El indice guardado en el registro del plan activo; $null si nunca se cambio (vale el de fabrica).
    $ruta = "$PWR\User\PowerSchemes\$(Esquema)\$sub\$set"
    $v = Get-ItemProperty -Path $ruta -Name "${cual}SettingIndex" -ErrorAction SilentlyContinue
    if ($v) { return [int]$v."${cual}SettingIndex" }
    $o = powercfg /q (Esquema) $sub $set 2>$null | Out-String
    $m = [regex]::Matches($o, '0x([0-9a-fA-F]{8})\s*(\r?\n|$)')
    if ($m.Count -ge 2) {
        $i = if ($cual -eq 'AC') { $m.Count - 2 } else { $m.Count - 1 }
        return [Convert]::ToInt32($m[$i].Groups[1].Value, 16)
    }
    return $null
}

function Valor($ruta, $nombre) {
    $v = Get-ItemProperty -Path $ruta -Name $nombre -ErrorAction SilentlyContinue
    if ($v) { return [int]$v.$nombre } else { return $null }
}

function Estado {
    [ordered]@{
        esquema              = Esquema
        suspender_ac_seg     = Indice $SUB_SLEEP $STANDBY 'AC'
        hibernar_ac_seg      = Indice $SUB_SLEEP $HIBERNATE 'AC'
        temporizadores_ac    = Indice $SUB_SLEEP $RTCWAKE 'AC'
        temporizadores_dc    = Indice $SUB_SLEEP $RTCWAKE 'DC'
        tapa_ac              = Indice $SUB_BUTTONS $LID 'AC'
        tapa_dc              = Indice $SUB_BUTTONS $LID 'DC'
        HiberbootEnabled     = Valor $SM 'HiberbootEnabled'
        PlatformAoAcOverride = Valor $PWR 'PlatformAoAcOverride'
    }
}

function Mostrar($titulo, $e) {
    Write-Host ""
    Write-Host $titulo
    $e.GetEnumerator() | ForEach-Object { Write-Host ("  {0,-22} {1}" -f $_.Key, $(if ($null -eq $_.Value) { '(de fabrica)' } else { $_.Value })) }
}

function Poner($sub, $set, $cual, $valor) {
    $verbo = if ($cual -eq 'AC') { '/setacvalueindex' } else { '/setdcvalueindex' }
    & powercfg $verbo SCHEME_CURRENT $sub $set $valor
    if ($LASTEXITCODE -ne 0) { Write-Warning "powercfg $verbo $set $valor devolvio $LASTEXITCODE" }
}

$ahora = Estado
Mostrar "Antes:" $ahora

if ($Revertir) {
    if (-not (Test-Path $antesArchivo)) { throw "No hay ${antesArchivo}: no se aplico nunca, no hay nada que revertir." }
    $a = Get-Content $antesArchivo -Raw | ConvertFrom-Json
    if ($null -ne $a.suspender_ac_seg) { Poner $SUB_SLEEP $STANDBY 'AC' $a.suspender_ac_seg }
    if ($null -ne $a.hibernar_ac_seg) { Poner $SUB_SLEEP $HIBERNATE 'AC' $a.hibernar_ac_seg }
    if ($null -ne $a.temporizadores_ac) { Poner $SUB_SLEEP $RTCWAKE 'AC' $a.temporizadores_ac }
    if ($null -ne $a.temporizadores_dc) { Poner $SUB_SLEEP $RTCWAKE 'DC' $a.temporizadores_dc }
    Poner $SUB_BUTTONS $LID 'AC' $(if ($null -ne $a.tapa_ac) { $a.tapa_ac } else { 1 })
    Poner $SUB_BUTTONS $LID 'DC' $(if ($null -ne $a.tapa_dc) { $a.tapa_dc } else { 1 })
    & powercfg /setactive SCHEME_CURRENT
    if ($null -ne $a.HiberbootEnabled) { Set-ItemProperty -Path $SM -Name HiberbootEnabled -Value $a.HiberbootEnabled -Type DWord }
    if ($null -eq $a.PlatformAoAcOverride) { Remove-ItemProperty -Path $PWR -Name PlatformAoAcOverride -ErrorAction SilentlyContinue }
    else { Set-ItemProperty -Path $PWR -Name PlatformAoAcOverride -Value $a.PlatformAoAcOverride -Type DWord }
    Mostrar "Despues (revertido):" (Estado)
    Write-Host ""
    Write-Host "Revertido. Si se habia apagado la espera moderna, reinicie la PC para que vuelva."
    Stop-Transcript | Out-Null
    exit 0
}

if (-not (Test-Path $antesArchivo)) {
    $ahora | ConvertTo-Json | Set-Content -Path $antesArchivo -Encoding ASCII
    Write-Host ""
    Write-Host "Lo de antes quedo en $antesArchivo (para -Revertir)."
}

# Enchufada: ni suspender ni hibernar por tiempo; la tapa no hace nada.
Poner $SUB_SLEEP $STANDBY 'AC' 0
Poner $SUB_SLEEP $HIBERNATE 'AC' 0
Poner $SUB_BUTTONS $LID 'AC' 0
# Los temporizadores de activacion, permitidos (las tareas del cierre despiertan la PC).
Poner $SUB_SLEEP $RTCWAKE 'AC' 1
Poner $SUB_SLEEP $RTCWAKE 'DC' 1
& powercfg /setactive SCHEME_CURRENT

# "Apagar" apaga de verdad; encender es un arranque nuevo.
Set-ItemProperty -Path $SM -Name HiberbootEnabled -Value 0 -Type DWord

$reiniciar = $false
if ($DesactivarEsperaModerna) {
    Set-ItemProperty -Path $PWR -Name PlatformAoAcOverride -Value 0 -Type DWord
    # Sin espera moderna puede no haber "suspender": con bateria, la tapa hiberna en vez de quedar encendida en el bulto.
    Poner $SUB_BUTTONS $LID 'DC' 2
    & powercfg /setactive SCHEME_CURRENT
    $reiniciar = $true
}

Mostrar "Despues:" (Estado)
Write-Host ""
Write-Host "Estados de suspension que ve Windows ahora:"
powercfg /a | Select-Object -First 8 | ForEach-Object { Write-Host "  $_" }
Write-Host ""
if ($reiniciar) { Write-Host "Falta reiniciar la PC para que se apague la espera moderna." }
Write-Host "Listo. Registro: $registro"
Stop-Transcript | Out-Null
