[CmdletBinding()]
param(
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$projectDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$mainScript = Join-Path $projectDirectory "main.py"
$logDirectory = Join-Path $projectDirectory "logs"
$logFile = Join-Path $logDirectory "start_remap.log"

function Write-LauncherLog {
    param(
        [Parameter(Mandatory)]
        [string]$Message
    )

    try {
        if (-not (Test-Path -LiteralPath $logDirectory -PathType Container)) {
            New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        }
        $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss.fff"
        Add-Content -LiteralPath $logFile -Encoding UTF8 -Value "[$timestamp] $Message"
    }
    catch {
        Write-Warning "Could not write the launcher log: $($_.Exception.Message)"
    }
}

function Select-PythonRuntime {
    $pythonPath = Join-Path $projectDirectory ".venv\Scripts\python.exe"
    $pythonwPath = Join-Path $projectDirectory ".venv\Scripts\pythonw.exe"
    if ((Test-Path -LiteralPath $pythonPath -PathType Leaf) -and
        (Test-Path -LiteralPath $pythonwPath -PathType Leaf)) {
        return [pscustomobject]@{
            LaunchPath = $pythonwPath
            LaunchArguments = @()
            ConsolePath = $pythonPath
            Source = "project .venv"
        }
    }
    return $null
}

function Test-RequiredPackages {
    param(
        [Parameter(Mandatory)]
        [pscustomobject]$Runtime
    )

    if ($null -eq $Runtime.ConsolePath) {
        Write-LauncherLog "Dependency check skipped because the matching python.exe could not be resolved."
        return $true
    }

    $checkCode = "import pystray, PIL, pyvda, win32api"
    try {
        $previousErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $output = & $Runtime.ConsolePath -c $checkCode 2>&1
            $exitCode = $LASTEXITCODE
        }
        finally {
            $ErrorActionPreference = $previousErrorActionPreference
        }
        if ($exitCode -eq 0) {
            Write-LauncherLog "Dependency check succeeded with '$($Runtime.ConsolePath)'."
            return $true
        }
        Write-LauncherLog "Dependency check failed with exit code $exitCode. Output: $($output -join ' ')"
    }
    catch {
        Write-LauncherLog "Dependency check failed: $($_.Exception.ToString())"
    }
    return $false
}

Write-LauncherLog "Launcher started."

if (-not (Test-Path -LiteralPath $mainScript -PathType Leaf)) {
    $message = "main.py was not found: $mainScript"
    Write-LauncherLog $message
    Write-Host $message -ForegroundColor Red
    exit 1
}

$runtime = Select-PythonRuntime
if ($null -eq $runtime) {
    $message = "Project Python environment was not found. Run uv sync --locked in the project directory, then try again."
    Write-LauncherLog $message
    Write-Host $message -ForegroundColor Red
    Write-Host "See README.md for setup instructions."
    exit 1
}

$runtimeDescription = "source=$($runtime.Source); launch='$($runtime.LaunchPath)'; interpreter='$($runtime.ConsolePath)'"
Write-LauncherLog "Selected Python runtime: $runtimeDescription"

if ($DryRun) {
    Write-Host "Selected Python runtime: $runtimeDescription"
    exit 0
}

if (-not (Test-RequiredPackages $runtime)) {
    $message = "Required Python packages are missing from the selected Python environment."
    Write-Host $message -ForegroundColor Red
    Write-Host "Run uv sync --locked in the project directory as described in README.md."
    Write-LauncherLog $message
    exit 1
}

try {
    $quotedMainScript = '"' + $mainScript + '"'
    $launchArguments = @($runtime.LaunchArguments) + @($quotedMainScript)
    Start-Process -FilePath $runtime.LaunchPath `
        -ArgumentList $launchArguments `
        -WorkingDirectory $projectDirectory `
        -Verb RunAs `
        -ErrorAction Stop | Out-Null
    Write-LauncherLog "Elevated launch request completed successfully."
}
catch {
    $message = "Failed to start Key Remapper with administrator privileges."
    Write-LauncherLog "$message Details: $($_.Exception.ToString())"
    Write-Host $message -ForegroundColor Red
    Write-Host $_.Exception.Message
    exit 1
}

exit 0
