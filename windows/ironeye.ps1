# One script behind every file in this folder:
#   setup [transfer folder] | start | stop | update | status | backup | restore [file] | export [folder] | model [name]
#   demo | demo-stop | demo-reset | share | share-stop
# linux/ironeye.sh does the same on Linux. Optional settings live in deploy/local/.env (see .env.example there).
param([Parameter(Mandatory = $true)][string]$Command, [string]$File = "", [switch]$Yes, [switch]$NoImages)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Local = Join-Path $Root "deploy\local"
$ComposeFile = Join-Path $Local "compose.yaml"
$EnvFile = Join-Path $Local ".env"
$BackupDir = Join-Path $Root "backups"

function Get-Setting($name, $default) {
    $value = [Environment]::GetEnvironmentVariable($name)
    if (-not $value -and (Test-Path $EnvFile)) {
        $line = Get-Content $EnvFile | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -Last 1
        if ($line) { $value = ($line -split "=", 2)[1].Trim().Trim('"') }
    }
    if ($value) { return $value } else { return $default }
}
$Model = Get-Setting "SITEVERIQ_OLLAMA_MODEL" "gemma3:4b"
$AgentModel = Get-Setting "SITEVERIQ_AGENT_MODEL" "qwen3-vl:4b-instruct"
$Prefix = Get-Setting "IRONEYE_PREFIX" "ironeye"
$AppUrl = "http://localhost:" + (Get-Setting "IRONEYE_PORT" "3000")
$DemoUrl = "http://localhost:" + (Get-Setting "IRONEYE_DEMO_PORT" "3100")
# The older builder is the reliable one on slow connections. Set DOCKER_BUILDKIT=1 to use the newer one.
if (-not $env:DOCKER_BUILDKIT) { $env:DOCKER_BUILDKIT = "0"; $env:COMPOSE_DOCKER_CLI_BUILD = "0" }

function Say($text, $color = "Cyan") { Write-Host "`n$text" -ForegroundColor $color }
function Fail($text) { Write-Host "`n$text" -ForegroundColor Red; exit 1 }
function Compose {
    & docker compose -f $ComposeFile @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed (code $LASTEXITCODE)" }
}
function Confirm-Step($question) {
    if ($Yes) { return $true }
    return (Read-Host "$question  Type YES to continue") -ceq "YES"
}

function Test-Docker {
    $old = $ErrorActionPreference; $ErrorActionPreference = "SilentlyContinue"
    & docker info *> $null
    $ok = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $old
    return $ok
}

function Start-DockerDesktop {
    if (Test-Docker) { return }
    $exe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $exe)) { Fail "Docker Desktop is not installed. Run 'Setup IronEye' first." }
    Say "Starting Docker Desktop. This can take a minute or two."
    Start-Process $exe
    for ($i = 0; $i -lt 90; $i++) { Start-Sleep 2; if (Test-Docker) { return } }
    Fail "Docker Desktop did not start. Open it, wait for it to be ready, then try again."
}

function Test-Image($name) { return [bool](& docker images -q $name) }

# Runs docker quietly and says whether it worked.
function Test-Run {
    $old = $ErrorActionPreference; $ErrorActionPreference = "SilentlyContinue"
    & docker @args *> $null
    $ok = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $old
    return $ok
}

function Initialize-Setup {
    if (-not (Test-Path $EnvFile)) { Copy-Item (Join-Path $Local ".env.example") $EnvFile }
    & docker volume create "$Prefix-ollama" | Out-Null
    Set-Limits
}

# Limits that fit this computer: Docker refuses to start a service that asks for more processors than there are.
function Set-Limits {
    $cpus = [int](& docker info --format "{{.NCPU}}"); $gb = [double](& docker info --format "{{.MemTotal}}") / 1GB
    $c = [Globalization.CultureInfo]::InvariantCulture
    $limits = @{
        IRONEYE_APP_CPUS = [Math]::Min(3, $cpus).ToString("0.0", $c)
        IRONEYE_DEMO_CPUS = [Math]::Min(2, $cpus).ToString("0.0", $c)
        IRONEYE_AI_CPUS = [Math]::Max(1, $cpus - 1).ToString("0.0", $c)  # whole processors: a fraction makes the model slower
        IRONEYE_AI_MEMORY = "$([int][Math]::Max(4500, $gb * 1024 * 0.6))m"
    }
    foreach ($k in $limits.Keys) { if (-not (Get-Setting $k "")) { [Environment]::SetEnvironmentVariable($k, $limits[$k]) } }
}

