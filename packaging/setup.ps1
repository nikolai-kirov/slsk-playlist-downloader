param([switch]$Smoke)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
function Install-Tool($id, $commands) {
    $missing = @($commands | Where-Object { !(Get-Command $_ -CommandType Application -ErrorAction SilentlyContinue) })
    if (!$missing.Count) { return }
    if ($Smoke) { throw "Missing $missing in test environment" }
    if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw 'Install Microsoft App Installer from the Store and retry.' }
    Write-Host "Installing $id for this user..."
    winget.exe install --id $id --exact --source winget --scope user --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE) { throw "WinGet failed for $id" }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','User')
    foreach ($command in $commands) { Get-Command $command -CommandType Application | Out-Null }
}

Write-Host '[1/4] Checking uv, FFmpeg and ffprobe...'
Install-Tool 'astral-sh.uv' @('uv.exe')
Install-Tool 'Gyan.FFmpeg' @('ffmpeg.exe','ffprobe.exe')
$root = "$env:LOCALAPPDATA\Programs\EZslsk"
if ($Smoke) { $root = "$PSScriptRoot\test"; $env:MUSIC_HOME = "$root\data" }
$target = Join-Path $root ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $target -Force | Out-Null
$keep = $false
Push-Location $target
try {
    foreach ($item in 'app','dist','pyproject.toml','uv.lock') { Copy-Item "$PSScriptRoot\$item" . -Recurse }
    Write-Host '[2/4] Preparing Python 3.13 and locked dependencies...'
    $env:UV_PROJECT_ENVIRONMENT = "$target\.venv"
    $options = @()
    if ($Smoke) { $options += '--offline' }
    uv.exe sync --locked --no-dev --python 3.13 @options
    if ($LASTEXITCODE) { throw 'Python setup failed.' }
    $python = "$target\.venv\Scripts\python.exe"
    if ($Smoke) {
        $p = Start-Process $python '-m app.server --demo --no-browser' -WorkingDirectory $target -PassThru -NoNewWindow
        try {
            $info = "$env:MUSIC_HOME\instance.json"
            for ($i=0; $i -lt 100 -and !(Test-Path $info); $i++) {
                if ($p.HasExited) { throw 'Server exited early' }
                Start-Sleep -Milliseconds 200
            }
            $url = (Get-Content $info -Raw | ConvertFrom-Json).url
            if ((Invoke-WebRequest $url -UseBasicParsing).Content -notmatch 'EZslsk') { throw 'Missing app title' }
            & $python -m app.server --stop
            if ($LASTEXITCODE -or !$p.WaitForExit(10000) -or $p.ExitCode) { throw 'Shutdown failed' }
            Write-Host 'Windows demo smoke test passed.'
        } finally { if (!$p.HasExited) { $p.Kill(); $p.WaitForExit() } }
        return
    }
    Write-Host '[3/4] Downloading and verifying slskd 0.26.2...'
    $zip = "$PSScriptRoot\slskd.zip"
    Invoke-WebRequest 'https://github.com/slskd/slskd/releases/download/0.26.2/slskd-0.26.2-win-x64.zip' -OutFile $zip -UseBasicParsing
    if ((Get-FileHash $zip).Hash -ne 'ffe186ecbedce15bf19b6a690c6213c669f34acc793ef53aa92390a5cd9c48f0') { throw 'Unexpected slskd release checksum' }
    Expand-Archive $zip .runtime
    if (!(Test-Path .runtime\slskd.exe)) { throw 'Missing slskd executable' }
    Write-Host '[4/4] Creating shortcuts and starting EZslsk...'
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in 'Programs','Desktop') {
        $link = $shell.CreateShortcut((Join-Path $shell.SpecialFolders.Item($folder) 'EZslsk.lnk'))
        $link.TargetPath = $python
        $link.WorkingDirectory = $target
        $link.Arguments = '-m app.server'
        $link.Save()
        $keep = $true
    }
    Start-Process $python '-m app.server' -WorkingDirectory $target
} finally {
    Pop-Location
    if (!$keep) { Remove-Item -LiteralPath $target -Recurse -Force }
}
