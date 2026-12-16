$ErrorActionPreference = 'Stop'
$sourceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $sourceRoot
$target = Join-Path $sourceRoot '.chemworkflow-env'
$python = Join-Path $target 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $candidates = @($env:CHEMWORKFLOW_PYTHON, "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:USERPROFILE\miniconda3\envs\chemworkflow\python.exe", "$env:USERPROFILE\miniconda3\python.exe",
        "$env:USERPROFILE\anaconda3\python.exe")
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $registered = & py.exe -0p | ForEach-Object { if ($_ -match '(?:3\.12).*?([A-Za-z]:\\.*python.exe)') { $Matches[1] } }
        $candidates += $registered
    }
    $base = $null
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            & $candidate -I -c "import struct,sys; sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)"
            if ($LASTEXITCODE -eq 0) { $base = $candidate; break }
        }
    }
    if (!$base) { throw 'Install 64-bit Python 3.12 or set CHEMWORKFLOW_PYTHON to its python.exe.' }
    & $base -I -m venv $target
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the private environment.' }
}
if (Test-Path -LiteralPath 'windows-wheels') {
    & $python -I -m pip --disable-pip-version-check install --no-index --find-links windows-wheels -r requirements.txt
} else {
    & $python -I -m pip --disable-pip-version-check install --only-binary=:all: -r requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw 'Could not install the pinned dependencies. Use the Windows distribution for offline installation.' }
& $python -m unittest discover -s tests -p 'test_*.py' -q
if ($LASTEXITCODE -ne 0) { throw 'Chemical verification failed.' }