# IRONEYE_GPU in deploy/local/.env: auto (default), on, off
function Test-Gpu {
    $want = (Get-Setting "IRONEYE_GPU" "auto").ToLower()
    if ($want -eq "off") { return $false }
    return (Test-Run run --rm --network none --gpus all --entrypoint nvidia-smi ollama/ollama:latest)
}

function Start-Ai {
    if ((Get-Setting "IRONEYE_AI" "on").ToLower() -eq "off") { Say "The local AI model is switched off in deploy/local/.env."; return }
    # The app works without the model, so a slow or failed download never stops anything else.
    if (-not (Test-Image "ollama/ollama:latest")) {
        Say "Downloading the free local AI engine (about 3.4 GB, one time only). IronEye already works in the meantime."
        & docker pull ollama/ollama:latest
        if ($LASTEXITCODE -ne 0) { Write-Host "Not downloaded. Run 'Start IronEye' again later to retry." -ForegroundColor Yellow; return }
    }
    if (-not (Invoke-Model has $Model)) {
        Say "Downloading the free AI model $Model (one time only)."
        if (-not (Invoke-Model pull $Model)) { Write-Host "The model was not downloaded. The app works; the assistant uses its built-in answers." -ForegroundColor Yellow }
    }
    if ((Get-Setting "SITEVERIQ_AGENT_PROVIDER" "ollama") -eq "ollama" -and -not (Invoke-Model has $AgentModel)) {
        Say "Downloading the free AI model that leads the scans, $AgentModel (about 3.3 GB, one time only)."
        if (-not (Invoke-Model pull $AgentModel)) { Write-Host "Not downloaded. The other scans work; run 'Start IronEye' again to retry." -ForegroundColor Yellow }
    }
    if (Test-Gpu) {
        if (Test-Run compose -f $ComposeFile -f (Join-Path $Local "compose.gpu.yaml") up -d ollama) { Say "AI model: $Model, on the graphics card where it fits."; return }
        Write-Host "The graphics card could not be used. The model runs on the processor." -ForegroundColor Yellow
    }
    Compose up -d ollama
    Say "AI model: $Model, on the processor."
}

# The running model container has no internet access, so a short-lived one looks after the downloaded models.
function Invoke-Model($action, $name) {
    # The fixed name allows one download at a time: two would write to the same files.
    $only = @(); if ($action -eq "pull") {
        $only = @("--name", "$Prefix-model-download")
        if (& docker ps -q --filter "name=^$Prefix-model-download$") { Write-Host "Another window is already downloading a model. Wait for it to finish."; return $false }
    }
    & docker run --rm @only -v "${Prefix}-ollama:/root/.ollama" -v "$(Join-Path $Local 'model.sh'):/model.sh:ro" --entrypoint bash ollama/ollama:latest /model.sh $action $name | Out-Host
    return $LASTEXITCODE -eq 0
}

function Wait-Url($url, $seconds) {
    for ($i = 0; $i -lt $seconds; $i += 2) {
        try { if ((Invoke-WebRequest "$url/api/health" -UseBasicParsing -TimeoutSec 4).StatusCode -eq 200) { return $true } }
        catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 401) { return $true } }
        Start-Sleep 2
    }
    return $false
}

