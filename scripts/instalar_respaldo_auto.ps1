# Crea (o reemplaza) la tarea programada "NUX MG-50Li respaldo automatico": al iniciar
# sesión arranca respaldo_auto.ps1 en segundo plano. No necesita administrador.
# Quitarla: .\instalar_respaldo_auto.ps1 -Quitar
param(
    [string]$Respaldos = "$env:USERPROFILE\nux-mg50li\respaldo\mcp",
    [switch]$Quitar
)
$nombre = "NUX MG-50Li respaldo automatico"
if ($Quitar) {
    Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarea quitada."
    return
}
$script = Join-Path $PSScriptRoot "respaldo_auto.ps1"
$accion = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -Respaldos `"$Respaldos`""
$inicio = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $nombre -Action $accion -Trigger $inicio -Settings $ajustes `
    -Description "Respaldo completo de la MG-50Li al conectarla (solo lectura)" -Force | Out-Null
Start-ScheduledTask -TaskName $nombre
Write-Host "Tarea creada y en marcha. Registro: $Respaldos\auto_respaldo.log"
