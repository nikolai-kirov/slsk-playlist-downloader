Set-Location "$PSScriptRoot/.."
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
npm.cmd run build
if ($LASTEXITCODE) { exit 1 }
$env:SLSKD_EXE = "$PWD\.runtime\slskd.exe"
python -m pytest
if ($LASTEXITCODE) { exit 1 }
npm.cmd test
if ($LASTEXITCODE) { exit 1 }
npx.cmd playwright install chromium
if ($LASTEXITCODE) { exit 1 }
npx.cmd playwright test tests/
exit $LASTEXITCODE
