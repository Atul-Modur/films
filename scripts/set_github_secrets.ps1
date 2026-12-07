# Puts all the secrets the cloud pipeline needs into GitHub, then starts a first test run.
# Your keys go straight from this laptop to GitHub; nothing is shown on screen or sent anywhere else.
# Run from PowerShell inside the Films folder:
#   powershell -ExecutionPolicy Bypass -File scripts\set_github_secrets.ps1
# "Continue": Windows PowerShell treats any text a program writes to stderr as an error under "Stop".
# Failures are checked by exit code instead.
$ErrorActionPreference = "Continue"
$repo = "Atul-Modur/films"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Plain($secure) {
    [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}
function SetSecret($name, $value) {
    if ([string]::IsNullOrWhiteSpace($value)) { Write-Host "  skipped $name (empty)" -ForegroundColor Yellow; return }
    # via a temp file: Windows PowerShell mangles quotes and adds newlines when passing text to other programs
    $tmp = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($tmp, $value.Trim())
        cmd /c "gh secret set $name -R $repo < `"$tmp`""
        if ($LASTEXITCODE -ne 0) { throw "could not set $name" }
    } finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
    Write-Host "  set $name" -ForegroundColor Green
}

# 1. GitHub CLI
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host "Installing GitHub CLI..."
    winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
cmd /c "gh auth status >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nSigning in to GitHub: press Enter at each question, then approve in the browser." -ForegroundColor Cyan
    gh auth login --hostname github.com --git-protocol https --web
    if ($LASTEXITCODE -ne 0) { throw "GitHub sign-in didn't finish; run the script again" }
}

# 2. Values already on this laptop
$envVals = @{}
if (Test-Path .env) {
    Get-Content .env | ForEach-Object {
        if ($_ -match '^\s*([A-Z_]+)\s*=\s*(.*)\s*$') { $envVals[$matches[1]] = $matches[2].Trim('"') }
    }
}

$redo = Read-Host "`nDid you click 'Publish app' in Google Cloud and want to sign in to YouTube again now? (y/n)"
if ($redo -eq "y") {
    Remove-Item token.json -ErrorAction SilentlyContinue
    & .venv\Scripts\python -m pipeline.auth
    if ($LASTEXITCODE -ne 0) { throw "YouTube sign-in didn't finish; run the script again" }
}
if (-not (Test-Path token.json)) { throw "token.json is missing: run .venv\Scripts\python -m pipeline.auth first" }

# 3. Values only you have
Write-Host ""
$claude = Plain (Read-Host "Paste your Claude token from 'claude setup-token' (starts with sk-ant-oat; hidden)" -AsSecureString)
$url = Read-Host "Your Vercel dashboard link (e.g. https://curious-minute.vercel.app), Enter to use .env [$($envVals['WEB_SYNC_URL'])]"
if (-not $url) { $url = $envVals['WEB_SYNC_URL'] }
$sync = Plain (Read-Host "The SYNC_TOKEN you gave Vercel (hidden), Enter to use the one in .env" -AsSecureString)
if (-not $sync) { $sync = $envVals['SYNC_TOKEN'] }

# 4. A new key that encrypts the pipeline's saved state; kept in a file on this laptop as your backup
$keyFile = Join-Path $root "STATE_KEY.txt"
if (Test-Path $keyFile) { $stateKey = (Get-Content $keyFile -Raw).Trim() }
else { $stateKey = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'); Set-Content $keyFile $stateKey }

Write-Host "`nSetting secrets on $repo ..."
SetSecret "CLAUDE_CODE_OAUTH_TOKEN" $claude
SetSecret "YOUTUBE_TOKEN_JSON" (Get-Content token.json -Raw)
SetSecret "YOUTUBE_API_KEY" $envVals['YOUTUBE_API_KEY']
SetSecret "WEB_SYNC_URL" $url
SetSecret "SYNC_TOKEN" $sync
SetSecret "STATE_KEY" $stateKey

# Keep the laptop's .env in step with the cloud (handy for the local dashboard)
if ($url -and $sync -and (Test-Path .env)) {
    $lines = Get-Content .env | Where-Object { $_ -notmatch '^(WEB_SYNC_URL|SYNC_TOKEN)=' }
    $lines + "WEB_SYNC_URL=$url" + "SYNC_TOKEN=$sync" | Set-Content .env
}

$go = Read-Host "`nStart a first test run on GitHub now? (y/n)"
if ($go -eq "y") {
    gh workflow run pipeline.yml -R $repo -f mode=produce
    Write-Host "Started. Watch it at https://github.com/$repo/actions" -ForegroundColor Green
}
Write-Host "`nDone. Your state key is saved in STATE_KEY.txt in this folder; keep a copy in your password manager."
