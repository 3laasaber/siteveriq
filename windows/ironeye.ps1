# One script behind every file in this folder:
#   start | stop | update | backup | restore [file] | demo | demo-stop | demo-reset | share | share-stop | status
param([Parameter(Mandatory = $true)][string]$Command, [string]$File = "", [switch]$Yes)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$ComposeFile = Join-Path $Root "deploy\local\compose.yaml"
$EnvFile = Join-Path $Root "deploy\local\.env"
$BackupDir = Join-Path $Root "backups"
$Model = "gemma3:4b"
$env:DOCKER_BUILDKIT = "0"            # the newer builder loses its connection to npm on this computer
$env:COMPOSE_DOCKER_CLI_BUILD = "0"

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
    if (-not (Test-Path $exe)) { Fail "Docker Desktop is not installed." }
    Say "Starting Docker Desktop. This can take a minute or two."
    Start-Process $exe
    for ($i = 0; $i -lt 90; $i++) { Start-Sleep 2; if (Test-Docker) { return } }
    Fail "Docker Desktop did not start. Open it, wait for it to be ready, then try again."
}

function Test-Image($name) { return [bool](& docker images -q $name) }

function Initialize-Setup {
    if (-not (Test-Path $EnvFile)) { Set-Content -Path $EnvFile -Encoding ascii -Value "# Local settings. Never commit this file.`nANTHROPIC_API_KEY=" }
    & docker volume create ironeye-ollama | Out-Null
}

function Install-Model {
    # The running model container has no internet access, so a short-lived one downloads the model.
    $have = & docker run --rm -v ironeye-ollama:/root/.ollama --entrypoint sh ollama/ollama:latest -c "ls /root/.ollama/models/manifests/registry.ollama.ai/library/gemma3 2>/dev/null"
    if ($have -contains "4b") { return }
    Say "Downloading the free AI model $Model (about 3.3 GB, one time only)."
    & docker run --rm -v ironeye-ollama:/root/.ollama --entrypoint sh ollama/ollama:latest -c "ollama serve >/dev/null 2>&1 & sleep 4; ollama pull $Model"
    if ($LASTEXITCODE -ne 0) { Write-Host "The model was not downloaded. The app works; the assistant uses its built-in answers." -ForegroundColor Yellow }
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
    Compose up -d app ollama
    Say "Waiting for IronEye to be ready."
    if (-not (Wait-Url "http://localhost:3000" 150)) { Fail "IronEye did not become ready. See: docker compose -f deploy/local/compose.yaml logs app" }
    Install-Model
    Say "IronEye is ready: http://localhost:3000" "Green"
    if (-not $Yes) { Start-Process "http://localhost:3000" }
}

function Start-Demo {
    Start-DockerDesktop
    Initialize-Setup
    if (-not (Test-Image "ironeye-app")) { Compose build app }
    Compose --profile demo build demo
    Compose --profile demo up -d demo ollama
    Say "Waiting for the demo. The first start runs a real scan of the test shop and takes about a minute."
    if (-not (Wait-Url "http://localhost:3100" 300)) { Fail "The demo did not become ready. See: docker compose -f deploy/local/compose.yaml logs demo" }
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

switch ($Command) {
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
        & docker pull ollama/ollama:latest
        if (& docker compose -f $ComposeFile --profile demo ps -q demo) { Compose --profile demo build demo; Compose --profile demo up -d demo }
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
        # The archive is unpacked and checked beside the data; the swap happens only when the check passes.
        $swap = 'set -e; rm -rf /data/.restore; python -m siteveriq.backup restore "/in/$1" /data/.restore; cd /data; ' +
                'if [ -e .before-restore ]; then echo "An earlier restore stopped half way; its data is in /data/.before-restore"; exit 3; fi; mkdir .before-restore; ' +
                'for f in siteveriq.sqlite3 siteveriq.sqlite3-wal siteveriq.sqlite3-shm artifacts logos; do [ -e "$f" ] && mv "$f" .before-restore/ || true; done; ' +
                'mv .restore/* .; rmdir .restore; rm -rf .before-restore'
        & docker run --rm -v ironeye-data:/data -v "$(Split-Path $File -Parent):/in:ro" ironeye-app bash -c $swap restore (Split-Path $File -Leaf)
        $ok = $LASTEXITCODE -eq 0
        Compose up -d app
        if (-not $ok) { Fail "The restore failed. The earlier data was not replaced." }
        if (-not (Wait-Url "http://localhost:3000" 150)) { Fail "The data is restored, but IronEye did not become ready." }
        Say "Restored: $(Split-Path $File -Leaf)" "Green"
    }
    "demo" {
        Start-Demo
        Say "The demo is ready: http://localhost:3100/demo" "Green"
        Show-DemoAccount
        if (-not $Yes) { Start-Process "http://localhost:3100/demo" }
    }
    "demo-stop" {
        Compose --profile demo --profile share rm -s -f demo tunnel
        Say "The demo is stopped. The main app was not touched." "Green"
    }
    "demo-reset" {
        if (-not (Confirm-Step "This deletes the demo data and builds it again. The main app is not touched.")) { Say "Nothing was changed."; break }
        Compose --profile demo --profile share rm -s -f demo tunnel
        & docker volume rm ironeye-demo-data | Out-Null
        Start-Demo
        Say "The demo is fresh: http://localhost:3100/demo" "Green"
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
        try { $gate = [int](Invoke-WebRequest "http://localhost:3100/" -UseBasicParsing -TimeoutSec 10).StatusCode }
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
        if (-not (Wait-Url "http://localhost:3100" 120)) { Stop-Share; Fail "The demo did not restart. The address was closed." }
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
