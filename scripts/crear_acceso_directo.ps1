# Crea el acceso directo "Escala" en el escritorio del usuario actual.
$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Lanzador = Join-Path $PSScriptRoot 'iniciar_servidor_local.ps1'
$Icono = Join-Path $PSScriptRoot 'escala.ico'
$Python = Join-Path $Raiz '.venv\Scripts\python.exe'
$Png = Join-Path $Raiz 'frontend\public\icons\icon-192.png'

# Ícono .ico a partir del ícono de la app (los accesos directos no aceptan .png)
if (-not (Test-Path $Icono) -and (Test-Path $Python) -and (Test-Path $Png)) {
    & $Python -c "import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2], sizes=[(16,16),(32,32),(48,48),(64,64),(128,128)])" $Png $Icono
}

$Escritorio = [Environment]::GetFolderPath('Desktop')
$Ruta = Join-Path $Escritorio 'Escala.lnk'
$Shell = New-Object -ComObject WScript.Shell
$Acceso = $Shell.CreateShortcut($Ruta)
$Acceso.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$Acceso.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Lanzador`""
$Acceso.WorkingDirectory = $Raiz
$Acceso.Description = 'Inicia Escala (servidor local) y la abre en el navegador'
$Acceso.WindowStyle = 7
if (Test-Path $Icono) { $Acceso.IconLocation = "$Icono,0" }
$Acceso.Save()
Write-Host "Acceso directo creado: $Ruta"
