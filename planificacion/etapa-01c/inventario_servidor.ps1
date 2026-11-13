#Requires -Version 5.1
<#
.SYNOPSIS
  Inventario de SOLO LECTURA del servidor de la empresa (Etapa 1c).

.DESCRIPTION
  Lee el sistema, la red, HTTPS, n8n, SQL Server, Python/Node, tareas programadas, servicios
  y firewall, y deja inventario_<fecha>.txt en el Escritorio del usuario que lo corre.

  - No instala nada, no cambia configuracion, no reinicia nada.
  - No escribe nada fuera del archivo de salida.
  - No muestra contrasenas, claves ni cadenas de conexion: solo nombres. Las variables de
    entorno salen solo por su nombre. Todo lo escrito pasa por un filtro que tapa lo que
    parezca una clave.
  - Corre como usuario normal. Lo que exija administrador se intenta y, si falla, se anota
    "[sin permiso]".
  - Red: una sola consulta a un servicio de IP publica (api.ipify.org) y una a la direccion
    de metadatos de nube (169.254.169.254 / metadata.google.internal), que solo responde
    dentro de Azure, AWS o Google Cloud. Nada mas sale del equipo.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\inventario_servidor.ps1

.PARAMETER Salida
  Ruta del archivo de salida. Por omision, inventario_<fecha>.txt en el Escritorio.
#>
[CmdletBinding()]
param(
  [string]$Salida = ''
)

$ErrorActionPreference = 'Stop'
$inicio = Get-Date
$fecha = $inicio.ToString('yyyyMMdd_HHmm')
if (-not $Salida) {
  $Salida = Join-Path ([Environment]::GetFolderPath('Desktop')) ('inventario_' + $fecha + '.txt')
}

# Solo para este proceso: permite TLS 1.2 en la consulta de la IP publica en Windows viejos.
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch { }

# ----------------------------------------------------------------------------------------------
# Ayudas
# ----------------------------------------------------------------------------------------------
$script:Lineas = [System.Collections.Generic.List[string]]::new()
$script:SinPermiso = [System.Collections.Generic.List[string]]::new()
$script:Fallos = [System.Collections.Generic.List[string]]::new()
$script:Resumen = [System.Collections.Generic.List[string]]::new()
$script:PuertosNode = @()
$script:Escucha = @()

function Limpiar {
  # Tapa lo que parezca una clave, un token o una cadena de conexion. Los nombres se quedan.
  param([string]$Texto)
  if (-not $Texto) { return $Texto }
  $t = $Texto
  $t = [regex]::Replace($t, '(?i)\b(server|data source|address|addr|network address)\s*=\s*[^;]+;[^\r\n]*?(password|pwd|user id|uid|integrated security|trusted_connection)\s*=[^\r\n]*', '[cadena de conexion omitida]')
  $t = [regex]::Replace($t, '(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|clave|contrasen[a]?|encryption[_-]?key|private[_-]?key|credential|auth)\s*[=:]\s*["'']?[^;\s"'']+', '$1=***')
  $t = [regex]::Replace($t, '(?i)(--?(password|passwd|pwd|secret|token|key)[= ])\S+', '$1***')
  $t = [regex]::Replace($t, '(?i)(bearer\s+)[A-Za-z0-9\-\._~\+\/]+=*', '$1***')
  $t = [regex]::Replace($t, '(?i)([a-z][a-z0-9+\-.]*://)([^/\s:@]+):([^@\s/]+)@', '$1$2:***@')
  $t = [regex]::Replace($t, 'eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]*', '[jwt omitido]')
  return $t
}

function Linea {
  param([string]$Texto = '')
  $script:Lineas.Add((Limpiar $Texto))
}

function Volcar {
  if ($script:Lineas.Count -gt 0) {
    $script:Lineas | Out-File -FilePath $Salida -Append -Encoding UTF8
    $script:Lineas.Clear()
  }
}

function Seccion {
  param([string]$Titulo)
  Volcar
  Linea ''
  Linea ('==== ' + $Titulo + ' ' + ('=' * [Math]::Max(3, 78 - $Titulo.Length)))
  Write-Host ('  ' + $Titulo)
}

function Lineas {
  # Vuelca un objeto formateado (tabla o lista) como lineas de texto, con sangria.
  param($Objeto, [int]$Ancho = 230)
  if ($null -eq $Objeto) { Linea '  (nada)'; return }
  $txt = ($Objeto | Out-String -Width $Ancho) -split "`r?`n" | Where-Object { $_.Trim() -ne '' }
  if (-not $txt) { Linea '  (nada)'; return }
  foreach ($l in $txt) { Linea ('  ' + $l.TrimEnd()) }
}

function Tabla {
  param($Objeto, [string[]]$Columnas, [int]$Ancho = 230)
  $lista = @($Objeto)
  if ($lista.Count -eq 0) { Linea '  (nada)'; return }
  if ($Columnas) { Lineas ($lista | Format-Table -Property $Columnas -AutoSize -Wrap) $Ancho }
  else { Lineas ($lista | Format-Table -AutoSize -Wrap) $Ancho }
}

function Intentar {
  # Corre un bloque; si falla por permisos lo anota como [sin permiso], si no como [no se pudo].
  param([string]$Que, [scriptblock]$Bloque)
  try { & $Bloque }
  catch {
    $m = ('' + $_.Exception.Message) -replace '\s+', ' '
    if ($m -match 'denegad|denied|autoriz|permis|privileg|0x80070005|UnauthorizedAccess|elevad|elevat|administrador|administrator|Login failed|Error de inicio de sesi') {
      Linea ('  [sin permiso] ' + $Que + ' - ' + $m)
      $script:SinPermiso.Add($Que)
    } else {
      Linea ('  [no se pudo] ' + $Que + ' - ' + $m)
      $script:Fallos.Add($Que)
    }
  }
}

function GB { param($Bytes) if ($null -eq $Bytes) { return '' } return [math]::Round([double]$Bytes / 1GB, 1) }

function NombresEnv {
  # Devuelve solo los NOMBRES de variable de un archivo .env / compose (nunca los valores).
  param([string]$Ruta)
  $nombres = @()
  foreach ($l in (Get-Content -LiteralPath $Ruta -ErrorAction Stop)) {
    $s = $l.Trim()
    if ($s -match '^(export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*[=:]') { $nombres += $matches[2] }
    elseif ($s -match '^-\s*([A-Za-z_][A-Za-z0-9_]*)\s*[=:]') { $nombres += $matches[1] }
  }
  return ($nombres | Select-Object -Unique)
}

function Existe { param([string]$Ruta) try { return (Test-Path -LiteralPath $Ruta -ErrorAction Stop) } catch { return $false } }

# ----------------------------------------------------------------------------------------------
# Encabezado
# ----------------------------------------------------------------------------------------------
$yo = [Security.Principal.WindowsIdentity]::GetCurrent()
$esAdmin = ([Security.Principal.WindowsPrincipal]$yo).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

'' | Out-File -FilePath $Salida -Encoding UTF8
Linea ('INVENTARIO DE SOLO LECTURA - ' + $env:COMPUTERNAME + ' - ' + $inicio.ToString('yyyy-MM-dd HH:mm:ss'))
Linea ('Script: inventario_servidor.ps1 (Etapa 1c). No instala, no cambia, no reinicia; solo nombres, sin claves.')
Linea ('Usuario que lo corre: ' + $yo.Name + '   Administrador: ' + $(if ($esAdmin) { 'si' } else { 'no (lo que exija administrador sale como [sin permiso])' }))
Linea ('PowerShell: ' + $PSVersionTable.PSVersion + '   Archivo: ' + $Salida)
Write-Host ('Inventario de solo lectura -> ' + $Salida)

