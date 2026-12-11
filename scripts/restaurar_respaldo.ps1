# Restaura un respaldo de Escala (hecho con respaldar_escala.ps1) en este equipo.
# Úsalo en la laptop servidor DESPUÉS de configurar_servidor_local.bat, para traer los
# usuarios, análisis e imágenes de otro equipo.
#   - Sin parámetros usa el respaldo más reciente de la carpeta respaldos\.
#   - -Carpeta <ruta> para elegir otro.
# Reemplaza la base de datos "escala" y la carpeta datos_locales de este equipo.

param([string]$Carpeta)

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Env = Join-Path $Raiz 'backend\.env'

try {
    if (-not $Carpeta) {
        $Carpeta = Get-ChildItem (Join-Path $Raiz 'respaldos') -Directory -ErrorAction SilentlyContinue |
            Where-Object { Test-Path (Join-Path $_.FullName 'escala.dump') } |
            Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
        if (-not $Carpeta) { throw 'No hay respaldos en la carpeta respaldos\' }
    }
    $Dump = Join-Path $Carpeta 'escala.dump'
    $Zip = Join-Path $Carpeta 'datos_locales.zip'
    if (-not (Test-Path $Dump)) { throw "No existe $Dump" }

    Write-Host "Se restaurará el respaldo:`n  $Carpeta`nEsto REEMPLAZA la base de datos y las imágenes de este equipo." -ForegroundColor Yellow
    if ((Read-Host 'Escribe SI para continuar') -ne 'SI') { Write-Host 'Cancelado.'; exit 1 }

    # Escala no debe estar encendido mientras se restaura
    try {
        Invoke-WebRequest 'http://127.0.0.1:8000/api/salud' -UseBasicParsing -TimeoutSec 2 | Out-Null
        throw 'Escala está encendido en este equipo: cierra la ventana "ESCALA - servidor" y vuelve a intentar.'
    } catch [System.Net.WebException] { }

    $Linea = Get-Content $Env -Encoding utf8 | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
    $Url = ($Linea -split '=', 2)[1].Trim().Trim('"').Trim("'")
    if ($Url -notmatch '^postgres(?:ql)?(?:\+\w+)?://([^:@/]+)(?::([^@]*))?@([^:/]+)(?::(\d+))?/([^?]+)') {
        throw 'DATABASE_URL de backend\.env no tiene el formato esperado (¿ya corriste configurar_servidor_local.bat?)'
    }
    $Puerto = if ($Matches[4]) { $Matches[4] } else { '5432' }
    $PgRestore = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\pg_restore.exe' -ErrorAction SilentlyContinue |
        Sort-Object { [int]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
    if (-not $PgRestore) { throw 'No se encontró pg_restore.exe (PostgreSQL)' }

    Write-Host "`nRestaurando base de datos..."
    $env:PGPASSWORD = [Uri]::UnescapeDataString($Matches[2])
    & $PgRestore.FullName -h $Matches[3] -p $Puerto -U $Matches[1] -d $Matches[5] --clean --if-exists --no-owner --no-privileges $Dump
    $Codigo = $LASTEXITCODE
    Remove-Item Env:PGPASSWORD
    if ($Codigo -ne 0) { throw "pg_restore terminó con código $Codigo" }

    if (Test-Path $Zip) {
        Write-Host 'Restaurando imágenes...'
        $Datos = Join-Path $Raiz 'datos_locales'
        if (Test-Path $Datos) { Remove-Item $Datos -Recurse -Force }
        Expand-Archive -Path $Zip -DestinationPath $Datos
    }
    Write-Host "`nRespaldo restaurado. Ya puedes abrir Escala." -ForegroundColor Green
} catch {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "`nPresiona Enter para cerrar"
