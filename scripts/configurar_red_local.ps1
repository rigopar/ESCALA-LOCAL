# Configuración única para que esta laptop sea el servidor de Escala en la red local.
# Pide permisos de administrador. Se puede volver a ejecutar sin problema.
#  1. Marca la red actual (Wi-Fi) como Privada: en una red Pública Windows bloquea las conexiones entrantes.
#  2. Abre el puerto 8000 (TCP) solo para redes privadas.
#  3. Evita que el equipo se suspenda conectado a la corriente (y al cerrar la tapa).
#  4. Tarea "Escala - servidor": enciende Escala al iniciar sesión, sin abrir el navegador.
#  5. Tarea "Escala - respaldo diario": respalda base de datos e imágenes todos los días.
#  6. Pone FRONTEND_URL=http://<este equipo>:8000 en backend\.env (enlaces de los correos).
#  7. Crea en para_clientes\ los accesos que se copian a las laptops cliente.

param([string]$UsuarioWindows = "$env:USERDOMAIN\$env:USERNAME")

$Principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    # Se relanza elevado, recordando el usuario que inició sesión (para las tareas programadas)
    Start-Process powershell.exe -Verb RunAs -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-UsuarioWindows', "`"$UsuarioWindows`"")
    exit
}

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Puerto = 8000
$PowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

function Write-Paso([string]$Texto) { Write-Host "`n== $Texto" -ForegroundColor Cyan }

try {
    # 1. Red privada (solo las redes con salida a internet, p. ej. el Wi-Fi; no los adaptadores virtuales)
    Write-Paso 'Red local como Privada'
    $Perfiles = Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -eq 'Internet' }
    foreach ($Perfil in $Perfiles) {
        if ($Perfil.NetworkCategory -ne 'Private') {
            Set-NetConnectionProfile -InterfaceIndex $Perfil.InterfaceIndex -NetworkCategory Private
        }
        Write-Host "  $($Perfil.Name) ($($Perfil.InterfaceAlias)): Privada"
    }

    # 2. Firewall
    Write-Paso "Firewall: puerto $Puerto abierto en redes privadas"
    Get-NetFirewallRule -DisplayName 'Escala (puerto 8000)' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName 'Escala (puerto 8000)' -Description 'Permite que las laptops de la red local usen Escala' `
        -Direction Inbound -Protocol TCP -LocalPort $Puerto -Action Allow -Profile Private | Out-Null
    Write-Host '  Regla "Escala (puerto 8000)" creada'

    # 3. Energía (solo conectado a la corriente)
    Write-Paso 'Energía: sin suspensión conectado a la corriente'
    powercfg /change standby-timeout-ac 0
    powercfg /change hibernate-timeout-ac 0
    powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0   # cerrar la tapa: no hacer nada
    powercfg /setactive SCHEME_CURRENT
    Write-Host '  Listo (con batería se conserva la configuración de siempre)'

    # 4 y 5. Tareas programadas, con el usuario normal (sin privilegios elevados)
    $Usuario = New-ScheduledTaskPrincipal -UserId $UsuarioWindows -LogonType Interactive -RunLevel Limited
    $Ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -ExecutionTimeLimit ([TimeSpan]::Zero)

    Write-Paso 'Tarea: encender Escala al iniciar sesión'
    $Lanzador = Join-Path $PSScriptRoot 'iniciar_servidor_local.ps1'
    $Accion = New-ScheduledTaskAction -Execute $PowerShell -WorkingDirectory $Raiz `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Lanzador`" -SinNavegador"
    $Disparador = New-ScheduledTaskTrigger -AtLogOn -User $UsuarioWindows
    $Disparador.Delay = 'PT30S'   # da tiempo a que se conecte el Wi-Fi
    Register-ScheduledTask -TaskName 'Escala - servidor' -Action $Accion -Trigger $Disparador -Principal $Usuario `
        -Settings $Ajustes -Description 'Enciende el servidor de Escala para la red local' -Force | Out-Null
    Write-Host "  Tarea 'Escala - servidor' registrada para $UsuarioWindows"

    Write-Paso 'Tarea: respaldo diario (14:00, o en cuanto se encienda si estaba apagada)'
    $Respaldo = Join-Path $PSScriptRoot 'respaldar_escala.ps1'
    $Accion = New-ScheduledTaskAction -Execute $PowerShell -WorkingDirectory $Raiz `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Respaldo`""
    $Disparador = New-ScheduledTaskTrigger -Daily -At '14:00'
    Register-ScheduledTask -TaskName 'Escala - respaldo diario' -Action $Accion -Trigger $Disparador -Principal $Usuario `
        -Settings $Ajustes -Description 'Respalda la base de datos y las imágenes de Escala' -Force | Out-Null
    Write-Host "  Respaldos en $(Join-Path $Raiz 'respaldos')"

    $Equipo = $env:COMPUTERNAME

    # 6. Enlaces de los correos de recuperación con el nombre de este equipo
    Write-Paso 'FRONTEND_URL en backend\.env'
    $Env = Join-Path $Raiz 'backend\.env'
    if (Test-Path $Env) {
        $Lineas = @(Get-Content $Env -Encoding utf8)
        $Nueva = "FRONTEND_URL=http://$($Equipo):$Puerto"
        if ($Lineas -match '^FRONTEND_URL=') { $Lineas = $Lineas -replace '^FRONTEND_URL=.*', $Nueva } else { $Lineas += $Nueva }
        [IO.File]::WriteAllLines($Env, [string[]]$Lineas, (New-Object Text.UTF8Encoding($false)))
        Write-Host "  $Nueva"
    }

    # 7. Accesos para las laptops cliente
    Write-Paso 'Accesos para las laptops cliente'
    $Ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
        $_.InterfaceIndex -in $Perfiles.InterfaceIndex -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -ExpandProperty IPAddress
    $Clientes = Join-Path $Raiz 'para_clientes'
    New-Item -ItemType Directory -Force -Path $Clientes | Out-Null
    Set-Content -Path (Join-Path $Clientes 'Escala.url') -Encoding ascii `
        -Value "[InternetShortcut]`r`nURL=http://$($Equipo):$Puerto/"
    foreach ($Ip in $Ips) {
        Set-Content -Path (Join-Path $Clientes "Escala ($Ip).url") -Encoding ascii `
            -Value "[InternetShortcut]`r`nURL=http://$($Ip):$Puerto/"
    }

    Write-Host "`n================================================================" -ForegroundColor Green
    Write-Host ' Servidor listo. Desde otra laptop en la MISMA red Wi-Fi abre:' -ForegroundColor Green
    Write-Host "   http://$($Equipo):$Puerto" -ForegroundColor Yellow
    foreach ($Ip in $Ips) { Write-Host "   http://$($Ip):$Puerto   (si el nombre no funciona)" -ForegroundColor Yellow }
    Write-Host " Copia la carpeta para_clientes a cada laptop (o al escritorio) y abre Escala.url" -ForegroundColor Green
    Write-Host '================================================================' -ForegroundColor Green
} catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "`nPresiona Enter para cerrar"
