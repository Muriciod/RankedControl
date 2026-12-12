param(
    [string]$Python = "python",
    [string]$Work = "$PSScriptRoot\build",
    [string]$Destination = "$PSScriptRoot\dist"
)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    & $Python -m PyInstaller --noconfirm --onefile --windowed --noupx --name RankedControl `
        --add-data "$PSScriptRoot\assets\ranks:assets/ranks" `
        --icon "$PSScriptRoot\ranked.ico" --distpath $Destination --workpath $Work --specpath $Work `
        "$PSScriptRoot\main.py"
    if ($LASTEXITCODE -ne 0) { throw "Falló la compilación de Ranked Control." }
} finally {
    Pop-Location
}
