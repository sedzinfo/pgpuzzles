# .SYNOPSIS
# Builds Puzzles.exe, one file with the launcher and all ten games that runs on Windows without
# Python, and puts it in this folder, the top folder of the repository. Run it in PowerShell:
#   .\build_exe.ps1                      builds Puzzles.exe
#   .\build_exe.ps1 -SmokeTest           then starts the launcher and each game: they play by
#                                        themselves for a few seconds and close
#   .\build_exe.ps1 -Python C:\Python313\python.exe
#                                        builds with this Python, not the first of python, py
#                                        and python3 that works
#   .\build_exe.ps1 -CompileBootloader   compiles the start-up code of the .exe (the bootloader)
#                                        instead of using the one that comes with PyInstaller,
#                                        which antivirus programs flag more often, as malware uses
#                                        it too. Needs a C compiler, such as Visual Studio Build
#                                        Tools, and installs PyInstaller again each time
# It needs Python 3.9 or newer with tkinter, and the internet the first time. PyInstaller goes into
# a Python environment of its own in the temp folder (%TEMP%\pgpuzzles-build), with its cache and
# work files, so the Python you play with stays as it is and the next build is quicker. Close
# Puzzles.exe before you build it again. PyInstaller builds for the system it runs on: on Linux it
# makes a program for Linux, Puzzles. Exits 1 when the build or a smoke test fails. Started from
# Explorer (right-click, Run with PowerShell), it waits for Enter before its window closes. The
# build workflow (.github/workflows/build-exe.yml) runs it with -CompileBootloader -SmokeTest.

[CmdletBinding()]
param(
  [string]$Python,
  [switch]$SmokeTest,
  [switch]$CompileBootloader
)

$ErrorActionPreference = 'Stop'

# an empty line, a line of 80 # and the title of the part of the output that follows, as
# Write-Banner in shell_scripts (lib/helpers.ps1) with the empty line its scripts print before it
function Write-Banner([string]$title) {
  Write-Host ''
  Write-Host ('#' * 80)
  Write-Host $title
}

# minutes and seconds since a time, as Get-Duration in shell_scripts
function Get-Duration([datetime]$since) {
  $seconds = [int]((Get-Date) - $since).TotalSeconds
  return '{0}m{1:00}s' -f [math]::Floor($seconds / 60), ($seconds % 60)
}

# the table at the end of the smoke test: how many runs there were, how many closed without an
# error and how many failed, as Write-Totals in shell_scripts
function Write-Totals([int]$succeeded, [int]$failed) {
  Write-Host '  runs   succeeded   failed' -ForegroundColor DarkGray
  Write-Host ('  ' + "$($succeeded + $failed)".PadLeft(4) + '   ') -NoNewline
  if ($succeeded -gt 0) { Write-Host "$succeeded".PadLeft(9) -ForegroundColor Green -NoNewline } else { Write-Host "$succeeded".PadLeft(9) -NoNewline }
  Write-Host '   ' -NoNewline
  if ($failed -gt 0) { Write-Host "$failed".PadLeft(6) -ForegroundColor Red } else { Write-Host "$failed".PadLeft(6) }
}

# the value that a line of Python code gives to `value`, run by a Python command or the path of a
# python.exe, or $null when there is no such program, the code fails or the value is None. Each
# program of that name on the PATH is tried in turn, as the first may be the python.exe of the
# Microsoft Store, which only says how to install Python. The value comes as JSON, which is plain
# ASCII: Windows PowerShell 5.1 reads what a program prints in another code page than the one
# Python writes in, which would garble a path with a Greek or an accented letter. A program that
# fails shows nothing, as it only means that it is not the Python wanted
function Get-PythonValue([string]$command, [string]$code) {
  $ErrorActionPreference = 'SilentlyContinue'
  $PSNativeCommandUseErrorActionPreference = $false
  foreach ($program in @(Get-Command $command -All -CommandType Application -ErrorAction SilentlyContinue)) {
    try {
      $output = @(& $program.Path -c "$code; import json; print(json.dumps({'value': value}))" 2>$null)
      if ($LASTEXITCODE -eq 0 -and $output.Count -gt 0) {
        $value = ($output[-1] | ConvertFrom-Json).value
        if ($null -ne $value) { return $value }
      }
    } catch {}
  }
  return $null
}