function Save-Backup {
    Compose exec -T app python -m siteveriq.backup create /backups --keep 7
    New-Item -ItemType Directory -Force $BackupDir | Out-Null
    $name = (& docker compose -f $ComposeFile exec -T app sh -c "ls -1 /backups/ironeye-*.tar.gz | tail -1 | xargs basename").Trim()
    & docker cp "$(& docker compose -f $ComposeFile ps -q app):/backups/$name" (Join-Path $BackupDir $name)
    if ($LASTEXITCODE -ne 0) { throw "The backup could not be copied to $BackupDir" }
    Get-ChildItem $BackupDir -Filter "ironeye-*.tar.gz" | Sort-Object Name -Descending | Select-Object -Skip 7 | Remove-Item
    return Join-Path $BackupDir $name
}

function Start-App {
    Start-DockerDesktop
    Initialize-Setup
    if (-not (Test-Image "ironeye-app")) { Say "First start: building the app. This takes several minutes."; Compose build app }
    Compose up -d app
    Say "Waiting for IronEye to be ready."
    if (-not (Wait-Url $AppUrl 150)) { Fail "IronEye did not become ready. See: docker compose -f deploy/local/compose.yaml logs app" }
    Say "IronEye is ready: $AppUrl" "Green"
    if (-not $Yes) { Start-Process $AppUrl }
    Start-Ai
}

function Start-Demo {
    Start-DockerDesktop
    Initialize-Setup
    if (-not (Test-Image "ironeye-app")) { Compose build app }
    if (-not (Test-Image "ironeye-demo")) { Compose --profile demo build demo }
    Compose --profile demo up -d demo
    Say "Waiting for the demo. The first start runs a real scan of the test shop and takes about a minute."
    if (-not (Wait-Url $DemoUrl 300)) { Fail "The demo did not become ready. See: docker compose -f deploy/local/compose.yaml logs demo" }
}

function Show-DemoAccount {
    Write-Host "Demo accounts (they exist only in the demo):"
    & docker compose -f $ComposeFile --profile demo exec -T demo cat /data/demo-credentials.txt
}

function Stop-Share {
    & docker compose -f $ComposeFile --profile share rm -s -f tunnel
    "DEMO_PUBLIC_URL", "DEMO_GATE_PASSWORD", "DEMO_COOKIE_SECURE" | ForEach-Object { Remove-Item "env:$_" -ErrorAction SilentlyContinue }
    if (& docker compose -f $ComposeFile --profile demo ps -q demo) { Compose --profile demo up -d demo }  # back to the private settings
    Say "The public address is closed." "Green"
}