# ----------------------------------------------------------------------------------------------
Seccion '1. SISTEMA'
# ----------------------------------------------------------------------------------------------
$os = $null; $cs = $null
Intentar 'sistema operativo' {
  $script:os = Get-CimInstance Win32_OperatingSystem
  $script:cs = Get-CimInstance Win32_ComputerSystem
  $os = $script:os; $cs = $script:cs
  Linea ('  Windows: ' + $os.Caption + ' - version ' + $os.Version + ' (compilacion ' + $os.BuildNumber + ', ' + $os.OSArchitecture + ')')
  $tipo = switch ([int]$os.ProductType) { 1 { 'estacion de trabajo' } 2 { 'controlador de dominio' } 3 { 'servidor' } default { 'desconocido' } }
  Linea ('  Tipo: ' + $tipo + '   SKU: ' + $os.OperatingSystemSKU + '   Idioma: ' + $os.OSLanguage + ' / ' + (Get-Culture).Name)
  Linea ('  Equipo: ' + $cs.Name + '   Dominio o grupo de trabajo: ' + $cs.Domain + ' (unido a dominio: ' + $cs.PartOfDomain + ')   Rol: ' + $cs.DomainRole)
  $horas = [int]((Get-Date) - $os.LastBootUpTime).TotalHours
  Linea ('  Instalado: ' + $os.InstallDate + '   Ultimo arranque: ' + $os.LastBootUpTime + ' (hace ' + $horas + ' h)')
  Linea ('  Memoria: total ' + (GB $cs.TotalPhysicalMemory) + ' GB, libre ' + [math]::Round($os.FreePhysicalMemory / 1MB, 1) + ' GB')
  $script:Resumen.Add('Windows: ' + $os.Caption + ' ' + $os.Version + ' en ' + $cs.Name + ' (' + $cs.Domain + ')')
}
Intentar 'CPU' {
  Tabla (Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed)
}
Intentar 'discos' {
  $discos = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID, VolumeName, FileSystem,
    @{n = 'TotalGB'; e = { GB $_.Size } }, @{n = 'LibreGB'; e = { GB $_.FreeSpace } },
    @{n = 'LibrePct'; e = { if ($_.Size) { [math]::Round(100 * $_.FreeSpace / $_.Size, 0) } } }
  Tabla $discos
  $script:Discos = $discos
}
Intentar 'zona horaria' {
  $tz = Get-TimeZone
  Linea ('  Zona horaria: ' + $tz.Id + ' (' + $tz.DisplayName + ')   Hora local: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '   UTC: ' + (Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm'))
  $script:Resumen.Add('Zona horaria: ' + $tz.Id)
}
Intentar 'actualizaciones instaladas' {
  $hf = @(Get-HotFix | Sort-Object InstalledOn -Descending)
  $ult = $hf | Where-Object { $_.InstalledOn } | Select-Object -First 1
  if ($ult) { Linea ('  Ultima actualizacion instalada: ' + $ult.HotFixID + ' (' + $ult.Description + ') el ' + $ult.InstalledOn.ToString('yyyy-MM-dd')) }
  Linea ('  Total de actualizaciones registradas: ' + $hf.Count + '. Las 5 mas recientes:')
  Tabla ($hf | Select-Object -First 5 HotFixID, Description, InstalledOn)
}
Intentar 'Windows Update (ultimo resultado)' {
  $k = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\Results'
  if (Existe ($k + '\Install')) { Linea ('  Ultima instalacion correcta segun Windows Update: ' + (Get-ItemProperty ($k + '\Install')).LastSuccessTime) }
  if (Existe ($k + '\Detect')) { Linea ('  Ultima busqueda de actualizaciones: ' + (Get-ItemProperty ($k + '\Detect')).LastSuccessTime) }
  if (Existe 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') { Linea '  Hay un reinicio pendiente de Windows Update.' }
}
Intentar 'usuarios con perfil en el equipo (solo nombres)' {
  Tabla (Get-ChildItem 'C:\Users' -Directory -ErrorAction Stop | Select-Object Name, LastWriteTime)
}

# ----------------------------------------------------------------------------------------------
Seccion '2. INDICIOS DE NUBE O VIRTUALIZACION'
# ----------------------------------------------------------------------------------------------
Intentar 'fabricante y modelo' {
  $bios = Get-CimInstance Win32_BIOS
  $prod = Get-CimInstance Win32_ComputerSystemProduct
  Linea ('  Fabricante: ' + $cs.Manufacturer + '   Modelo: ' + $cs.Model + '   Hipervisor presente: ' + $cs.HypervisorPresent)
  Linea ('  BIOS: ' + $bios.Manufacturer + ' ' + $bios.SMBIOSBIOSVersion + ' (' + $bios.ReleaseDate + ')   Numero de serie: ' + $bios.SerialNumber)
  Linea ('  Producto: ' + $prod.Vendor + ' / ' + $prod.Name + ' / ' + $prod.Version)
  $huella = ($cs.Manufacturer + ' ' + $cs.Model + ' ' + $bios.Manufacturer + ' ' + $bios.SerialNumber + ' ' + $prod.Vendor + ' ' + $prod.Name)
  $lectura = 'equipo fisico o hipervisor no reconocido'
  if ($huella -match 'Microsoft Corporation.*Virtual Machine') { $lectura = 'maquina virtual Hyper-V: Azure usa este mismo modelo (ver agente y metadatos de Azure mas abajo); tambien puede ser un Hyper-V propio' }
  elseif ($huella -match 'Amazon|EC2|Xen|HVM domU|ec2') { $lectura = 'maquina virtual de AWS (EC2)' }
  elseif ($huella -match 'Google') { $lectura = 'maquina virtual de Google Cloud' }
  elseif ($huella -match 'VMware') { $lectura = 'maquina virtual VMware (nube privada propia o proveedor con vSphere)' }
  elseif ($huella -match 'QEMU|KVM|Red Hat|OpenStack|Bochs|DigitalOcean|Vultr|Hetzner|Linode|Proxmox|Nutanix') { $lectura = 'maquina virtual KVM/QEMU (proveedores como DigitalOcean, Vultr, Hetzner, OVH, Linode, Proxmox propio)' }
  elseif ($huella -match 'innotek|VirtualBox') { $lectura = 'maquina virtual VirtualBox' }
  elseif ($huella -match 'Parallels') { $lectura = 'maquina virtual Parallels' }
  elseif ($huella -match 'Dell|HP|Hewlett|Lenovo|Supermicro|ASUS|Gigabyte|MSI|Intel|Fujitsu|Cisco|IBM') { $lectura = 'equipo fisico (' + $cs.Manufacturer + ')' }
  Linea ('  Lectura: ' + $lectura)
  $script:Resumen.Add('Equipo: ' + $lectura)
}
Intentar 'agentes y carpetas de proveedores de nube' {
  $agentes = 'WindowsAzureGuestAgent', 'RdAgent', 'WindowsAzureTelemetryService', 'WindowsAzureNetAgentSvc', 'AzureNetworkWatcherAgent',
             'AmazonSSMAgent', 'AWSLiteAgent', 'Ec2Config', 'AmazonCloudWatchAgent', 'GCEAgent', 'google_osconfig_agent', 'GoogleVssAgent',
             'VMTools', 'VGAuthService', 'vmicheartbeat', 'vmickvpexchange', 'QEMU-GA', 'QEMU Guest Agent', 'cloudbase-init', 'DOAgent', 'xenagent', 'XenSvc'
  $todos = @(Get-Service -ErrorAction SilentlyContinue | Where-Object { $agentes -contains $_.Name -or $_.DisplayName -match 'Azure|Amazon|AWS|Google Compute|VMware Tools|Hyper-V|QEMU|Cloudbase|XenServer' })
  # Los servicios de integracion de Hyper-V (vmic*) existen en todo Windows; solo cuentan si estan corriendo.
  $hay = @($todos | Where-Object { $_.Status -eq 'Running' })
  if ($hay.Count) { Tabla ($hay | Select-Object Name, DisplayName, Status, StartType) }
  else { Linea ('  Servicios de agentes de nube o de integracion de hipervisor corriendo: ninguno (' + $todos.Count + ' conocidos pero detenidos).') }
  $carpetas = 'C:\WindowsAzure', 'C:\Packages\Plugins', 'C:\ProgramData\Amazon', 'C:\Program Files\Amazon', 'C:\Program Files\Google\Compute Engine',
              'C:\Program Files\VMware\VMware Tools', 'C:\Program Files\Cloudbase Solutions', 'C:\Program Files\Qemu-ga', 'C:\Program Files\Citrix\XenTools'
  $vistas = @($carpetas | Where-Object { Existe $_ })
  Linea ('  Carpetas de proveedores de nube presentes: ' + $(if ($vistas.Count) { $vistas -join '; ' } else { 'ninguna' }))
}
Intentar 'metadatos de nube (169.254.169.254, solo responde dentro de una nube)' {
  $nube = $null
  try {
    $az = Invoke-RestMethod -Uri 'http://169.254.169.254/metadata/instance/compute?api-version=2021-02-01' -Headers @{ Metadata = 'true' } -TimeoutSec 3 -UseBasicParsing
    if ($az) {
      $nube = 'Azure'
      Linea ('  Azure responde: region ' + $az.location + ', tamano ' + $az.vmSize + ', nombre ' + $az.name + ', grupo de recursos ' + $az.resourceGroupName + ', imagen ' + $az.publisher + '/' + $az.offer + '/' + $az.sku + ', entorno ' + $az.azEnvironment)
    }
  } catch { Linea '  Azure: no responde.' }
  if (-not $nube) {
    try {
      $tipo = Invoke-RestMethod -Uri 'http://169.254.169.254/latest/meta-data/instance-type' -TimeoutSec 3 -UseBasicParsing
      $zona = Invoke-RestMethod -Uri 'http://169.254.169.254/latest/meta-data/placement/availability-zone' -TimeoutSec 3 -UseBasicParsing
      $nube = 'AWS'
      Linea ('  AWS responde (IMDSv1): tipo ' + $tipo + ', zona ' + $zona)
    } catch { Linea '  AWS: no responde (o IMDSv2 obligatorio; el agente SSM y el BIOS lo dirian).' }
  }
  if (-not $nube) {
    try {
      $gcp = Invoke-RestMethod -Uri 'http://metadata.google.internal/computeMetadata/v1/instance/machine-type' -Headers @{ 'Metadata-Flavor' = 'Google' } -TimeoutSec 3 -UseBasicParsing
      $nube = 'Google Cloud'
      Linea ('  Google Cloud responde: ' + $gcp)
    } catch { Linea '  Google Cloud: no responde.' }
  }
  if ($nube) { $script:Resumen.Add('Nube confirmada por metadatos: ' + $nube) } else { $script:Resumen.Add('Metadatos de nube: ninguno responde (no es Azure/AWS/GCP, o el acceso a metadatos esta cerrado)') }
}

# ----------------------------------------------------------------------------------------------
Seccion '3. RED'
# ----------------------------------------------------------------------------------------------
$ipsLocales = @()
Intentar 'adaptadores' {
  Tabla (Get-NetAdapter -ErrorAction Stop | Select-Object Name, InterfaceDescription, Status, LinkSpeed, MacAddress)
}
Intentar 'direcciones IPv4' {
  $ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' })
  $script:ipsLocales = @($ips | ForEach-Object { $_.IPAddress })
  Tabla ($ips | Select-Object InterfaceAlias, IPAddress, PrefixLength, PrefixOrigin, SuffixOrigin)
  $script:Resumen.Add('IP privadas: ' + ($script:ipsLocales -join ', '))
}
Intentar 'puerta de enlace' {
  Tabla (Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop | Select-Object InterfaceAlias, NextHop, RouteMetric, InterfaceMetric)
}
Intentar 'DNS' {
  Tabla (Get-DnsClientServerAddress -AddressFamily IPv4 -ErrorAction Stop | Where-Object { $_.ServerAddresses } | Select-Object InterfaceAlias, @{n = 'Servidores DNS'; e = { $_.ServerAddresses -join ', ' } })
  $suf = (Get-DnsClientGlobalSetting -ErrorAction SilentlyContinue).SuffixSearchList
  if ($suf) { Linea ('  Sufijos DNS: ' + ($suf -join ', ')) }
}
Intentar 'IP publica (una consulta a api.ipify.org)' {
  $pub = (Invoke-RestMethod -Uri 'https://api.ipify.org?format=json' -TimeoutSec 10 -UseBasicParsing).ip
  if ($script:ipsLocales -contains $pub) {
    Linea ('  IP publica: ' + $pub + '  -> esta configurada en el propio equipo: sin NAT (tipico de nube con IP publica directa o de un servidor con IP fija).')
    $script:Resumen.Add('IP publica ' + $pub + ' en el propio equipo (sin NAT)')
  } else {
    Linea ('  IP publica: ' + $pub + '  -> no esta en el equipo: el servidor esta detras de un router/NAT (oficina) o de un balanceador/IP publica de nube.')
    $script:Resumen.Add('IP publica ' + $pub + ', distinta de las privadas: detras de NAT o balanceador')
  }
}
Intentar 'puertos TCP a la escucha, con su proceso y servicio' {
  $procs = @{}
  Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $procs[[int]$_.Id] = $_.ProcessName }
  $svc = @{}
  Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | Where-Object { $_.ProcessId -gt 0 } | ForEach-Object {
    $pid_ = [int]$_.ProcessId
    if ($svc.ContainsKey($pid_)) { $svc[$pid_] = $svc[$pid_] + ',' + $_.Name } else { $svc[$pid_] = $_.Name }
  }
  $esc = Get-NetTCPConnection -State Listen -ErrorAction Stop | Sort-Object LocalPort, LocalAddress | Select-Object LocalAddress, LocalPort, OwningProcess,
    @{n = 'Proceso'; e = { $procs[[int]$_.OwningProcess] } }, @{n = 'Servicio'; e = { $svc[[int]$_.OwningProcess] } }
  $script:Escucha = @($esc)
  Tabla $esc
  $script:PuertosNode = @($esc | Where-Object { $_.Proceso -match '^(node|n8n)$' } | ForEach-Object { $_.LocalPort } | Select-Object -Unique)
}
Intentar 'puertos UDP de interes (1434 = SQL Browser, 53, 123, 161, 500/4500 VPN)' {
  $procs = @{}
  Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $procs[[int]$_.Id] = $_.ProcessName }
  $udp = Get-NetUDPEndpoint -ErrorAction Stop | Where-Object { $_.LocalPort -in 53, 67, 123, 137, 161, 500, 1434, 4500, 3391, 51820 } | Sort-Object LocalPort |
    Select-Object LocalAddress, LocalPort, OwningProcess, @{n = 'Proceso'; e = { $procs[[int]$_.OwningProcess] } }
  Tabla $udp
}