# runs a program, with what it prints shown as it comes, and stops the script when it fails.
# Windows PowerShell 5.1 can take what a program writes to stderr for an error, and pip and
# PyInstaller write their progress there, so only the exit code tells a failure
function Invoke-Program([string]$what, [string]$program, [string[]]$arguments) {
  $ErrorActionPreference = 'Continue'
  $PSNativeCommandUseErrorActionPreference = $false
  & $program @arguments
  if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

# whether the script at this path has a window of its own, which closes as soon as the script
# ends: Explorer started PowerShell to run it (Run with PowerShell). Not in a PowerShell or cmd
# window, nor when another program runs it, such as the build workflow: then another program
# started PowerShell, or its command line does not name this script. As Test-OwnWindow in
# shell_scripts
function Test-OwnWindow([string]$path) {
  if ($env:OS -ne 'Windows_NT' -or -not $path) { return $false }
  $line = [Environment]::CommandLine
  if ($line.IndexOf($path, [StringComparison]::OrdinalIgnoreCase) -lt 0) { return $false }
  # with -NoExit the window stays open anyway, and with -NonInteractive nothing can be asked
  if ($line -match '\s[-/]no(e|ni)') { return $false }
  $parent = (Get-CimInstance Win32_Process -Filter "ProcessId = $PID").ParentProcessId
  return (Get-Process -Id $parent -ErrorAction SilentlyContinue).ProcessName -eq 'explorer'
}

# started from Explorer, the script waits for Enter before its window closes, so that what it did
# can be read, however it ended, as the scripts of shell_scripts do. The wait runs when PowerShell
# exits, after the script
if (Test-OwnWindow $PSCommandPath) {
  $null = Register-EngineEvent -SourceIdentifier PowerShell.Exiting -Action {
    Write-Host ''
    $null = Read-Host 'Press Enter to close this window'
  }
}

$started = Get-Date
$root = $PSScriptRoot
$package = Join-Path $root 'pgpuzzles'
$onWindows = $env:OS -eq 'Windows_NT'
$name = if ($onWindows) { 'Puzzles.exe' } else { 'Puzzles' }
$target = Join-Path $root $name
# PyInstaller takes the path separator, ; on Windows and : elsewhere, between the two halves of
# --add-data, and between the folders of --paths
$separator = [IO.Path]::PathSeparator
# PyInstaller, its cache and its work files stay in the temp folder: out of the repository, and out
# of OneDrive, which can lock files in the middle of a build
$work = Join-Path ([IO.Path]::GetTempPath()) 'pgpuzzles-build'
$environment = Join-Path $work 'venv'
$environmentPython = if ($onWindows) {
  Join-Path (Join-Path $environment 'Scripts') 'python.exe'
} else {
  Join-Path (Join-Path $environment 'bin') 'python'
}
# how long a smoke test run may take: the launcher gives up on its game after 2 minutes
$seconds = 240
$failed = @()

try {
  if ($root.IndexOf($separator) -ge 0) {
    throw "the path of this folder holds a '$separator', which PyInstaller can't take: move the repository to another folder ($root)"
  }
  # Puzzles.exe can't be replaced while it is open: better to say so now than after the build
  if (Test-Path -LiteralPath $target) {
    try { [IO.File]::Open($target, 'Open', 'ReadWrite', 'None').Dispose() }
    catch {
      $reason = if ($_.Exception.InnerException) { $_.Exception.InnerException.Message } else { $_.Exception.Message }
      throw "$name can't be replaced: close it, and the games it started, and run the script again ($reason)"
    }
  }

  Write-Banner 'Python'
  $candidates = if ($Python) { @($Python) } else { @('python', 'py', 'python3') }
  $basePython = $null
  foreach ($candidate in $candidates) {
    $basePython = Get-PythonValue $candidate 'import sys, tkinter; value = sys.executable if sys.version_info >= (3, 9) else None'
    if ($basePython) { break }
  }
  if (-not $basePython) {
    throw "found no Python 3.9 or newer with tkinter ($($candidates -join ', ')): install it from https://www.python.org/downloads/, or give one with -Python"
  }
  Write-Host "Python $(Get-PythonValue $basePython 'import platform; value = platform.python_version()'): $basePython"

  Write-Banner 'PyInstaller'
  # the environment is made again when it doesn't start, or comes from another Python, as after
  # that Python was removed or another one was chosen
  $wanted = Get-PythonValue $basePython 'import sys; value = sys.base_prefix'
  if (-not $wanted) { throw "$basePython doesn't say where it is installed" }
  $found = Get-PythonValue $environmentPython 'import sys, tkinter; value = sys.base_prefix'
  if ($found -ne $wanted) {
    Write-Host "Making a Python environment in $environment"
    Invoke-Program 'Making the Python environment' $basePython @('-m', 'venv', '--clear', $environment)
  }
  $pip = @('-m', 'pip', 'install', '--disable-pip-version-check')
  if ($CompileBootloader) {
    # pip builds PyInstaller from its source, and compiles the bootloader on the way
    $saved = $env:PYINSTALLER_COMPILE_BOOTLOADER
    $env:PYINSTALLER_COMPILE_BOOTLOADER = '1'
    try { Invoke-Program 'Installing PyInstaller' $environmentPython ($pip + @('--force-reinstall', '--no-binary', 'pyinstaller', 'pyinstaller')) }
    finally { $env:PYINSTALLER_COMPILE_BOOTLOADER = $saved }
  } elseif (-not (Get-PythonValue $environmentPython 'import PyInstaller; value = 1')) {
    Invoke-Program 'Installing PyInstaller' $environmentPython ($pip + @('pyinstaller'))
  }
  Write-Host "PyInstaller $(Get-PythonValue $environmentPython 'import PyInstaller; value = PyInstaller.__version__')"

  Write-Banner 'Build'
  # the levels of each game go into the .exe, in the folder of its code
  $levels = @()
  foreach ($folder in Get-ChildItem -LiteralPath $package -Directory) {
    $file = Join-Path $folder.FullName 'levels.txt'
    if (Test-Path -LiteralPath $file) { $levels += "--add-data=${file}${separator}pgpuzzles/$($folder.Name)" }
  }
  $dist = Join-Path $work 'dist'
  $build = Join-Path $work 'pyinstaller'
  $options = @(
    '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--log-level', 'WARN', '--name', 'Puzzles',
    '--paths', $root, '--distpath', $dist, '--workpath', $build, '--specpath', $build
  )
  # no console window beside the games; elsewhere than on Windows there is none anyway, and on macOS
  # it would make an app bundle
  if ($onWindows) { $options += '--windowed' }
  # PyInstaller keeps its cache in the work folder as well: --clean empties it before the build, and
  # the cache of other projects stays as it is
  $saved = $env:PYINSTALLER_CONFIG_DIR
  $env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'cache'
  try { Invoke-Program 'PyInstaller' $environmentPython ($options + $levels + @(Join-Path $package '__main__.py')) }
  finally { $env:PYINSTALLER_CONFIG_DIR = $saved }
  # an antivirus program or OneDrive may hold the new file for a moment, so it tries a few times
  for ($attempt = 1; ; $attempt++) {
    try { Move-Item -LiteralPath (Join-Path $dist $name) -Destination $target -Force; break }
    catch { if ($attempt -ge 5) { throw }; Start-Sleep -Seconds 2 }
  }
  Write-Host $target

  if ($SmokeTest) {
    Write-Banner 'Smoke test'
    # the launcher, which starts a game, and then each game on its own: each plays by itself for a
    # few seconds, saves nothing and closes. One that is still open after $seconds seconds, such as
    # one that shows an error in a window, is closed and counts as failed
    $games = @(Get-ChildItem -LiteralPath $package -Directory -Filter 'pg*' | ForEach-Object { $_.Name })
    foreach ($game in @('launcher') + $games) {
      $arguments = if ($game -eq 'launcher') { @('--smoke-test') } else { @($game, '--smoke-test') }
      $process = Start-Process -FilePath $target -ArgumentList $arguments -PassThru
      # Windows PowerShell 5.1 gives the exit code only if the handle was taken while the program ran
      if ($onWindows) { $null = $process.Handle }
      if ($process.WaitForExit($seconds * 1000)) {
        $process.WaitForExit()
        Write-Host ('{0}: exit code {1}' -f $game, $process.ExitCode)
        if ($process.ExitCode -ne 0) { $failed += $game }
      } else {
        # with the games it started: on Windows taskkill closes the whole tree, also in Windows PowerShell
        # 5.1, whose Kill() would close only the program and leave the game it started open
        if ($onWindows) { & taskkill.exe /T /F /PID $process.Id *> $null }
        else { try { $process.Kill($true) } catch { try { $process.Kill() } catch {} } }
        Write-Host ('{0}: still open after {1} seconds, closed' -f $game, $seconds)
        $failed += $game
      }
    }
  }

  Write-Banner 'Summary'
  $megabytes = [math]::Round((Get-Item -LiteralPath $target).Length / 1MB, 1)
  Write-Host "$name, $($megabytes.ToString([cultureinfo]::InvariantCulture)) MB: $target"
  if (-not $onWindows) { Write-Host 'It is a program for this system, not for Windows: build Puzzles.exe on Windows.' }
  Write-Host "PyInstaller, its cache and its work files: $work (delete the folder to start afresh)"
  if ($SmokeTest) {
    Write-Totals ($games.Count + 1 - $failed.Count) $failed.Count
    if ($failed) { Write-Host "Failed: $($failed -join ', ')" -ForegroundColor Red }
  }
  Write-Host "Took $(Get-Duration $started)"
} catch {
  Write-Host "Failed: $($_.Exception.Message)" -ForegroundColor Red
  exit 1
}

# the exit code is given even when all went well: without it, the caller would get that of the
# last program the script ran, which may be a check that failed on purpose
if ($failed) { exit 1 }
exit 0
