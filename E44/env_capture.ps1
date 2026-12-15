param([string]$Py, [string]$Label)
# Environment record for E44 (registration 01_B07 3-3): raw command output, nothing changed.
function Show-Cmd([string]$c) { "`n>>> $c" }
"===== ENV $Label ====="
Show-Cmd 'Get-Date -Format o'; Get-Date -Format o
Show-Cmd "$Py --version"; & $Py --version
Show-Cmd "$Py -m pip freeze"; & $Py -m pip freeze
Show-Cmd 'Get-CimInstance Win32_Processor | Select Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, CurrentClockSpeed'
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, CurrentClockSpeed | Format-List | Out-String -Width 200
Show-Cmd 'Get-CimInstance Win32_ComputerSystem | Select TotalPhysicalMemory'
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory | Format-List | Out-String -Width 200
Show-Cmd 'Get-CimInstance Win32_OperatingSystem | Select Caption, Version, BuildNumber, OSArchitecture, LastBootUpTime, FreePhysicalMemory'
$os = Get-CimInstance Win32_OperatingSystem
$os | Select-Object Caption, Version, BuildNumber, OSArchitecture, LastBootUpTime, FreePhysicalMemory | Format-List | Out-String -Width 200
Show-Cmd '(Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion").UBR'
(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR
Show-Cmd 'uptime = (Get-Date) - LastBootUpTime'
((Get-Date) - $os.LastBootUpTime).ToString()
Show-Cmd 'Get-CimInstance Win32_VideoController | Select Name'
Get-CimInstance Win32_VideoController | Select-Object Name | Format-Table -AutoSize | Out-String -Width 200
Show-Cmd 'powercfg /getactivescheme'
powercfg /getactivescheme
Show-Cmd 'Get-Process | Sort-Object CPU -Descending | Select-Object -First 10 Name, Id, CPU, WorkingSet64'
Get-Process | Sort-Object CPU -Descending | Select-Object -First 10 Name, Id, CPU, WorkingSet64 | Format-Table -AutoSize | Out-String -Width 200
Show-Cmd 'Get-Process Dropbox -ErrorAction SilentlyContinue | Measure-Object | Select Count'
(Get-Process Dropbox -ErrorAction SilentlyContinue | Measure-Object).Count
Show-Cmd 'Get-Process python*, pythonw* | Select Name, Id, StartTime'
Get-Process python*, pythonw* -ErrorAction SilentlyContinue | Select-Object Name, Id, StartTime | Format-Table -AutoSize | Out-String -Width 200
Show-Cmd "Get-Process | Group-Object Name (process count and names)"; (Get-Process).Count; (Get-Process | Group-Object Name | ForEach-Object { "$($_.Name) x$($_.Count)" }) -join "; "
"===== END ENV $Label ====="
