$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot/.."
foreach ($tool in 'uv','node','npm.cmd','ffmpeg','ffprobe') {
    if (!(Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Install $tool and reopen PowerShell. See README.md." }
}
uv sync --locked --python 3.13
if ($LASTEXITCODE) { throw 'Python dependency installation failed' }
npm.cmd ci
if ($LASTEXITCODE) { throw 'npm ci failed' }
npm.cmd run build
if ($LASTEXITCODE) { throw 'Frontend build failed' }
New-Item .runtime -ItemType Directory -Force | Out-Null
$zip = '.runtime/slskd.zip'
Invoke-WebRequest 'https://github.com/slskd/slskd/releases/download/0.26.2/slskd-0.26.2-win-x64.zip' -OutFile $zip
if ((Get-FileHash $zip).Hash -ne 'ffe186ecbedce15bf19b6a690c6213c669f34acc793ef53aa92390a5cd9c48f0') { throw 'Unexpected slskd release checksum' }
Expand-Archive $zip .runtime -Force
if (!(Test-Path .runtime/slskd.exe)) { throw 'Missing slskd executable' }
