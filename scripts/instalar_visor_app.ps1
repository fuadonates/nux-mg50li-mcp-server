# Crea (o reemplaza) los accesos directos "Visor MG-50Li" en el Escritorio y en el menú
# Inicio, con el ícono de visor-3d/app/mg50li.ico. Abren visor_app.ps1 de esta copia sin
# consola visible. No necesita administrador.
# Quitarlos: .\instalar_visor_app.ps1 -Quitar
param(
    [switch]$Quitar,
    # Solo el menú Inicio.
    [switch]$SinEscritorio
)
$ErrorActionPreference = "Stop"
$nombre = "Visor MG-50Li.lnk"
$destinos = @(Join-Path ([Environment]::GetFolderPath("Programs")) $nombre)
if (-not $SinEscritorio) {
    $destinos += Join-Path ([Environment]::GetFolderPath("Desktop")) $nombre
}
if ($Quitar) {
    foreach ($ruta in $destinos) { Remove-Item -LiteralPath $ruta -ErrorAction SilentlyContinue }
    Write-Host "Accesos directos quitados."
    return
}
$raiz = Split-Path -Parent $PSScriptRoot
$lanzador = Join-Path $PSScriptRoot "visor_app.ps1"
$icono = Join-Path $raiz "visor-3d\app\mg50li.ico"
$powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$shell = New-Object -ComObject WScript.Shell
foreach ($ruta in $destinos) {
    $acceso = $shell.CreateShortcut($ruta)
    $acceso.TargetPath = $powershell
    $acceso.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$lanzador`""
    $acceso.WorkingDirectory = $raiz
    $acceso.IconLocation = "$icono,0"
    $acceso.WindowStyle = 7  # minimizada: evita el destello de la consola
    $acceso.Description = "Visor 3D de la NUX MG-50Li (en vivo si está conectada)"
    $acceso.Save()
    Write-Host "Creado: $ruta"
}