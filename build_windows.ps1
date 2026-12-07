# Compila GlobTune para Windows (x64).
#
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1
#
# Deja en dist\:
#   GlobTune-<versión>\                     GlobTune.exe con todo lo que necesita al lado
#   GlobTune-<versión>-windows.zip          lo mismo comprimido (se descomprime y se abre, sin instalar)
#   GlobTune-<versión>-instalador.exe       instalador con accesos directos y desinstalador (Inno Setup 6)
#
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -SoloInstalador
#       rehace solo el instalador con la carpeta de dist\ que ya existe.
# Requisitos (una sola vez): Visual Studio Build Tools 2022 con «Desarrollo para el escritorio
# con C++» y Flutter en D:\android-tools\flutter (el mismo de showpdf).
# El número de versión sale de src\globtune\config.py (APP_VERSION): 1.2.3 → compilación 10203.

param(
    [int]$NumeroCompilacion = 0,
    [switch]$SoloInstalador
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$raiz = $PSScriptRoot
Set-Location $raiz

$herramientas = "D:\android-tools"
$env:PUB_CACHE = "$herramientas\pub-cache"
$env:PATH = "$herramientas\flutter\bin;$env:PATH"
$env:PYTHONUTF8 = "1"
$flet = "$raiz\.venv\Scripts\flet.exe"

$version = (Select-String -Path "$raiz\src\globtune\config.py" -Pattern '^APP_VERSION = "(.+)"').Matches[0].Groups[1].Value
$partes = @($version.Split(".") | ForEach-Object { [int]$_ }) + @(0, 0, 0)
if ($NumeroCompilacion -le 0) { $NumeroCompilacion = $partes[0] * 10000 + $partes[1] * 100 + $partes[2] }
Write-Host "== GlobTune $version (compilacion $NumeroCompilacion) ==" -ForegroundColor Cyan

$carpeta = "$raiz\dist\GlobTune-$version"

function Crear-Instalador {
    # 5. Instalador con Inno Setup 6 (instalado para el usuario o para todos).
    $iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) {
        Write-Host "No se encontro Inno Setup 6: no se genera el instalador (winget install JRSoftware.InnoSetup)." `
            -ForegroundColor Yellow
        return
    }
    $exe = Get-ChildItem "$carpeta\*.exe" | Select-Object -First 1
    if (-not $exe) { throw "No hay un .exe en $carpeta (falta compilar)." }
    Write-Host "-> Inno Setup" -ForegroundColor Cyan
    & $iscc /Q "/DVersion=$version" "/DOrigen=$carpeta" "/DExe=$($exe.Name)" "/DSalida=$raiz\dist" `
        "$raiz\instalador\GlobTune.iss" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup fallo (codigo $LASTEXITCODE)." }
    $instalador = Get-Item "$raiz\dist\GlobTune-$version-instalador.exe"
    Write-Host ("   {0} ({1:N1} MB)" -f $instalador.Name, ($instalador.Length / 1MB)) -ForegroundColor Green
}

if ($SoloInstalador) {
    Crear-Instalador
    Write-Host "Listo: carpeta dist\" -ForegroundColor Green
    return
}

# 0. Flutter necesita crear enlaces simbólicos para compilar con plugins: Modo de programador de Windows
#    activado o esta consola abierta como administrador.
$modoProgramador = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock" `
    -Name AllowDevelopmentWithoutDevLicense -ErrorAction SilentlyContinue
$administrador = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $administrador -and (-not $modoProgramador -or $modoProgramador.AllowDevelopmentWithoutDevLicense -ne 1)) {
    Write-Host "Falta activar el Modo de programador de Windows (lo pide Flutter para compilar):" -ForegroundColor Yellow
    Write-Host "  Configuracion > Sistema > Para programadores > Modo de programador: Activado" -ForegroundColor Yellow
    Write-Host "  (o abre PowerShell como administrador y vuelve a ejecutar este script)" -ForegroundColor Yellow
    Start-Process "ms-settings:developers"
    throw "Activa el Modo de programador y vuelve a ejecutar build_windows.ps1."
}

# 1. El ícono del ejecutable sale de src\assets\icon.png: si falta, se genera desde arte\logo.svg.
if (-not (Test-Path "$raiz\src\assets\icon.png")) {
    & "$raiz\.venv\Scripts\python.exe" "$raiz\arte\generar_arte.py" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "No se pudo generar el icono." }
}

# 2. El Flutter de D:\android-tools se instaló para Android: hay que habilitarle el escritorio Windows
#    (no cambia nada si ya lo está).
& "$herramientas\flutter\bin\flutter.bat" config --enable-windows-desktop | Out-Host
if ($LASTEXITCODE -ne 0) { throw "No se pudo habilitar Windows en Flutter." }

# 3. flet build windows: Flutter + Python embebido + dependencias del pyproject.toml.
#    Python 3.12, el mismo del .venv con el que se prueba: sin esto Flet empaqueta el último (3.14) y
#    python-rtmidi no tiene versión compilada para él (pip intenta compilarlo y se queda colgado).
$pythonEmbebido = "3.12"
Write-Host "-> flet build windows (Python $pythonEmbebido)" -ForegroundColor Cyan
$argumentos = @("build", "windows", "--yes", "--skip-flutter-doctor", "--no-rich-output",
                "--python-version", $pythonEmbebido,
                "--build-version", $version, "--build-number", $NumeroCompilacion,
                "--compile-app", "--compile-packages")
& $flet @argumentos | Out-Host
if ($LASTEXITCODE -ne 0) { throw "flet build windows fallo (codigo $LASTEXITCODE)." }

$salida = "$raiz\build\windows"
$exe = Get-ChildItem "$salida\*.exe" | Select-Object -First 1
if (-not $exe) { throw "No se encontro el .exe en build\windows." }

# 4. Carpeta lista para copiar y su ZIP.
New-Item -ItemType Directory -Force "$raiz\dist" | Out-Null
if (Test-Path $carpeta) { Remove-Item -Recurse -Force $carpeta }
Copy-Item $salida $carpeta -Recurse
# Avisos de licencias de los componentes de terceros (los mismos de Ajustes > Acerca de).
$avisos = "import sys; sys.path.insert(0, r'$raiz\src'); from globtune.licencias import texto; " +
          "open(r'$carpeta\LICENCIAS-TERCEROS.txt', 'w', encoding='utf-8').write(texto())"
& "$raiz\.venv\Scripts\python.exe" -c $avisos
if ($LASTEXITCODE -ne 0) { throw "No se pudieron escribir los avisos de licencias." }
$zip = "$raiz\dist\GlobTune-$version-windows.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path "$carpeta\*" -DestinationPath $zip
$megas = (Get-ChildItem $carpeta -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("   {0}\{1} ({2:N0} MB)" -f (Split-Path $carpeta -Leaf), $exe.Name, $megas) -ForegroundColor Green
Write-Host ("   {0} ({1:N1} MB)" -f (Split-Path $zip -Leaf), ((Get-Item $zip).Length / 1MB)) -ForegroundColor Green
Crear-Instalador
Write-Host "Listo: carpeta dist\" -ForegroundColor Green
