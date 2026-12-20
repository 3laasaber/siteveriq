# Puts the project in its place on this computer, then lets its own script do the rest.
$ErrorActionPreference = "Stop"
$target = if ($env:IRONEYE_HOME) { $env:IRONEYE_HOME } else { Join-Path $env:USERPROFILE "IronEye" }
if (Test-Path $target) {
    if (-not (Test-Path "$target\windows\ironeye.ps1")) { Write-Host "$target exists and is not IronEye. Set IRONEYE_HOME to another folder." -ForegroundColor Red; exit 1 }
    Write-Host "Using the project that is already in $target"
} else {
    Write-Host "Copying the project to $target"
    & robocopy "$PSScriptRoot\IronEye" $target /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { Write-Host "The project could not be copied." -ForegroundColor Red; exit 1 }
}
& powershell -NoProfile -ExecutionPolicy Bypass -File "$target\windows\ironeye.ps1" setup -File $PSScriptRoot @args
exit $LASTEXITCODE
