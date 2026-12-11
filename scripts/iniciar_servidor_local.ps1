# Lanzador del servidor local de Escala (lo usa el acceso directo del escritorio).
#  1. Enciende el servicio de PostgreSQL si estuviera apagado.
#  2. Arranca la API (que también entrega la página) en una ventana minimizada.
#  3. Espera a que responda y abre http://localhost:8000 en el navegador.
# Para apagar Escala basta con cerrar la ventana "ESCALA - servidor".
# La API escucha en todas las interfaces, IPv4 e IPv6 (backend\servir.py), para que las laptops de la red local
# entren con http://<nombre-del-equipo>:8000. Con -SinNavegador (tarea al iniciar sesión)
# solo enciende el servidor, sin abrir el navegador ni mostrar avisos.

param([switch]$SinNavegador)

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Puerto = 8000
$UrlApp = "http://localhost:$Puerto"
$UrlSalud = "http://127.0.0.1:$Puerto/api/salud"
$Python = Join-Path $Raiz '.venv\Scripts\python.exe'
$Backend = Join-Path $Raiz 'backend'
$Dist = Join-Path $Raiz 'frontend\dist\index.html'

Add-Type -AssemblyName System.Windows.Forms
function Show-Aviso([string]$Texto) {
    if ($SinNavegador) { return }
    [System.Windows.Forms.MessageBox]::Show($Texto, 'Escala', 'OK', 'Warning') | Out-Null
}

function Test-Servidor {
    try {
        $r = Invoke-WebRequest -Uri $UrlSalud -UseBasicParsing -TimeoutSec 2
        return $r.StatusCode -eq 200
    } catch { return $false }
}

if (-not (Test-Path $Python) -or -not (Test-Path $Dist)) {
    Show-Aviso "Escala no está preparado todavía. Ejecuta primero configurar_servidor_local.bat en la carpeta del proyecto:`n$Raiz"
    exit 1
}

# Si ya está corriendo, solo se abre el navegador
if (Test-Servidor) {
    if (-not $SinNavegador) { Start-Process $UrlApp }
    exit 0
}

# 1. PostgreSQL
$Servicio = Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -eq $Servicio) {
    Show-Aviso 'No se encontró el servicio de PostgreSQL en este equipo. Instala PostgreSQL (incluye pgAdmin 4) y vuelve a intentarlo.'
    exit 1
}
if ($Servicio.Status -ne 'Running') {
    try {
        Start-Service -Name $Servicio.Name
    } catch {
        # Encender un servicio requiere permisos de administrador: Windows pedirá confirmación
        try {
            Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -WindowStyle Hidden `
                -ArgumentList '-NoProfile', '-Command', "Start-Service -Name '$($Servicio.Name)'"
        } catch {}
    }
    $Servicio.Refresh()
    try { $Servicio.WaitForStatus('Running', [TimeSpan]::FromSeconds(20)) } catch {}
    if ($Servicio.Status -ne 'Running') {
        Show-Aviso "No se pudo encender PostgreSQL ($($Servicio.Name)). Ábrelo desde Servicios de Windows o pgAdmin 4 e intenta de nuevo."
        exit 1
    }
}

# 2. API + página
$Comando = "title ESCALA - servidor (cierra esta ventana para apagar Escala) && `"$Python`" servir.py --puerto $Puerto"
Start-Process -FilePath 'cmd.exe' -ArgumentList '/k', $Comando -WorkingDirectory $Backend -WindowStyle Minimized

# 3. Esperar y abrir el navegador
$Limite = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $Limite) {
    if (Test-Servidor) {
        if (-not $SinNavegador) { Start-Process $UrlApp }
        exit 0
    }
    Start-Sleep -Milliseconds 700
}
Show-Aviso 'El servidor de Escala no respondió a tiempo. Revisa la ventana "ESCALA - servidor" para ver el error.'
exit 1
