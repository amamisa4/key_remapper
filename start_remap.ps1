[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipPyw,
    [switch]$SkipPyLauncher
)

$ErrorActionPreference = "Stop"
$projectDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$mainScript = Join-Path $projectDirectory "main.py"
$requirementsFile = Join-Path $projectDirectory "requirements.txt"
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

function Find-Application {
    param(
        [Parameter(Mandatory)]
        [string]$Name
    )

    $command = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -eq $command) {
        return $null
    }
    return $command.Source
}

function Resolve-PythonFromLauncher {
    param(
        [Parameter(Mandatory)]
        [string]$LauncherPath
    )

    try {
        $previousErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $output = & $LauncherPath -3 -c "import sys; print(sys.executable)" 2>&1
            $exitCode = $LASTEXITCODE
        }
        finally {
            $ErrorActionPreference = $previousErrorActionPreference
        }
        if ($exitCode -ne 0) {
            Write-LauncherLog "py -3 failed with exit code $exitCode. Output: $($output -join ' ')"
            return $null
        }
        $pythonPath = [string]($output | Select-Object -Last 1)
        if ([string]::IsNullOrWhiteSpace($pythonPath)) {
            return $null
        }
        return [System.IO.Path]::GetFullPath($pythonPath.Trim())
    }
    catch {
        Write-LauncherLog "py -3 failed: $($_.Exception.ToString())"
        return $null
    }
}

function Select-PythonRuntime {
    if (-not $SkipPyw) {
        $pywPath = Find-Application "pyw.exe"
        if ($null -ne $pywPath) {
            $launcherDirectory = Split-Path -Parent $pywPath
            $pairedPy = Join-Path $launcherDirectory "py.exe"
            $consolePath = $null
            if (Test-Path -LiteralPath $pairedPy -PathType Leaf) {
                $consolePath = Resolve-PythonFromLauncher $pairedPy
            }
            if ($null -ne $consolePath) {
                return [pscustomobject]@{
                    LaunchPath = $pywPath
                    LaunchArguments = @("-3")
                    ConsolePath = $consolePath
                    Source = "pyw"
                }
            }
            Write-LauncherLog "pyw was found at '$pywPath', but it could not resolve a Python 3 runtime."
        }
    }

    if (-not $SkipPyLauncher) {
        $pyPath = Find-Application "py.exe"
        if ($null -ne $pyPath) {
            $pythonPath = Resolve-PythonFromLauncher $pyPath
            if ($null -ne $pythonPath) {
                $pythonwPath = Join-Path (Split-Path -Parent $pythonPath) "pythonw.exe"
                if (Test-Path -LiteralPath $pythonwPath -PathType Leaf) {
                    return [pscustomobject]@{
                        LaunchPath = $pythonwPath
                        LaunchArguments = @()
                        ConsolePath = $pythonPath
                        Source = "py -3"
                    }
                }
                Write-LauncherLog "py -3 resolved '$pythonPath', but '$pythonwPath' does not exist."
            }
        }
    }

    $pathPythonw = Find-Application "pythonw.exe"
    if ($null -ne $pathPythonw) {
        $pairedPython = Join-Path (Split-Path -Parent $pathPythonw) "python.exe"
        if (-not (Test-Path -LiteralPath $pairedPython -PathType Leaf)) {
            $pairedPython = $null
        }
        return [pscustomobject]@{
            LaunchPath = $pathPythonw
            LaunchArguments = @()
            ConsolePath = $pairedPython
            Source = "PATH pythonw"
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
    $message = "Python could not be found. Install Python 3 with pythonw.exe, then run this file again."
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
    Write-Host "Install requirements.txt into that environment as described in README.md."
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
