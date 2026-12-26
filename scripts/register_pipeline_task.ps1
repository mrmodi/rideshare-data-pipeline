# ============================================================
# RIDE-SHARING ETL TASK SCHEDULER REGISTRATION
# ============================================================

$ErrorActionPreference = "Stop"


# ============================================================
# TASK CONFIGURATION
# ============================================================

$TaskName = "RideSharing Daily ETL"

$ProjectRoot = (
    Resolve-Path (Join-Path $PSScriptRoot "..")
).Path

$PythonPath = Join-Path `
    $ProjectRoot ".venv\Scripts\python.exe"

$RunnerPath = Join-Path `
    $ProjectRoot "src\scheduled_pipeline.py"

$CurrentUser = (
    [System.Security.Principal.WindowsIdentity]::GetCurrent()
).Name


# ============================================================
# VERIFY REQUIRED FILES
# ============================================================

if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {

    throw "Virtual environment Python not found: $PythonPath"
}

if (-not (Test-Path -LiteralPath $RunnerPath -PathType Leaf)) {

    throw "Scheduled pipeline script not found: $RunnerPath"
}


# ============================================================
# PREVENT ACCIDENTAL TASK REPLACEMENT
# ============================================================

$ExistingTask = Get-ScheduledTask `
    -TaskName $TaskName `
    -TaskPath "\" `
    -ErrorAction SilentlyContinue

if ($ExistingTask) {

    throw "Scheduled task already exists: $TaskName"
}


# ============================================================
# CREATE TASK ACTION
# ============================================================

$Action = New-ScheduledTaskAction `
    -Execute $PythonPath `
    -Argument "-u -m src.scheduled_pipeline --run" `
    -WorkingDirectory $ProjectRoot


# ============================================================
# CREATE DAILY TRIGGER
# ============================================================

$Trigger = New-ScheduledTaskTrigger `
    -Daily `
    -At "6:00 AM"


# ============================================================
# CREATE TASK SETTINGS
# ============================================================

$Settings = New-ScheduledTaskSettingsSet `
    -MultipleInstances IgnoreNew `
    -StartWhenAvailable `
    -WakeToRun `
    -RestartCount 1 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)


# ============================================================
# CONFIGURE WINDOWS USER
# ============================================================

$Principal = New-ScheduledTaskPrincipal `
    -UserId $CurrentUser `
    -LogonType Interactive `
    -RunLevel Limited


# ============================================================
# REGISTER SCHEDULED TASK
# ============================================================

Register-ScheduledTask `
    -TaskName $TaskName `
    -TaskPath "\" `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description "Daily ride-sharing ETL pipeline with automatic API startup, PostgreSQL verification and execution logging"


# ============================================================
# DISPLAY REGISTRATION SUMMARY
# ============================================================

Write-Host ""
Write-Host "================================================"
Write-Host "SCHEDULED TASK REGISTRATION COMPLETED"
Write-Host "================================================"

Write-Host "Task name: $TaskName"
Write-Host "Python: $PythonPath"
Write-Host "Project root: $ProjectRoot"
Write-Host "Windows user: $CurrentUser"
Write-Host "Schedule: Every day at 6:00 AM"
Write-Host "Overlapping execution: Disabled"
Write-Host "Failure retries: 1"
Write-Host "Retry interval: 10 minutes"
Write-Host "Execution time limit: 2 hours"

Write-Host "================================================"