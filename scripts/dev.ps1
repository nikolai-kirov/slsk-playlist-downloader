Set-Location "$PSScriptRoot/.."
$watch = Start-Process node -ArgumentList 'node_modules/vite/bin/vite.js','build','--watch','--emptyOutDir=false' -PassThru -NoNewWindow
try { & "$PSScriptRoot/start.ps1" -Demo }
finally { if (!$watch.HasExited) { $watch.Kill() } }