# ----------------------------------------------------------------------------------------------
Seccion '4. HTTPS: QUIEN PUBLICA, CERTIFICADOS Y TUNELES'
# ----------------------------------------------------------------------------------------------
Intentar 'que escucha en 80, 443 y puertos web habituales' {
  $web = @($script:Escucha | Where-Object { $_.LocalPort -in 80, 443, 8080, 8443, 5678, 3000, 5000, 8000, 8008, 5985, 5986, 1880, 3389 })
  if ($web.Count) { Tabla $web } else { Linea '  Nada escucha en 80/443/8080/8443/5678 (o no se pudo leer la tabla de puertos).' }
  $p80 = @($script:Escucha | Where-Object { $_.LocalPort -eq 80 } | ForEach-Object { $_.Proceso } | Select-Object -Unique) -join ','
  $p443 = @($script:Escucha | Where-Object { $_.LocalPort -eq 443 } | ForEach-Object { $_.Proceso } | Select-Object -Unique) -join ','
  $script:Resumen.Add('Puerto 80: ' + $(if ($p80) { $p80 } else { 'nadie' }) + '   Puerto 443: ' + $(if ($p443) { $p443 } else { 'nadie' }) + '   Puertos de node: ' + $(if ($script:PuertosNode) { $script:PuertosNode -join ',' } else { 'ninguno' }))
}
Intentar 'IIS' {
  $iis = @(Get-Service W3SVC, WAS, IISADMIN, WMSVC -ErrorAction SilentlyContinue)
  if ($iis.Count) {
    Tabla ($iis | Select-Object Name, DisplayName, Status, StartType)
    Linea ('  Carpeta C:\inetpub: ' + (Existe 'C:\inetpub') + '   ARR (proxy inverso de IIS): ' + (Existe (Join-Path $env:ProgramFiles 'IIS\Application Request Routing')) + '   URL Rewrite: ' + (Existe (Join-Path $env:SystemRoot 'System32\inetsrv\rewrite.dll')))
    $script:Resumen.Add('IIS instalado: servicio W3SVC ' + (($iis | Where-Object Name -eq 'W3SVC').Status))
  } else {
    Linea ('  IIS: no esta instalado como servicio (W3SVC ausente). Carpeta C:\inetpub: ' + (Existe 'C:\inetpub'))
  }
}
Intentar 'sitios de IIS (WebAdministration; suele exigir administrador)' {
  if (Get-Service W3SVC -ErrorAction SilentlyContinue) {
    Import-Module WebAdministration -ErrorAction Stop
    $sitios = @(Get-Website -ErrorAction Stop)
    Tabla ($sitios | Select-Object Name, State, PhysicalPath, @{n = 'Enlaces'; e = { ($_.bindings.Collection | ForEach-Object { $_.protocol + ' ' + $_.bindingInformation + $(if ($_.sslFlags) { ' sni' }) }) -join ' | ' } })
  } else { Linea '  (sin IIS)' }
}
Intentar 'enlaces SSL de http.sys (netsh http show sslcert, solo lectura)' {
  $txt = & netsh http show sslcert 2>&1
  # Cada enlace son varias lineas; se resume por certificado: hash -> puertos.
  $porHash = @{}
  $enlace = $null
  foreach ($l in $txt) {
    if ($l -match '^\s*(IP:puerto|IP:port|Hostname:port|Nombre de host:puerto)\s*:\s*(\S+)') { $enlace = $matches[2]; continue }
    if ($enlace -and $l -match '^\s*(Hash del certificado|Certificate Hash)\s*:\s*([0-9a-fA-F]+)') {
      $h = $matches[2].ToLower()
      if (-not $porHash.ContainsKey($h)) { $porHash[$h] = [System.Collections.Generic.List[string]]::new() }
      $porHash[$h].Add($enlace)
      $enlace = $null
    }
  }
  if ($porHash.Count -eq 0) { Linea '  Sin enlaces SSL en http.sys (IIS/HTTP.sys no sirve HTTPS directamente).' }
  else {
    foreach ($h in $porHash.Keys) {
      $lista = @($porHash[$h])
      $muestra = if ($lista.Count -gt 12) { ($lista[0..11] -join ', ') + ' ... (' + $lista.Count + ' enlaces en total)' } else { $lista -join ', ' }
      Linea ('  Certificado (huella) ' + $h + ' -> ' + $muestra)
    }
    Linea '  (La huella se busca en la tabla de certificados de mas abajo. Cien enlaces 0.0.0.0:443xx con la misma huella son los de IIS Express/Visual Studio, no un sitio publicado.)'
  }
}
Intentar 'reservas de URL de http.sys (netsh http show urlacl, solo lectura)' {
  $txt = & netsh http show urlacl 2>&1
  $todas = @($txt | Where-Object { $_ -match 'URL reservada|Reserved URL' } | ForEach-Object { ($_ -split ':', 2)[1].Trim() })
  $estandar = ':5985/|:5986/|:47001/|/Temporary_Listen|:2869/|:10243/|:10245/|:10246/|:10247/|:5357/|:5358/|:3392/rdp|:80/0131|:80/116|:80/Microsoft|:80/UIR|wsman|/sra_\{|/C574AC30-|WMPNSSv4|MDEServer|:80/apps/|/PowerShell/|:8530/|:8531/'
  $urls = @($todas | Where-Object { $_ -notmatch $estandar })
  Linea ('  Reservas de URL: ' + $todas.Count + ' en total; fuera de las estandar de Windows: ' + $urls.Count)
  if ($urls.Count) { foreach ($u in ($urls | Select-Object -First 40)) { Linea ('  ' + $u) } }
}
Intentar 'otros servidores web, proxys y tuneles (procesos)' {
  $patron = '^(nginx|caddy|httpd|apache|traefik|haproxy|envoy|cloudflared|ngrok|tailscaled|tailscale|zerotier|wireguard|openvpn|stunnel|frpc|frps|localtonet|pagekite|wstunnel|inlets|bore|certbot|wacs|win-acme|node|n8n|pm2|nssm|winsw|docker|dockerd|com\.docker|python|pythonw|w3wp|sqlservr|java|tomcat|lego|acme)'
  $pr = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.Name -match ($patron + '[^\\]*\.exe$') -or $_.Name -match $patron })
  if ($pr.Count) {
    $filas = foreach ($p in $pr) {
      $duenio = ''
      try { $o = Invoke-CimMethod -InputObject $p -MethodName GetOwner -ErrorAction Stop; if ($o.User) { $duenio = $o.Domain + '\' + $o.User } } catch { $duenio = '(no visible)' }
      $cmd = $p.CommandLine; if (-not $cmd) { $cmd = '(linea de comando no visible: proceso de otro usuario)' }
      [PSCustomObject]@{ PID = $p.ProcessId; Nombre = $p.Name; Usuario = $duenio; Inicio = $p.CreationDate; LineaDeComando = $cmd }
    }
    Tabla $filas
    $script:ProcesosInteres = $filas
  } else { Linea '  Ningun proceso de servidor web, proxy, tunel, node, python ni docker a la vista.' }
}
Intentar 'otros servidores web, proxys y tuneles (servicios y carpetas)' {
  $patron = 'nginx|caddy|apache|httpd|traefik|haproxy|cloudflared|ngrok|tailscale|zerotier|wireguard|openvpn|stunnel|frp|localtonet|pagekite|inlets|win-acme|wacs|certbot|certify|posh-acme|acme|letsencrypt'
  $svcs = @(Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object { $_.Name -match $patron -or $_.DisplayName -match $patron -or $_.PathName -match $patron })
  if ($svcs.Count) { Tabla ($svcs | Select-Object Name, DisplayName, State, StartMode, StartName, PathName) } else { Linea '  Servicios de proxy/tunel/renovacion de certificados: ninguno.' }
  $raices = 'C:\', 'C:\Program Files', 'C:\Program Files (x86)', 'C:\ProgramData', 'C:\tools', 'C:\opt', $env:USERPROFILE, (Join-Path $env:LOCALAPPDATA 'Programs'), (Join-Path $env:APPDATA 'npm')
  $encontradas = @()
  foreach ($r in $raices) {
    if (-not (Existe $r)) { continue }
    try {
      $encontradas += Get-ChildItem -LiteralPath $r -Directory -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match ($patron + '|n8n|^\.n8n$|^\.pm2$|^\.cloudflared$|nodejs|node_modules|^nssm|docker|python|^\.ssh$|Microsoft SQL Server|SQL Server') } |
        ForEach-Object { $_.FullName }
    } catch { }
  }
  foreach ($c in ($encontradas | Select-Object -Unique)) { Linea ('  Carpeta: ' + $c) }
  $tuneles = @($encontradas | Where-Object { $_ -match 'cloudflared|ngrok|tailscale|zerotier|frp|inlets|pagekite' })
  $script:Resumen.Add('Tuneles (cloudflared/ngrok/tailscale...): ' + $(if ($svcs.Count -or $tuneles.Count) { 'hay indicios, ver seccion 4' } else { 'ningun indicio' }))
}
Intentar 'certificados del equipo (nombre, emisor, vencimiento; nunca la clave privada)' {
  $hoy = Get-Date
  $certs = @()
  foreach ($alm in 'Cert:\LocalMachine\My', 'Cert:\LocalMachine\WebHosting', 'Cert:\LocalMachine\Remote Desktop', 'Cert:\CurrentUser\My') {
    if (-not (Existe $alm)) { continue }
    try {
      $certs += Get-ChildItem -LiteralPath $alm -ErrorAction Stop | ForEach-Object {
        $nombres = ''
        try { $nombres = ($_.DnsNameList | ForEach-Object { $_.Unicode }) -join ', ' } catch { }
        [PSCustomObject]@{ Almacen = ($alm -replace 'Cert:\\', ''); Sujeto = $_.Subject; Emisor = $_.Issuer; Desde = $_.NotBefore.ToString('yyyy-MM-dd'); Vence = $_.NotAfter.ToString('yyyy-MM-dd');
                           DiasParaVencer = [int]($_.NotAfter - $hoy).TotalDays; ClavePrivada = $_.HasPrivateKey; Nombres = $nombres; Huella = $_.Thumbprint }
      }
    } catch { Linea ('  [no se pudo leer ' + $alm + '] ' + $_.Exception.Message) }
  }
  if ($certs.Count) {
    Tabla ($certs | Sort-Object Vence)
    $dom = @($certs | Where-Object { ($_.Sujeto + ' ' + $_.Nombres) -match 'dplasticosedison|optimar' })
    if ($dom.Count) {
      Linea ('  Certificados del dominio de la empresa en este equipo: ' + (($dom | ForEach-Object { $_.Nombres + ' (vence ' + $_.Vence + ', ' + $_.Emisor + ')' }) -join ' | '))
      $script:Resumen.Add('Certificado del dominio en el equipo: si (' + (($dom | ForEach-Object { $_.Nombres + ' vence ' + $_.Vence }) -join '; ') + ')')
    } else {
      Linea '  Ningun certificado con dplasticosedison/optimar en los almacenes del equipo: el HTTPS de n8n no lo sirve Windows con un certificado local (puede ser un tunel, un proxy en otro equipo, o un certificado en archivo que lee n8n/Caddy).'
      $script:Resumen.Add('Certificado del dominio en el almacen de Windows: no')
    }
  } else { Linea '  Sin certificados legibles en los almacenes del equipo.' }
}
Intentar 'archivos de certificado y configuracion de tuneles (solo nombres)' {
  $rutas = (Join-Path $env:ProgramData 'cloudflared'), (Join-Path $env:USERPROFILE '.cloudflared'), (Join-Path $env:LOCALAPPDATA 'ngrok'), (Join-Path $env:USERPROFILE '.ngrok2'),
           (Join-Path $env:ProgramData 'win-acme'), (Join-Path $env:LOCALAPPDATA 'Posh-ACME'), (Join-Path $env:ProgramData 'Certify'), 'C:\Certbot', 'C:\certs', 'C:\ssl', 'C:\letsencrypt',
           (Join-Path $env:USERPROFILE '.n8n'), 'C:\n8n', (Join-Path $env:ProgramData 'n8n'), (Join-Path $env:ProgramData 'docker')
  $algo = $false
  foreach ($r in $rutas) {
    if (Existe $r) {
      $algo = $true
      $hijos = @(Get-ChildItem -LiteralPath $r -Force -ErrorAction SilentlyContinue | Select-Object -First 40 | ForEach-Object { $_.Name + $(if ($_.PSIsContainer) { '\' }) })
      Linea ('  ' + $r + '  -> ' + $(if ($hijos.Count) { $hijos -join ', ' } else { '(vacia o sin permiso)' }))
    }
  }
  if (-not $algo) { Linea '  Ninguna de las carpetas habituales de cloudflared, ngrok, win-acme, Certify, certbot ni .n8n existe para este usuario.' }
  Linea '  (Los archivos no se leen: cert.pem, *.json y config de .n8n contienen claves.)'
}

# ----------------------------------------------------------------------------------------------
Seccion '5. n8n'
# ----------------------------------------------------------------------------------------------
Intentar 'servicios relacionados con n8n, node, nssm, pm2 y docker' {
  $svcs = @(Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object { ($_.Name + ' ' + $_.DisplayName + ' ' + $_.PathName) -match 'n8n|node|nssm|pm2|winsw|docker' })
  if ($svcs.Count) {
    Tabla ($svcs | Select-Object Name, DisplayName, State, StartMode, StartName, ProcessId, PathName)
    $script:ServiciosN8n = $svcs
    foreach ($s in $svcs) {
      $k = 'HKLM:\SYSTEM\CurrentControlSet\Services\' + $s.Name + '\Parameters'
      if (Existe $k) {
        $p = Get-ItemProperty -LiteralPath $k -ErrorAction SilentlyContinue
        if ($p.Application -or $p.AppParameters -or $p.AppDirectory) {
          Linea ('  nssm/winsw ' + $s.Name + ': Application=' + $p.Application + '  AppDirectory=' + $p.AppDirectory + '  AppParameters=' + $p.AppParameters)
          if ($p.AppEnvironmentExtra) { Linea ('    Variables de entorno del servicio (solo nombres): ' + (($p.AppEnvironmentExtra | ForEach-Object { ($_ -split '=', 2)[0] }) -join ', ')) }
        }
      }
    }
    $script:Resumen.Add('n8n como servicio de Windows: ' + (($svcs | ForEach-Object { $_.Name + ' (' + $_.State + ')' }) -join ', '))
  } else { Linea '  Ningun servicio de Windows con n8n, node, nssm, pm2 ni docker en su nombre o ruta.' }
}
Intentar 'tareas programadas que lanzan n8n, node, pm2 o docker' {
  $tareas = @(Get-ScheduledTask -ErrorAction Stop | Where-Object { ($_.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -match 'n8n|node|npm|npx|pm2|docker|nssm' })
  if ($tareas.Count) {
    $filas = foreach ($t in $tareas) {
      $info = Get-ScheduledTaskInfo -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue
      [PSCustomObject]@{ Tarea = $t.TaskPath + $t.TaskName; Estado = $t.State; Usuario = $t.Principal.UserId; Accion = (($t.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -join ' | ');
                         UltimaEjecucion = $info.LastRunTime; Proxima = $info.NextRunTime; UltimoResultado = $info.LastTaskResult }
    }
    Tabla $filas
    $script:Resumen.Add('n8n por tarea programada: ' + (($tareas | ForEach-Object { $_.TaskName }) -join ', '))
  } else { Linea '  Ninguna tarea programada visible lanza n8n/node/pm2/docker (las de otros usuarios pueden no verse sin administrador).' }
}
Intentar 'procesos de node y n8n' {
  $pr = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.Name -match '^(node|n8n|nssm|pm2|winsw)' })
  if ($pr.Count) {
    $filas = foreach ($p in $pr) {
      $duenio = ''
      try { $o = Invoke-CimMethod -InputObject $p -MethodName GetOwner -ErrorAction Stop; if ($o.User) { $duenio = $o.Domain + '\' + $o.User } } catch { $duenio = '(no visible)' }
      $cmd = $p.CommandLine; if (-not $cmd) { $cmd = '(no visible: proceso de otro usuario)' }
      $padre = ''
      try { $pp = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $p.ParentProcessId) -ErrorAction SilentlyContinue; if ($pp) { $padre = $pp.Name + ' (' + $pp.ProcessId + ')' } } catch { }
      [PSCustomObject]@{ PID = $p.ProcessId; Nombre = $p.Name; Usuario = $duenio; Padre = $padre; Inicio = $p.CreationDate; Ruta = $p.ExecutablePath; LineaDeComando = $cmd }
    }
    Tabla $filas
    $modo = @()
    if ($filas | Where-Object { $_.Padre -match 'nssm|winsw|services' }) { $modo += 'servicio de Windows (nssm/winsw)' }
    if ($filas | Where-Object { $_.Padre -match 'pm2|PM2' -or $_.LineaDeComando -match 'pm2' }) { $modo += 'pm2' }
    if ($filas | Where-Object { $_.Padre -match 'cmd|powershell|explorer|conhost|WindowsTerminal' }) { $modo += 'node lanzado a mano desde una consola o sesion' }
    if ($filas | Where-Object { $_.Padre -match 'svchost|taskeng|taskhost' }) { $modo += 'tarea programada' }
    Linea ('  Lectura del modo de ejecucion por el proceso padre: ' + $(if ($modo) { $modo -join '; ' } else { 'no concluyente (ver servicios, tareas y docker)' }))
    $script:Resumen.Add('Procesos node a la vista: ' + $pr.Count + ' -> ' + $(if ($modo) { $modo -join '; ' } else { 'modo no concluyente' }))
  } else { Linea '  Ningun proceso node/n8n visible para este usuario (si n8n corre como servicio o en docker, puede no verse aqui).' }
  Linea ('  Puertos TCP donde escucha node: ' + $(if ($script:PuertosNode) { $script:PuertosNode -join ', ' } else { 'ninguno visible (5678 es el puerto por omision de n8n)' }))
}
Intentar 'version de n8n (package.json, sin ejecutar n8n)' {
  $cands = @((Join-Path $env:APPDATA 'npm\node_modules\n8n\package.json'), (Join-Path $env:ProgramFiles 'nodejs\node_modules\n8n\package.json'),
             (Join-Path $env:ProgramData 'npm\node_modules\n8n\package.json'), 'C:\n8n\node_modules\n8n\package.json', 'C:\n8n\package.json')
  try { Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $cands += (Join-Path $_.FullName 'AppData\Roaming\npm\node_modules\n8n\package.json') } } catch { }
  if ($script:ServiciosN8n) { foreach ($s in $script:ServiciosN8n) { if ($s.PathName -match '([A-Za-z]:\\[^"]*?)\\node_modules\\n8n') { $cands += ($matches[1] + '\node_modules\n8n\package.json') } } }
  $vistos = 0
  foreach ($c in ($cands | Select-Object -Unique)) {
    if (Existe $c) {
      try { $v = (Get-Content -LiteralPath $c -Raw -ErrorAction Stop | ConvertFrom-Json).version; Linea ('  n8n ' + $v + '  en ' + $c); $vistos++; $script:Resumen.Add('n8n version ' + $v + ' (' + (Split-Path (Split-Path $c)) + ')') } catch { Linea ('  ' + $c + ': no se pudo leer la version') }
    }
  }
  if (-not $vistos) { Linea '  No se encontro node_modules\n8n\package.json en las rutas habituales (si corre en docker, la version esta en la etiqueta de la imagen).' }
}
Intentar 'variables de entorno de n8n (solo nombres)' {
  $patron = '^(N8N_|DB_|WEBHOOK_|GENERIC_TIMEZONE|EXECUTIONS_|QUEUE_|NODE_ENV|NODE_OPTIONS|NODE_FUNCTION|TZ$|PORT$|VUE_APP|N8N)'
  foreach ($alcance in 'Machine', 'User') {
    $n = @([Environment]::GetEnvironmentVariables($alcance).Keys | Where-Object { $_ -match $patron } | Sort-Object)
    Linea ('  Variables ' + $alcance + ': ' + $(if ($n.Count) { $n -join ', ' } else { 'ninguna de n8n' }))
  }
  $envs = @((Join-Path $env:USERPROFILE '.n8n\.env'), 'C:\n8n\.env', (Join-Path $env:ProgramData 'n8n\.env'), (Join-Path $env:USERPROFILE 'n8n\.env'), (Join-Path $env:USERPROFILE '.env'))
  try { Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $envs += (Join-Path $_.FullName '.n8n\.env'); $envs += (Join-Path $_.FullName 'n8n\.env') } } catch { }
  if ($script:ServiciosN8n) { foreach ($s in $script:ServiciosN8n) { $k = 'HKLM:\SYSTEM\CurrentControlSet\Services\' + $s.Name + '\Parameters'; if (Existe $k) { $d = (Get-ItemProperty -LiteralPath $k -ErrorAction SilentlyContinue).AppDirectory; if ($d) { $envs += (Join-Path $d '.env') } } } }
  foreach ($e in ($envs | Select-Object -Unique)) {
    if (Existe $e) {
      try { Linea ('  ' + $e + ' (solo nombres): ' + ((NombresEnv $e) -join ', ')) } catch { Linea ('  ' + $e + ': [sin permiso]') }
    }
  }
  $todas = @()
  foreach ($alcance in 'Machine', 'User') { $todas += @([Environment]::GetEnvironmentVariables($alcance).Keys) }
  $ssl = @($todas | Where-Object { $_ -match '^N8N_(SSL_KEY|SSL_CERT|PROTOCOL)$' })
  Linea ('  HTTPS servido por n8n mismo (N8N_SSL_KEY/N8N_SSL_CERT/N8N_PROTOCOL en el entorno del equipo): ' + $(if ($ssl.Count) { 'definidas: ' + ($ssl -join ', ') + ' (valores no mostrados)' } else { 'no definidas en Machine/User; si existen, van en el .env del servicio o en docker' }))
}
Intentar 'carpetas .n8n (solo nombres de archivos; la config tiene la clave de cifrado y no se lee)' {
  $dirs = @((Join-Path $env:USERPROFILE '.n8n'))
  try { Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $dirs += (Join-Path $_.FullName '.n8n') } } catch { }
  foreach ($alcance in 'Machine', 'User') { $uf = [Environment]::GetEnvironmentVariable('N8N_USER_FOLDER', $alcance); if ($uf) { Linea ('  N8N_USER_FOLDER definida en ' + $alcance); $dirs += (Join-Path $uf '.n8n'); $dirs += $uf } }
  $algo = $false
  foreach ($d in ($dirs | Select-Object -Unique)) {
    if (Existe $d) {
      $algo = $true
      try {
        $hijos = @(Get-ChildItem -LiteralPath $d -Force -ErrorAction Stop | Select-Object -First 30 | ForEach-Object { $_.Name + $(if ($_.PSIsContainer) { '\' } else { ' (' + [math]::Round($_.Length / 1MB, 1) + ' MB)' }) })
        Linea ('  ' + $d + ' -> ' + ($hijos -join ', '))
        if ($hijos -match 'database\.sqlite') { Linea '    Base de n8n: SQLite (database.sqlite). Si DB_TYPE apunta a Postgres/MySQL, el archivo puede ser viejo.' }
      } catch { Linea ('  ' + $d + ': [sin permiso]') }
    }
  }
  if (-not $algo) { Linea '  Ninguna carpeta .n8n visible (si n8n corre con otro usuario o en docker, esta en su perfil o en un volumen).' }
}
Intentar 'docker' {
  $cli = Get-Command docker -ErrorAction SilentlyContinue
  if (-not $cli) { Linea '  docker: no esta en el PATH de este usuario.' }
  else {
    Linea ('  docker CLI: ' + $cli.Source)
    $ver = & docker version --format '{{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})' 2>&1
    if ($LASTEXITCODE -ne 0) { Linea ('  El demonio de docker no responde para este usuario: ' + (($ver | Out-String).Trim() -replace '\s+', ' ')) }
    else {
      Linea ('  Demonio docker: ' + $ver)
      $ps = & docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}' 2>&1
      foreach ($l in $ps) { Linea ('  ' + $l) }
      $nombres = @(& docker ps -a --format '{{.Names}}' 2>&1)
      foreach ($n in $nombres) {
        if ($n -match '^\S+$') {
          $envn = @(& docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' $n 2>&1 | Where-Object { $_ } | ForEach-Object { ($_ -split '=', 2)[0] })
          $img = & docker inspect --format '{{.Config.Image}}' $n 2>&1
          Linea ('  contenedor ' + $n + ' imagen ' + $img + ' variables (solo nombres): ' + ($envn -join ', '))
          if ($n -match 'n8n' -or $img -match 'n8n') { $script:Resumen.Add('n8n en docker: contenedor ' + $n + ' imagen ' + $img) }
        }
      }
      $comp = & docker compose ls 2>&1
      if ($LASTEXITCODE -eq 0) { foreach ($l in $comp) { Linea ('  compose: ' + $l) } }
    }
  }
}
Intentar 'pm2 (sin ejecutarlo: se leen solo nombres de su carpeta)' {
  $dirs = @((Join-Path $env:USERPROFILE '.pm2'))
  try { Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $dirs += (Join-Path $_.FullName '.pm2') } } catch { }
  foreach ($alcance in 'Machine', 'User') { $h = [Environment]::GetEnvironmentVariable('PM2_HOME', $alcance); if ($h) { Linea ('  PM2_HOME definida en ' + $alcance); $dirs += $h } }
  $algo = $false
  foreach ($d in ($dirs | Select-Object -Unique)) {
    if (Existe $d) {
      $algo = $true
      $dump = Join-Path $d 'dump.pm2'
      if (Existe $dump) {
        try {
          $apps = Get-Content -LiteralPath $dump -Raw -ErrorAction Stop | ConvertFrom-Json
          Tabla ($apps | Select-Object name, pm_exec_path, cwd, exec_interpreter, version)
          $script:Resumen.Add('pm2: ' + (($apps | ForEach-Object { $_.name }) -join ', ') + ' (' + $d + ')')
        } catch { Linea ('  ' + $dump + ': no se pudo leer') }
      } else { Linea ('  ' + $d + ' existe, sin dump.pm2 (pm2 instalado pero sin lista guardada)') }
      $pids = @(Get-ChildItem -LiteralPath (Join-Path $d 'pids') -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
      if ($pids.Count) { Linea ('  pids de pm2: ' + ($pids -join ', ')) }
    }
  }
  if (-not $algo) { Linea '  Sin carpeta .pm2: pm2 no se usa (al menos con este usuario).' }
}

# ----------------------------------------------------------------------------------------------
Seccion '6. SQL SERVER'
# ----------------------------------------------------------------------------------------------
$instancias = @{}
Intentar 'servicios de SQL Server' {
  $svcs = @(Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object { $_.Name -match '^(MSSQL|SQLAgent|SQLBrowser|SQLTELEMETRY|SQLWriter|MsDtsServer|ReportServer|SQLServerReportingServices|MSOLAP|SSASTELEMETRY|SSISTELEMETRY)' })
  if ($svcs.Count) {
    Tabla ($svcs | Select-Object Name, DisplayName, State, StartMode, StartName, PathName)
    $b = $svcs | Where-Object { $_.Name -eq 'SQLBrowser' }
    Linea ('  SQL Browser: ' + $(if ($b) { $b.State + ' (inicio ' + $b.StartMode + ')' } else { 'no instalado' }))
    $script:Resumen.Add('SQL Browser: ' + $(if ($b) { $b.State } else { 'no instalado' }))
  } else { Linea '  No hay servicios de SQL Server en este equipo.' ; $script:Resumen.Add('SQL Server: sin servicios en este equipo') }
}
Intentar 'instancias de SQL Server (registro)' {
  $k = 'HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL'
  if (-not (Existe $k)) { Linea '  Sin instancias registradas.' }
  else {
    $p = Get-ItemProperty -LiteralPath $k -ErrorAction Stop
    foreach ($prop in $p.PSObject.Properties) {
      if ($prop.Name -match '^PS') { continue }
      $inst = $prop.Name; $id = $prop.Value
      $base = 'HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\' + $id
      $setup = Get-ItemProperty -LiteralPath ($base + '\Setup') -ErrorAction SilentlyContinue
      $motor = Get-ItemProperty -LiteralPath ($base + '\MSSQLServer') -ErrorAction SilentlyContinue
      $tcp = Get-ItemProperty -LiteralPath ($base + '\MSSQLServer\SuperSocketNetLib\Tcp') -ErrorAction SilentlyContinue
      $ipall = Get-ItemProperty -LiteralPath ($base + '\MSSQLServer\SuperSocketNetLib\Tcp\IPAll') -ErrorAction SilentlyContinue
      $np = Get-ItemProperty -LiteralPath ($base + '\MSSQLServer\SuperSocketNetLib\Np') -ErrorAction SilentlyContinue
      $auth = switch ([int]$motor.LoginMode) { 1 { 'Windows' } 2 { 'mixta (Windows + SQL)' } default { 'desconocida (LoginMode ' + $motor.LoginMode + ')' } }
      Linea ('  Instancia ' + $inst + ' (' + $id + '): version ' + $setup.Version + ' ' + $setup.PatchLevel + ', edicion ' + $setup.Edition)
      Linea ('    Autenticacion: ' + $auth + '   TCP habilitado: ' + $tcp.Enabled + '   Puerto TCP: ' + $ipall.TcpPort + '   Puerto dinamico: ' + $ipall.TcpDynamicPorts + '   Named pipes: ' + $np.Enabled)
      Linea ('    Programa: ' + $setup.SQLPath + '   Datos: ' + $setup.SQLDataRoot + '   DefaultData: ' + $motor.DefaultData + '   DefaultLog: ' + $motor.DefaultLog + '   Respaldos: ' + $motor.BackupDirectory)
      $script:instancias[$inst] = @{ id = $id; puerto = $ipall.TcpPort; datos = $setup.SQLDataRoot; edicion = $setup.Edition; version = $setup.Version; auth = $auth }
      $script:Resumen.Add('SQL Server ' + $inst + ': ' + $setup.Edition + ' ' + $setup.Version + ', autenticacion ' + $auth + ', puerto ' + $ipall.TcpPort)
    }
  }
}
Intentar 'bases de datos (conexion con el usuario de Windows; solo nombres y tamanos, sin leer datos)' {
  if ($script:instancias.Count -eq 0) { Linea '  (sin instancias)' }
  foreach ($inst in $script:instancias.Keys) {
    $srv = $(if ($inst -eq 'MSSQLSERVER') { 'localhost' } else { 'localhost\' + $inst })
    $con = $null
    try {
      $con = [System.Data.SqlClient.SqlConnection]::new('Server=' + $srv + ';Integrated Security=True;Connect Timeout=8;Application Name=inventario_servidor')
      $con.Open()
      $cmd = $con.CreateCommand()
      $cmd.CommandText = "SELECT CONVERT(varchar(50), SERVERPROPERTY('ProductVersion')) v, CONVERT(varchar(50), SERVERPROPERTY('ProductLevel')) l, CONVERT(varchar(100), SERVERPROPERTY('Edition')) e, CONVERT(int, SERVERPROPERTY('IsIntegratedSecurityOnly')) w, CONVERT(varchar(200), @@SERVERNAME) s, CONVERT(varchar(100), SERVERPROPERTY('Collation')) c, CONVERT(int, SERVERPROPERTY('IsClustered')) cl, CONVERT(int, ISNULL(SERVERPROPERTY('IsHadrEnabled'),0)) h"
      $r = $cmd.ExecuteReader()
      if ($r.Read()) {
        Linea ('  ' + $srv + ' -> @@SERVERNAME ' + $r['s'] + ', version ' + $r['v'] + ' ' + $r['l'] + ', ' + $r['e'] + ', autenticacion ' + $(if ([int]$r['w'] -eq 1) { 'solo Windows' } else { 'mixta' }) + ', collation ' + $r['c'] + ', cluster ' + $r['cl'] + ', AlwaysOn ' + $r['h'])
      }
      $r.Close()
      $cmd.CommandText = "SELECT d.name, d.state_desc, d.recovery_model_desc, d.compatibility_level, CONVERT(decimal(12,1), SUM(CASE WHEN f.type = 0 THEN f.size ELSE 0 END) * 8 / 1024.0) datos_mb, CONVERT(decimal(12,1), SUM(CASE WHEN f.type = 1 THEN f.size ELSE 0 END) * 8 / 1024.0) log_mb, MIN(LEFT(f.physical_name, 3)) unidad FROM sys.databases d LEFT JOIN sys.master_files f ON f.database_id = d.database_id GROUP BY d.name, d.state_desc, d.recovery_model_desc, d.compatibility_level ORDER BY d.name"
      $r = $cmd.ExecuteReader()
      $bases = @()
      while ($r.Read()) {
        $bases += [PSCustomObject]@{ Base = $r['name']; Estado = $r['state_desc']; Recuperacion = $r['recovery_model_desc']; Compat = $r['compatibility_level']; DatosMB = $r['datos_mb']; LogMB = $r['log_mb']; Unidad = $r['unidad'] }
      }
      $r.Close()
      Tabla $bases
      $sic = @($bases | Where-Object { $_.Base -match '^dbSIC' })
      Linea ('  Bases del SIC (dbSIC...): ' + $(if ($sic.Count) { ($sic | ForEach-Object { $_.Base + ' (' + $_.DatosMB + ' MB)' }) -join ', ' } else { 'ninguna: esta instancia NO es la del SIC' }))
      $script:Resumen.Add('Instancia ' + $inst + ': ' + $bases.Count + ' bases; SIC: ' + $(if ($sic.Count) { ($sic | ForEach-Object { $_.Base }) -join ', ' } else { 'ninguna' }))
      $unidades = @($bases | ForEach-Object { $_.Unidad } | Where-Object { $_ } | Select-Object -Unique)
      foreach ($u in $unidades) {
        $d = $script:Discos | Where-Object { $_.DeviceID -eq $u.Substring(0, 2) }
        if ($d) { Linea ('  Disco de datos ' + $u + ': libre ' + $d.LibreGB + ' GB de ' + $d.TotalGB + ' GB (' + $d.LibrePct + '%)') }
      }
    } catch {
      $m = ('' + $_.Exception.Message) -replace '\s+', ' '
      if ($m -match 'Login failed|inicio de sesi|denied|denegad|permis|VIEW') { Linea ('  ' + $srv + ': [sin permiso] el usuario de Windows no tiene acceso a esta instancia - ' + $m); $script:SinPermiso.Add('bases de ' + $inst) }
      else { Linea ('  ' + $srv + ': [no se pudo] ' + $m); $script:Fallos.Add('bases de ' + $inst) }
    } finally { if ($con) { $con.Dispose() } }
  }
  if ($script:instancias.Count) {
    foreach ($inst in $script:instancias.Keys) {
      $raiz = $script:instancias[$inst].datos
      if ($raiz -and $raiz.Length -ge 2) { $d = $script:Discos | Where-Object { $_.DeviceID -eq $raiz.Substring(0, 2) }; if ($d) { Linea ('  Disco de la raiz de datos de ' + $inst + ' (' + $raiz + '): libre ' + $d.LibreGB + ' GB de ' + $d.TotalGB + ' GB') } }
    }
  }
}
Intentar 'herramientas de SQL' {
  foreach ($c in 'sqlcmd', 'bcp', 'SqlLocalDB') { $g = Get-Command $c -ErrorAction SilentlyContinue; Linea ('  ' + $c + ': ' + $(if ($g) { $g.Source } else { 'no esta en el PATH' })) }
  $odbc = @(Get-OdbcDriver -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'SQL Server' } | Select-Object -ExpandProperty Name -Unique)
  Linea ('  Controladores ODBC de SQL Server: ' + $(if ($odbc.Count) { $odbc -join ', ' } else { 'ninguno visible' }))
}

# ----------------------------------------------------------------------------------------------
Seccion '7. PYTHON, NODE Y OTRAS HERRAMIENTAS'
# ----------------------------------------------------------------------------------------------
Intentar 'en el PATH de este usuario' {
  $filas = foreach ($c in 'python', 'python3', 'py', 'pip', 'node', 'npm', 'npx', 'pm2', 'n8n', 'docker', 'nssm', 'git', 'caddy', 'nginx', 'cloudflared', 'ngrok', 'tailscale', 'choco', 'winget', 'pwsh', 'code') {
    $g = Get-Command $c -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($g) {
      $v = ''
      try { if ($g.FileVersionInfo) { $v = $g.FileVersionInfo.ProductVersion } } catch { }
      [PSCustomObject]@{ Comando = $c; Ruta = $g.Source; VersionArchivo = $v }
    }
  }
  if ($filas) { Tabla $filas } else { Linea '  Ninguna de las herramientas buscadas esta en el PATH.' }
}
Intentar 'versiones (node --version, npm --version, py -0p, python --version, docker, git)' {
  foreach ($par in @(@('node', '--version'), @('npm', '--version'), @('py', '-0p'), @('python', '--version'), @('docker', '--version'), @('git', '--version'), @('pwsh', '--version'))) {
    $g = Get-Command $par[0] -ErrorAction SilentlyContinue
    if (-not $g) { continue }
    if ($g.Source -match 'WindowsApps' -and $par[0] -match 'python') { Linea ('  ' + $par[0] + ': es el acceso directo de la Tienda de Windows, no una instalacion real'); continue }
    try { $sal = (& $par[0] $par[1] 2>&1 | Out-String).Trim() -replace '\s+', ' '; Linea ('  ' + $par[0] + ' ' + $par[1] + ' -> ' + $sal); if ($par[0] -in 'node', 'python') { $script:Resumen.Add($par[0] + ': ' + $sal) } } catch { Linea ('  ' + $par[0] + ': no respondio') }
  }
}
Intentar 'instalaciones registradas de Python y Node (registro)' {
  foreach ($k in 'HKLM:\SOFTWARE\Python\PythonCore', 'HKLM:\SOFTWARE\WOW6432Node\Python\PythonCore', 'HKCU:\SOFTWARE\Python\PythonCore') {
    if (Existe $k) { foreach ($v in (Get-ChildItem -LiteralPath $k -ErrorAction SilentlyContinue)) { $ip = (Get-ItemProperty -LiteralPath ($v.PSPath + '\InstallPath') -ErrorAction SilentlyContinue); Linea ('  Python ' + $v.PSChildName + ' en ' + $ip.'(default)' + ' (' + $k + ')') } }
  }
  if (Existe 'HKLM:\SOFTWARE\Node.js') { $n = Get-ItemProperty 'HKLM:\SOFTWARE\Node.js' -ErrorAction SilentlyContinue; Linea ('  Node.js ' + $n.Version + ' en ' + $n.InstallPath + ' (instalador oficial)') }
  foreach ($alcance in 'Machine', 'User') { $nvm = [Environment]::GetEnvironmentVariable('NVM_HOME', $alcance); if ($nvm) { Linea ('  nvm-windows: NVM_HOME definida en ' + $alcance + ' (' + $nvm + ')') } }
}
Intentar 'programas instalados de interes (Programas y caracteristicas)' {
  $claves = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
  $prog = @(Get-ItemProperty $claves -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and $_.DisplayName -match 'Python|Node|n8n|nginx|Caddy|Apache|IIS|cloudflared|ngrok|Docker|SQL Server|ODBC|OLE DB|pm2|Git|Certify|win-acme|Tailscale|ZeroTier|WireGuard|OpenVPN|FortiClient|AnyDesk|TeamViewer|Chrome|Edge|7-Zip|Notepad|Visual C\+\+|\.NET|Java|Node\.js|nssm|Veeam|Backup|Antivirus|Defender|ESET|Kaspersky|Sophos|Bitdefender|Malwarebytes' } |
    Select-Object DisplayName, DisplayVersion, Publisher, InstallDate | Sort-Object DisplayName -Unique)
  Tabla $prog
}

# ----------------------------------------------------------------------------------------------
Seccion '8. TAREAS PROGRAMADAS Y SERVICIOS QUE NO SON DE MICROSOFT'
# ----------------------------------------------------------------------------------------------
Intentar 'tareas programadas fuera de \Microsoft\ (nombre, estado, proxima ejecucion)' {
  $tareas = @(Get-ScheduledTask -ErrorAction Stop | Where-Object { $_.TaskPath -notlike '\Microsoft\*' })
  if ($tareas.Count) {
    $filas = foreach ($t in $tareas) {
      $info = Get-ScheduledTaskInfo -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue
      [PSCustomObject]@{ Tarea = $t.TaskPath + $t.TaskName; Estado = $t.State; Usuario = $t.Principal.UserId; Proxima = $info.NextRunTime; Ultima = $info.LastRunTime; Resultado = $info.LastTaskResult;
                         Accion = (($t.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -join ' | ') }
    }
    Tabla $filas
  } else { Linea '  Ninguna tarea visible fuera de \Microsoft\ (sin administrador no se ven las de otros usuarios).' }
}
Intentar 'servicios que no estan bajo C:\Windows' {
  $svcs = @(Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object { $_.PathName -and $_.PathName -notmatch '\\Windows\\' } | Sort-Object State, Name)
  Tabla ($svcs | Select-Object Name, DisplayName, State, StartMode, StartName, PathName)
  $script:Resumen.Add('Servicios fuera de C:\Windows: ' + $svcs.Count + ' (' + @($svcs | Where-Object { $_.State -eq 'Running' }).Count + ' corriendo)')
}

# ----------------------------------------------------------------------------------------------
Seccion '9. FIREWALL DE WINDOWS'
# ----------------------------------------------------------------------------------------------
Intentar 'perfiles' {
  Tabla (Get-NetFirewallProfile -ErrorAction Stop | Select-Object Name, Enabled, DefaultInboundAction, DefaultOutboundAction, AllowInboundRules, NotifyOnListen)
  $script:Resumen.Add('Firewall: ' + ((Get-NetFirewallProfile | ForEach-Object { $_.Name + '=' + $(if ($_.Enabled) { 'activo' } else { 'apagado' }) }) -join ', '))
}
Intentar 'reglas de entrada que permiten 80, 443, los puertos de node/n8n, 1433/1434 y 3389' {
  $interes = @(80, 443, 8080, 8443, 5678, 1433, 1434, 3389) + @($script:PuertosNode)
  $reglas = @(Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow -ErrorAction Stop)
  $puertos = @{}
  foreach ($f in ($reglas | Get-NetFirewallPortFilter -ErrorAction SilentlyContinue)) { $puertos[$f.InstanceID] = $f }
  $apps = @{}
  foreach ($f in ($reglas | Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue)) { $apps[$f.InstanceID] = $f }
  $dirs = @{}
  foreach ($f in ($reglas | Get-NetFirewallAddressFilter -ErrorAction SilentlyContinue)) { $dirs[$f.InstanceID] = $f }
  $filas = foreach ($r in $reglas) {
    $pf = $puertos[$r.InstanceID]; $af = $apps[$r.InstanceID]; $df = $dirs[$r.InstanceID]
    $lp = @($pf.LocalPort)
    $pega = $false
    foreach ($p in $lp) {
      if ($p -eq 'Any') { $pega = $true; break }
      if ($p -match '^\d+$' -and ([int]$p -in $interes)) { $pega = $true; break }
      if ($p -match '^(\d+)-(\d+)$') { foreach ($i in $interes) { if ($i -ge [int]$matches[1] -and $i -le [int]$matches[2]) { $pega = $true } } }
    }
    $prog = $af.Program
    if (-not $pega -and $prog -match 'node|python|n8n|nginx|caddy|sqlservr') { $pega = $true }
    if ($pega -and $pf.Protocol -in 'TCP', 'UDP', 'Any') {
      $tipo = if (($lp -join ',') -eq 'Any') { 'cualquier puerto' } else { 'puerto concreto' }
      [PSCustomObject]@{ Tipo = $tipo; Regla = $r.DisplayName; Perfil = $r.Profile; Protocolo = $pf.Protocol; PuertoLocal = ($lp -join ','); Programa = $prog; Origen = (@($df.RemoteAddress) -join ','); Grupo = $r.DisplayGroup }
    }
  }
  $concretas = @($filas | Where-Object { $_.Tipo -eq 'puerto concreto' } | Sort-Object PuertoLocal, Regla)
  $abiertas = @($filas | Where-Object { $_.Tipo -eq 'cualquier puerto' } | Sort-Object Programa, Regla)
  Linea ('  Reglas de entrada permitidas con 80/443/8080/8443/5678/1433/1434/3389 o los puertos de node: ' + $concretas.Count)
  Tabla ($concretas | Select-Object Regla, Perfil, Protocolo, PuertoLocal, Programa, Origen, Grupo)
  Linea ('  Reglas de entrada permitidas para CUALQUIER puerto (las de un programa abren lo que ese ejecutable escuche; sin programa, todo el perfil): ' + $abiertas.Count + $(if ($abiertas.Count -gt 60) { ' (se muestran 60)' }))
  Tabla ($abiertas | Select-Object -First 60 Regla, Perfil, Protocolo, Programa, Origen)
}

# ----------------------------------------------------------------------------------------------
Seccion '10. LECTURA RAPIDA'
# ----------------------------------------------------------------------------------------------
foreach ($r in $script:Resumen) { Linea ('  - ' + $r) }
Linea ''
Linea ('  Apartados sin permiso (' + $script:SinPermiso.Count + '): ' + $(if ($script:SinPermiso.Count) { $script:SinPermiso -join '; ' } else { 'ninguno' }))
Linea ('  Apartados que fallaron por otra causa (' + $script:Fallos.Count + '): ' + $(if ($script:Fallos.Count) { $script:Fallos -join '; ' } else { 'ninguno' }))
Linea ('  Duracion: ' + [int]((Get-Date) - $inicio).TotalSeconds + ' s. Generado por inventario_servidor.ps1; nada fue instalado, cambiado ni reiniciado.')
Volcar

Write-Host ''
Write-Host ('Listo. Archivo: ' + $Salida)
Write-Host ('Sin permiso: ' + $script:SinPermiso.Count + '   Fallos: ' + $script:Fallos.Count + '   Duracion: ' + [int]((Get-Date) - $inicio).TotalSeconds + ' s')
Write-Host 'Antes de enviarlo, abralo y revise que no haya nada sensible (el script tapa claves y cadenas de conexion).'
