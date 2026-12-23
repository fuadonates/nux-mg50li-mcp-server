# Abre el visor 3D de la MG-50Li en una ventana propia de Edge (modo app, sin pestañas).
# Con la pedalera conectada y el puerto MIDI libre arranca scripts/visor_vivo.py en
# 127.0.0.1 con control en vivo (--control): preset, escena, bloques y perillas cambian
# lo que suena sin guardar presets. Brillo, INPUT TRIM y la consola (niveles y MUTE) son
# ajustes globales que la pedalera puede conservar. -SoloLectura apaga todo el control.
# El servidor termina solo 30 s después de cerrar la ventana. Si REAPER está abierto,
# NUX Audio retiene los puertos o la pedalera no aparece, abre el simulador sin conexión
# (dist/MG-50Li.html). Lo usan los accesos directos que crea instalar_visor_app.ps1.
# Registro: %LOCALAPPDATA%\nux-mg50li-visor\visor_app.log
param(
    [ValidateSet("auto", "vivo", "simulador")]
    [string]$Modo = "auto",
    [int]$Puerto = 8765,
    # Respaldo completo (full_*.json) para mostrar los nombres guardados de cada slot.
    [string]$Respaldo,
    # Solo mirar: sin cambios en vivo por MIDI.
    [switch]$SoloLectura,
    # Obsoleto: el control ya viene activado. Se acepta para no romper accesos anteriores.
    [switch]$Control
)
# Control en vivo por defecto. Nunca escribe presets en la memoria.
$Control = -not $SoloLectura
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$visor = Join-Path $raiz "visor-3d"
$html = Join-Path $visor "dist\MG-50Li.html"
$datos = Join-Path $env:LOCALAPPDATA "nux-mg50li-visor"
$registro = Join-Path $datos "visor_app.log"
New-Item -ItemType Directory -Force -Path $datos | Out-Null

function Write-Registro([string]$Texto) {
    Add-Content -Path $registro -Value "$(Get-Date -Format s) $Texto" -Encoding UTF8
}

function Show-Aviso([string]$Texto) {
    Write-Registro "aviso: $Texto"
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($Texto, "Visor MG-50Li") | Out-Null
}

function Find-Python {
    # Primero el entorno del propio clon; después el que usa el conector MCP.
    foreach ($entorno in @((Join-Path $raiz ".venv"), $env:UV_PROJECT_ENVIRONMENT)) {
        if ($entorno) {
            $python = Join-Path $entorno "Scripts\python.exe"
            if (Test-Path $python) { return $python }
        }
    }
    return $null
}

function Find-Edge {
    $rutas = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe"
    )
    foreach ($ruta in $rutas) { if (Test-Path $ruta) { return $ruta } }
    $registrada = Get-ItemProperty -ErrorAction SilentlyContinue `
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
    if ($registrada -and (Test-Path $registrada."(default)")) { return $registrada."(default)" }
    return $null
}

function Update-Visor {
    $ErrorActionPreference = "Continue"  # npm escribe avisos en stderr
    # Compila dist/MG-50Li.html si falta o si el código del visor es más reciente.
    $fuentes = @(Get-ChildItem (Join-Path $visor "*") -File -Include *.mjs, *.cjs, *.html, *.json) +
        @(Get-ChildItem (Join-Path $visor "app") -File -ErrorAction SilentlyContinue) +
        @(Get-ChildItem (Join-Path $raiz "presets\specs") -File -Recurse -ErrorAction SilentlyContinue) +
        @(Get-Item (Join-Path $raiz "scripts\visor_catalogo.py") -ErrorAction SilentlyContinue) +
        @(Get-ChildItem (Join-Path $raiz "src\nux_mg50_mcp\device_catalog*") -ErrorAction SilentlyContinue)
    $reciente = ($fuentes | Measure-Object LastWriteTime -Maximum).Maximum
    if ((Test-Path $html) -and (Get-Item $html).LastWriteTime -ge $reciente) { return }
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        if (Test-Path $html) { Write-Registro "sin npm: uso la compilación anterior"; return }
        throw "Falta visor-3d\dist\MG-50Li.html y no encuentro Node.js (npm) para compilarlo."
    }
    Write-Registro "compilando el visor"
    Push-Location $visor
    try {
        if (-not (Test-Path "node_modules\three")) {
            & npm ci --no-audit --no-fund 2>&1 | ForEach-Object { Write-Registro "npm: $_" }
        }
        & npm run build 2>&1 | ForEach-Object { Write-Registro "npm: $_" }
        if ($LASTEXITCODE -ne 0) {
            if (Test-Path $html) { Write-Registro "falló la compilación: uso la anterior"; return }
            throw "npm run build terminó con código $LASTEXITCODE. Detalle en $registro"
        }
    } finally {
        Pop-Location
    }
}

function Get-VisorControl([int]$Numero) {
    # "true" o "false" si en ese puerto responde un visor en vivo; si no, $null.
    try {
        $pagina = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$Numero/"
        if ($pagina.Content -match 'id="mg50" data-live="true" data-control="(true|false)"') {
            return $Matches[1]
        }
        if ($pagina.Content -match 'id="mg50" data-live="true"') { return "desconocido" }
    } catch {
    }
    return $null
}

function Test-PuertoLibre([int]$Numero) {
    $escucha = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Numero)
    try { $escucha.Start(); return $true } catch { return $false } finally { $escucha.Stop() }
}

function Get-PuertoLibre {
    $escucha = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $escucha.Start()
    try { return $escucha.LocalEndpoint.Port } finally { $escucha.Stop() }
}

function Resolve-Modo([string]$Python) {
    if ($Modo -ne "auto") { return $Modo }
    if (-not $Python) { Write-Registro "sin entorno de Python: simulador"; return "simulador" }
    if (Get-Process -Name reaper -ErrorAction SilentlyContinue) {
        # REAPER puede tener abierto el MIDI de la pedalera. No competir por el puerto.
        Write-Registro "REAPER abierto: simulador"
        return "simulador"
    }
    # check_device solo lista puertos: no abre la pedalera. Su traza va al registro.
    $ErrorActionPreference = "Continue"
    $codigo = "import sys; sys.path.insert(0, sys.argv[1]); " +
        "from visor_vivo import check_device; check_device()"
    $salida = & $Python -c $codigo (Join-Path $raiz "scripts") 2>&1
    if ($LASTEXITCODE -eq 0) { return "vivo" }
    $ultima = @($salida | ForEach-Object { "$_" } | Where-Object { $_.Trim() }) | Select-Object -Last 1
    Write-Registro "pedalera no disponible ($ultima): simulador"
    return "simulador"
}

function Open-Ventana([string]$Edge, [string]$Url) {
    if (-not $Edge) {
        Write-Registro "sin Edge: navegador predeterminado"
        Start-Process $Url
        return
    }
    # Perfil propio: la ventana no se mezcla con las pestañas ni las extensiones habituales.
    $perfil = Join-Path $datos "edge"
    $argumentos = @(
        "--app=$Url",
        "--user-data-dir=`"$perfil`"",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized"
    )
    Start-Process -FilePath $Edge -ArgumentList $argumentos | Out-Null
}

