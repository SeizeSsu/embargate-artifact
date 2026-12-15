# E44 driver: environment record, run, statistics, environment record. It stops no program.
#   powershell -NoProfile -ExecutionPolicy Bypass -File go.ps1 main     (or: repro)
param([Parameter(Mandatory = $true)][string]$Out)
$py = Join-Path $env:USERPROFILE 'p7_e019_local\venv\Scripts\python.exe'
Set-Location $PSScriptRoot
if (Test-Path $Out) { Write-Output "$Out exists; nothing was run"; exit 2 }
$env:PYTHONHASHSEED = '20261124'
$env:PYTHONUTF8 = '1'
& "$PSScriptRoot\env_capture.ps1" -Py $py -Label "before $Out" | Out-File -Encoding utf8 "env_before_$Out.txt"
& $py -B run.py --config config.yaml --out $Out
$rc = $LASTEXITCODE
& "$PSScriptRoot\env_capture.ps1" -Py $py -Label "after $Out" | Out-File -Encoding utf8 "env_after_$Out.txt"
& $py -B analyze.py --out $Out
if ($Out -ne 'main' -and (Test-Path 'main\results.csv')) { & $py -B analyze.py --compare main $Out }
exit $rc
