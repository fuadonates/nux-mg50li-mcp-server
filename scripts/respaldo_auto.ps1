# Vigila la MG-50Li y la respalda completa (solo lectura) cada vez que se conecta.
# Deja full_*.json, cambios_*.md y auto_respaldo.log en la carpeta de respaldos.
# Lo lanza la tarea programada que crea instalar_respaldo_auto.ps1.
param(
    [string]$Mcp = (Split-Path -Parent $PSScriptRoot),
    [string]$Respaldos = "$env:USERPROFILE\nux-mg50li\respaldo\mcp"
)
$env:NUX_BACKUP_DIR = $Respaldos
$env:NUX_DRIVER = "midi"
# --no-sync: usa el venv que ya usa el MCP, sin instalar ni quitar paquetes
# Errores de arranque (por ejemplo uv fuera del PATH) quedan en auto_respaldo_errores.log
New-Item -ItemType Directory -Force -Path $Respaldos | Out-Null
# python -m y no el lanzador nux-mg50.exe: si el vigilante tuviera abierto ese .exe,
# el "uv run" del conector no podría reinstalarlo tras un cambio de código (os error 32)
# y el conector MCP no arrancaría.
& uv --directory $Mcp run --no-sync python -m nux_mg50_mcp.cli auto-backup --watch 2>> "$Respaldos\auto_respaldo_errores.log"