# Everything that is needed on another computer, in one folder: project, settings, volumes, models and Docker images.
function Export-All {
    Start-DockerDesktop
    Initialize-Setup
    if (-not (Test-Image "ironeye-app")) { Fail "The app was never built here, so there is nothing to move." }
    $parent = $File
    if (-not $parent -and -not $Yes) { $parent = Read-Host "Folder or drive to save to, for example E:\ (Enter: the Desktop)" }
    if (-not $parent) { $parent = [Environment]::GetFolderPath("Desktop") }
    if (-not (Test-Path $parent)) { Fail "There is no folder $parent" }
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot((Resolve-Path $parent).ProviderPath))
    if ($drive.DriveFormat -eq "FAT32") { Fail "$($drive.Name) is FAT32, which cannot hold files over 4 GB. Format it as exFAT or NTFS, or choose another drive." }
    $images = @("ironeye-app", "ironeye-demo", "ollama/ollama:latest", "cloudflare/cloudflared:latest") | Where-Object { Test-Image $_ }
    if ((Get-Setting "IRONEYE_AI" "on").ToLower() -eq "off") { $images = $images | Where-Object { $_ -notlike "ollama/*" } }
    $need = 5GB + $(if ($NoImages) { 0 } else { 14GB })
    if ($drive.AvailableFreeSpace -lt $need) { Fail "$($drive.Name) needs about $([int]($need / 1GB)) GB free and has $([int]($drive.AvailableFreeSpace / 1GB)) GB." }
    $out = Join-Path (Resolve-Path $parent).ProviderPath "IronEye-Transfer-$(Get-Date -Format yyyyMMdd-HHmmss)"
    New-Item -ItemType Directory "$out\data", "$out\settings" | Out-Null

    $running = @(& docker compose -f $ComposeFile --profile demo ps --services --status running)
    Say "Stopping the services, so that nothing changes while it is copied."
    Compose --profile demo --profile share stop
    try {
        & docker run --rm --network none --user 0 -v "${Prefix}-data:/v/data" -v "${Prefix}-backups:/v/backups" -v "${Prefix}-demo-data:/v/demo" `
            -v "${Prefix}-ollama:/v/models" -v "${out}:/move" -v "$(Join-Path $Local 'transfer.sh'):/transfer.sh:ro" ironeye-app bash /transfer.sh pack
        if ($LASTEXITCODE -ne 0) { throw "The data could not be copied. The original is unchanged." }
    }
    finally { if ($running) { Compose --profile demo up -d --no-recreate @running } }

    Say "Copying the project and its settings."
    & robocopy $Root "$out\IronEye" /E /XJ /XD node_modules .venv .next __pycache__ .pytest_cache test-results playwright-report /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "The project folder could not be copied (robocopy $LASTEXITCODE)." }
    Copy-Item $EnvFile "$out\settings\local.env"
    Copy-Item "$Root\windows\transfer\*" $out
    if (-not $NoImages) {
        Say "Saving the Docker images, so the other computer needs no downloads. This is the long part."
        & docker save -o "$out\images.part" @images
        if ($LASTEXITCODE -ne 0) { throw "The images could not be saved." }
        Move-Item "$out\images.part" "$out\images.tar"
    }
    $size = (Get-ChildItem $out -Recurse -File -Force | Measure-Object Length -Sum).Sum / 1GB
    Say ("Ready: $out ({0:N1} GB)" -f $size) "Green"
    Get-Content "$out\data\rows.txt" | Where-Object { $_ -match "^data (users|orgs|runs|findings|domains) " }
    Write-Host "Copy the whole folder to the other computer, then open 'Setup IronEye' inside it (Linux: bash setup.sh)."
    Write-Host "It holds accounts, password hashes and any API key in your settings. Keep it private, and delete it after the move." -ForegroundColor Yellow
}

function Import-All($from) {
    $from = (Resolve-Path $from).ProviderPath
    if (-not (Test-Path "$from\data\complete.txt")) { Fail "$from is not a finished transfer folder." }
    if (Test-Path "$from\images.tar") {
        Say "Loading the Docker images. This takes several minutes."
        & docker load -i "$from\images.tar"
        if ($LASTEXITCODE -ne 0) { Fail "The images are damaged. Copy the transfer folder again." }
    }
    $same = (Test-Path $EnvFile) -and (Test-Path "$from\settings\local.env") -and ((Get-FileHash $EnvFile).Hash -eq (Get-FileHash "$from\settings\local.env").Hash)
    if ((Test-Path "$from\settings\local.env") -and -not $same) {
        if (Test-Path $EnvFile) { Move-Item $EnvFile "$EnvFile.$(Get-Date -Format yyyyMMdd-HHmmss)" }
        Copy-Item "$from\settings\local.env" $EnvFile
    }
    Initialize-Setup
    if (-not (Test-Image "ironeye-app")) { Say "Building the app."; Compose build app }
    if (-not (Test-Image "ironeye-demo")) { Compose --profile demo build demo }
    $used = @(& docker volume ls -q --filter "name=^${Prefix}-data$")
    if ($used) {
        if (-not (Confirm-Step "IronEye already has data on this computer. The transferred data replaces it. The current data is backed up first.")) { Fail "Nothing was changed." }
        Compose up -d app
        if (-not (Wait-Url $AppUrl 150)) { Fail "The current data could not be backed up. Nothing was changed." }
        Write-Host (Save-Backup)
    }
    Compose --profile demo create --no-build app demo  # creates the volumes on a new computer
    Compose --profile demo --profile share down
    & docker run --rm --network none --user 0 -v "${Prefix}-data:/v/data" -v "${Prefix}-backups:/v/backups" -v "${Prefix}-demo-data:/v/demo" `
        -v "${Prefix}-ollama:/v/models" -v "${from}:/move:ro" -v "$(Join-Path $Local 'transfer.sh'):/transfer.sh:ro" ironeye-app bash /transfer.sh unpack
    $arrived = $LASTEXITCODE -eq 0
    if (-not $arrived -and $used) { Compose up -d app }
    if (-not $arrived) { Fail "The transfer did not finish. Copy the folder again and repeat Setup. The old computer still has everything." }
    Say "Everything arrived." "Green"
}

