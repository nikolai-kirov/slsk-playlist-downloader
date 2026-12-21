param([switch]$Demo)
Set-Location "$PSScriptRoot/.."
$flags = @()
if ($Demo) { $flags += '--demo' }
& .\.venv\Scripts\python.exe -m app.server @flags
