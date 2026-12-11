# Respaldo de Escala: base de datos (pg_dump) + imágenes guardadas (datos_locales).
# Lo ejecuta a diario la tarea programada "Escala - respaldo diario"; también puede correrse a mano.
# Cada respaldo queda en respaldos\AAAA-MM-DD_HHmm y se conservan los 14 más recientes.
# Para restaurar la base:  pg_restore -U postgres -d escala --clean --if-exists escala.dump

param([int]$Conservar = 14)

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Env = Join-Path $Raiz 'backend\.env'
$Destino = Join-Path $Raiz 'respaldos'
$Bitacora = Join-Path $Destino 'respaldos.log'
New-Item -ItemType Directory -Force -Path $Destino | Out-Null

function Write-Bitacora([string]$Texto) {
    $Linea = "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $Texto
    Add-Content -Path $Bitacora -Value $Linea -Encoding utf8
    Write-Host $Linea
}

try {
    # DATABASE_URL=postgresql[+driver]://usuario:contraseña@host:puerto/base
    $Linea = Get-Content $Env -Encoding utf8 | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
    if (-not $Linea) { throw 'No hay DATABASE_URL en backend\.env' }
    $Url = ($Linea -split '=', 2)[1].Trim().Trim('"').Trim("'")
    if ($Url -notmatch '^postgres(?:ql)?(?:\+\w+)?://([^:@/]+)(?::([^@]*))?@([^:/]+)(?::(\d+))?/([^?]+)') {
        throw 'DATABASE_URL no tiene el formato esperado'
    }
    $Usuario = $Matches[1]
    $Clave = [Uri]::UnescapeDataString($Matches[2])
    $Servidor = $Matches[3]
    $Puerto = if ($Matches[4]) { $Matches[4] } else { '5432' }
    $Base = $Matches[5]

    $PgDump = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\pg_dump.exe' -ErrorAction SilentlyContinue |
        Sort-Object { [int]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
    if (-not $PgDump) { throw 'No se encontró pg_dump.exe (PostgreSQL)' }

    $Carpeta = Join-Path $Destino (Get-Date -Format 'yyyy-MM-dd_HHmm')
    New-Item -ItemType Directory -Force -Path $Carpeta | Out-Null

    # 1. Base de datos (formato personalizado, comprimido)
    $env:PGPASSWORD = $Clave
    & $PgDump.FullName -h $Servidor -p $Puerto -U $Usuario -d $Base -Fc -f (Join-Path $Carpeta 'escala.dump')
    if ($LASTEXITCODE -ne 0) { throw "pg_dump terminó con código $LASTEXITCODE" }
    Remove-Item Env:PGPASSWORD

    # 2. Imágenes y archivos guardados por la app
    $Datos = Join-Path $Raiz 'datos_locales'
    if (Test-Path $Datos) {
        Compress-Archive -Path (Join-Path $Datos '*') -DestinationPath (Join-Path $Carpeta 'datos_locales.zip') -Force
    }

    # 3. Rotación
    Get-ChildItem $Destino -Directory | Sort-Object Name -Descending | Select-Object -Skip $Conservar |
        Remove-Item -Recurse -Force

    Write-Bitacora "OK  $Carpeta"
    exit 0
} catch {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Write-Bitacora "ERROR  $($_.Exception.Message)"
    exit 1
}