function Install-Docker {
    if (Test-Path (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe")) { return }
    Say "IronEye needs Docker Desktop, which is free for personal use, education and small businesses."
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail "Install it from https://www.docker.com/products/docker-desktop/ then run Setup again." }
    if (-not (Confirm-Step "Install Docker Desktop from Docker Inc. now (about 600 MB)? Windows will ask for permission.")) { Fail "Install Docker Desktop, then run Setup again." }
    & winget install --id Docker.DockerDesktop -e --source winget
    if ($LASTEXITCODE -ne 0) { Fail "Docker Desktop was not installed. Install it by hand, then run Setup again." }
    Say "Restart Windows, open Docker Desktop once and accept its terms, then run Setup again." "Yellow"
    exit 0
}

switch ($Command) {
    "setup" {
        Install-Docker
        Start-DockerDesktop
        if ($File) { Import-All $File }
        Initialize-Setup
        Start-App
        if (-not (Test-Image "ironeye-demo")) { Compose --profile demo build demo }
        Say "Setup is complete. Daily use: the files in $PSScriptRoot" "Green"
    }
    "export" { Export-All }
    "model" {
        Start-DockerDesktop
        Initialize-Setup
        if (-not (Test-Image "ollama/ollama:latest")) { Fail "Run 'Start IronEye' first: it downloads the AI engine." }
        Write-Host "Installed models:"; [void](Invoke-Model list "")
        if (-not $File) { $File = Read-Host "Name of a model to download from ollama.com/library, for example qwen3:4b (Enter: none)" }
        if (-not $File) { break }
        if (-not (Invoke-Model pull $File)) { Fail "The model was not downloaded." }
        Say "Downloaded $File. Choose it in IronEye: Settings, Assistant model." "Green"
    }
    "start" { Start-App }
    "stop" {
        if (-not (Test-Docker)) { Say "Docker is not running, so IronEye is already stopped."; break }
        Compose --profile demo --profile share down
        Say "IronEye is stopped. Your data is kept." "Green"
    }
    "update" {
        Start-DockerDesktop
        Initialize-Setup
        if (& docker compose -f $ComposeFile ps -q app) { Say "Backing up first."; Write-Host (Save-Backup) }
        Say "Rebuilding from this folder."
        Compose build app
        Compose --profile demo build demo
        if (& docker compose -f $ComposeFile --profile demo ps -q demo) { Compose --profile demo up -d demo }
        Start-App
    }
    "backup" {
        Start-DockerDesktop
        $saved = Save-Backup
        Say "Backup saved: $($saved | Select-Object -Last 1)" "Green"
        Write-Host "It holds account data and password hashes. Keep it private."
    }
    "restore" {
        Start-DockerDesktop
        Initialize-Setup
        if (-not $File) {
            $all = @(Get-ChildItem $BackupDir -Filter "ironeye-*.tar.gz" -ErrorAction SilentlyContinue | Sort-Object Name -Descending)
            if (-not $all) { Fail "No backup found in $BackupDir" }
            for ($i = 0; $i -lt $all.Count; $i++) { Write-Host "  $($i + 1)) $($all[$i].Name)" }
            $pick = if ($Yes) { 1 } else { [int](Read-Host "Number of the backup to restore") }
            if ($pick -lt 1 -or $pick -gt $all.Count) { Fail "No such backup." }
            $File = $all[$pick - 1].FullName
        }
        $File = (Resolve-Path $File).Path
        if (-not (Confirm-Step "This replaces the current data with $(Split-Path $File -Leaf). The current data is backed up first.")) { Say "Nothing was changed."; break }
        if (& docker compose -f $ComposeFile ps -q app) { Say "Backing up the current data first."; Write-Host (Save-Backup) }
        Compose stop app
        & docker run --rm -v "${Prefix}-data:/data" -v "$(Split-Path $File -Parent):/in:ro" -v "$(Join-Path $Local 'restore.sh'):/restore.sh:ro" ironeye-app bash /restore.sh (Split-Path $File -Leaf)
        $ok = $LASTEXITCODE -eq 0
        Compose up -d app
        if (-not $ok) { Fail "The restore failed. The earlier data was not replaced." }
        if (-not (Wait-Url $AppUrl 150)) { Fail "The data is restored, but IronEye did not become ready." }
        Say "Restored: $(Split-Path $File -Leaf)" "Green"
    }
    "demo" {
        Start-Demo
        Say "The demo is ready: $DemoUrl/demo" "Green"
        Show-DemoAccount
        if (-not $Yes) { Start-Process "$DemoUrl/demo" }
        Start-Ai
    }
    "demo-stop" {
        Compose --profile demo --profile share rm -s -f demo tunnel
        Say "The demo is stopped. The main app was not touched." "Green"
    }
    "demo-reset" {
        if (-not (Confirm-Step "This deletes the demo data and builds it again. The main app is not touched.")) { Say "Nothing was changed."; break }
        Compose --profile demo --profile share rm -s -f demo tunnel
        & docker volume rm "${Prefix}-demo-data" | Out-Null
        Start-Demo
        Say "The demo is fresh: $DemoUrl/demo" "Green"
        Show-DemoAccount
    }
    "share" {
        Write-Host "This opens the DEMO to the internet at a temporary Cloudflare address, until you stop it."
        Write-Host "Visitors need a password. The main app, its database and the AI model are not reachable."
        if (-not (Confirm-Step "Open the demo to the internet now?")) { Say "Nothing was opened."; break }
        $bytes = New-Object byte[] 12
        [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $env:DEMO_GATE_PASSWORD = ([BitConverter]::ToString($bytes) -replace "-", "").ToLower()
        # The password is in place before any address exists.
        Start-Demo
        $gate = 0
        try { $gate = [int](Invoke-WebRequest "$DemoUrl/" -UseBasicParsing -TimeoutSec 10).StatusCode }
        catch { if ($_.Exception.Response) { $gate = [int]$_.Exception.Response.StatusCode } }
        if ($gate -ne 401) { Fail "The password gate is not active (code $gate). Nothing was opened." }
        Compose --profile demo --profile share up -d --no-deps tunnel
        $url = $null
        for ($i = 0; $i -lt 30 -and -not $url; $i++) {
            Start-Sleep 2
            $old = $ErrorActionPreference; $ErrorActionPreference = "SilentlyContinue"
            $log = (& docker compose -f $ComposeFile --profile share logs tunnel 2>&1 | Out-String)
            $ErrorActionPreference = $old
            if ($log -match "https://[a-z0-9-]+\.trycloudflare\.com") { $url = $Matches[0] }
        }
        if (-not $url) { Stop-Share; Fail "Cloudflare gave no address. Nothing is open." }
        $env:DEMO_PUBLIC_URL = $url
        $env:DEMO_COOKIE_SECURE = "true"
        Compose --profile demo up -d demo
        if (-not (Wait-Url $DemoUrl 120)) { Stop-Share; Fail "The demo did not restart. The address was closed." }
        Say "The demo is online: $url/demo" "Green"
        Write-Host "Password for the first window (any user name): $($env:DEMO_GATE_PASSWORD)"
        Show-DemoAccount
        Write-Host "`nClose it with 'Stop sharing.cmd' when you finish." -ForegroundColor Yellow
    }
    "share-stop" { Stop-Share }
    "status" {
        if (-not (Test-Docker)) { Say "Docker is not running."; break }
        Compose --profile demo --profile share ps
        & docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
    }
    default { Fail "Unknown command: $Command" }
}