function Start-Servidor([string]$Python) {
    # Devuelve la URL de un visor en vivo con el mismo modo de control, propio o existente.
    $pedido = if ($Control) { "true" } else { "false" }
    $actual = Get-VisorControl $Puerto
    if ($actual -eq $pedido) {
        # Otra ventana comparte el mismo lector MIDI.
        Write-Registro "visor existente en el puerto $Puerto"
        return "http://127.0.0.1:$Puerto/"
    }
    if ($actual) {
        # Un visor con otro modo (por ejemplo, de una versión anterior): reemplazarlo.
        # Solo se detienen procesos de visor_vivo.py en ese puerto; las ventanas viejas
        # quedan sin conexión hasta recargarlas.
        $viejos = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
            Where-Object { $_.CommandLine -match "visor_vivo\.py`"?\s+--port $Puerto(\s|$)" })
        if (-not $viejos) {
            throw ("Ya hay un visor en vivo en el puerto $Puerto con otro modo de control " +
                "($actual). Cerralo antes de abrir este.")
        }
        $viejos | ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
        Write-Registro "reemplazo el visor del puerto $Puerto (control: $actual)"
        $limite = (Get-Date).AddSeconds(5)
        while (-not (Test-PuertoLibre $Puerto) -and (Get-Date) -lt $limite) {
            Start-Sleep -Milliseconds 200
        }
    }
    if (-not (Test-PuertoLibre $Puerto)) { $Puerto = Get-PuertoLibre }
    # Sin ventanas durante 30 s el servidor termina solo y el MIDI ya quedó libre antes.
    $argumentos = @(
        "`"$(Join-Path $raiz 'scripts\visor_vivo.py')`"",
        "--port", $Puerto,
        "--salir-sin-clientes", "30"
    )
    if ($Respaldo) { $argumentos += @("--respaldo", "`"$((Resolve-Path $Respaldo).Path)`"") }
    if ($Control) { $argumentos += "--control" }
    $env:PYTHONIOENCODING = "utf-8"
    $errores = Join-Path $datos "servidor.err.log"
    $servidor = Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $raiz `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $datos "servidor.out.log") `
        -RedirectStandardError $errores
    $limite = (Get-Date).AddSeconds(20)
    while ((Get-VisorControl $Puerto) -ne $pedido) {
        if ($servidor.HasExited -or (Get-Date) -gt $limite) {
            if (-not $servidor.HasExited) { Stop-Process -Id $servidor.Id -ErrorAction SilentlyContinue }
            $detalle = Get-Content $errores -Tail 5 -ErrorAction SilentlyContinue
            throw "El servidor del visor no arrancó.`n$($detalle -join "`n")"
        }
        Start-Sleep -Milliseconds 250
    }
    Write-Registro "en vivo en http://127.0.0.1:$Puerto/ (control: $pedido)"
    return "http://127.0.0.1:$Puerto/"
}

try {
    $python = Find-Python
    Update-Visor
    $edge = Find-Edge
    $elegido = Resolve-Modo $python
    if ($elegido -eq "simulador") {
        Open-Ventana $edge ([System.Uri]::new($html).AbsoluteUri)
        Write-Registro "simulador abierto"
        return
    }
    if (-not $python) { throw "No encuentro el entorno de Python del proyecto (.venv)." }
    # Un doble clic no debe arrancar dos servidores que compitan por el MIDI.
    $cerrojo = [System.Threading.Mutex]::new($false, "Local\nux-mg50li-visor")
    try {
        try { [void]$cerrojo.WaitOne(30000) } catch [System.Threading.AbandonedMutexException] { }
        $url = Start-Servidor $python
    } finally {
        try { $cerrojo.ReleaseMutex() } catch { }
        $cerrojo.Dispose()
    }
    Open-Ventana $edge $url
} catch {
    Show-Aviso $_.Exception.Message
}
