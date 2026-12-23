# Actualizar el firmware de la MG-50Li con respaldo previo obligatorio.
# 1) Respalda por MIDI los 297 slots y los nombres de los IRs de usuario (solo lectura).
#    Si el respaldo falla o queda incompleto, se detiene y NO abre el actualizador.
# 2) Pide confirmar el export de NUX Audio (.mg50AllPreset con los IRs) y las fotos de
#    los ajustes globales, que el MIDI no puede leer.
# 3) Recién entonces abre "NUX Device Updater.exe". La pedalera se pone en modo DFU a mano
#    (A + B al encender), como dice la guía de NUX.
# Después de actualizar: Factory Reset, calibrar EXP y correr este script con -Revisar.
param(
    [string]$Mcp = (Split-Path -Parent $PSScriptRoot),
    [string]$Respaldos = "$env:USERPROFILE\nux-mg50li\respaldo\mcp",
    [string]$Firmware = "$env:USERPROFILE\nux-mg50li\firmware",
    [string]$Updater = "",
    [switch]$Revisar
)
$ErrorActionPreference = "Continue"
$env:NUX_BACKUP_DIR = $Respaldos
$env:NUX_DRIVER = "midi"
New-Item -ItemType Directory -Force -Path $Respaldos | Out-Null

if (Get-Process | Where-Object { $_.ProcessName -match 'nux ?audio|^reaper$' }) {
    Write-Host "Cierra NUX Audio y REAPER primero: pueden tomar los puertos MIDI." -ForegroundColor Yellow
    exit 1
}

if ($Revisar) {
    & uv --directory $Mcp run --no-sync python -m nux_mg50_mcp.cli firmware-check
    exit $LASTEXITCODE
}

Write-Host "Respaldando la pedalera antes del firmware (solo lectura, unos 10 s)..."
$salida = & uv --directory $Mcp run --no-sync python -m nux_mg50_mcp.cli firmware-prep
$codigo = $LASTEXITCODE
$salida | ForEach-Object { Write-Host $_ }
if ($codigo -ne 0) {
    Write-Host "El respaldo falló. NO actualices todavía." -ForegroundColor Red
    exit 1
}
$texto = ($salida | Out-String)
if ($texto -notmatch '"ok":\s*true') {
    Write-Host "No se confirmó el respaldo. NO actualices todavía." -ForegroundColor Red
    exit 1
}

if ($texto -notmatch '"ir_error":\s*null') {
    Write-Host "Ojo: no se pudo leer la lista de IRs de usuario. Anótalos a mano antes de seguir." -ForegroundColor Red
}
Write-Host ""
Write-Host "Respaldo por MIDI listo. Falta lo que el MIDI no lee:" -ForegroundColor Green
Write-Host "  1. NUX Audio > Export Preset > Select All: guarda el .mg50AllPreset en la carpeta"
Write-Host "     firmware\antes_* que aparece arriba (guarda los impulsos de los IRs)."
Write-Host "  2. Fotos de GLOBAL SETTING en la pedalera."
Write-Host "  3. Cierra NUX Audio."
$ok = Read-Host "Escribe LISTO cuando hayas hecho los 3 pasos (otra cosa cancela)"
if ($ok -ne "LISTO") {
    Write-Host "Cancelado. El respaldo por MIDI queda guardado." -ForegroundColor Yellow
    exit 1
}

if (-not $Updater) {
    $hallado = Get-ChildItem -Path $Firmware -Recurse -Filter "NUX Device Updater.exe" `
        -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($hallado) { $Updater = $hallado.FullName }
}
if (-not $Updater -or -not (Test-Path $Updater)) {
    Write-Host "No encontré NUX Device Updater.exe en $Firmware. Ábrelo a mano." -ForegroundColor Yellow
    exit 0
}
Write-Host "Abriendo $Updater"
Write-Host "Pon la pedalera en modo DFU: apágala, mantén A + B y enciéndela."
Start-Process -FilePath $Updater
Write-Host "Al terminar: Factory Reset, calibrar EXP y luego:"
Write-Host "  .\scripts\actualizar_firmware.ps1 -Revisar"
