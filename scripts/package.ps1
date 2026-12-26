param([switch]$UseBuiltUI)
$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot/.."
if (!$UseBuiltUI) {
    if ((node -p 'process.versions.node.split(".")[0]') -ne '24') { throw 'Build with Node 24' }
    npm.cmd ci
    if ($LASTEXITCODE) { throw 'npm ci failed' }
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'Frontend build failed' }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$temp = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
try {
    $payload = New-Item -ItemType Directory "$temp\payload"
    New-Item -ItemType Directory "$payload\app" | Out-Null
    Copy-Item app\*.py "$payload\app"
    Copy-Item pyproject.toml,uv.lock,packaging\setup.ps1 $payload
    if (!(Test-Path dist\index.html)) { throw 'Missing UI' }
    Copy-Item dist $payload -Recurse
    [IO.Compression.ZipFile]::CreateFromDirectory($payload.FullName, "$temp\payload.zip")
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /platform:x64 /optimize /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "/resource:$temp\payload.zip,payload.zip" "/out:$temp\EZslsk-Setup.exe" (Resolve-Path packaging\Setup.cs).Path
    if ($LASTEXITCODE) { throw 'Setup compilation failed' }
    New-Item -ItemType Directory release -Force | Out-Null
    Copy-Item "$temp\EZslsk-Setup.exe" release -Force
    Get-FileHash release\EZslsk-Setup.exe
} finally {
    Remove-Item -LiteralPath $temp.FullName -Recurse -Force
}
