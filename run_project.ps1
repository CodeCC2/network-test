param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ProjectArgs
)

$candidates = @(
    "C:\Users\CodePAN\AppData\Local\Programs\Python\Python312\python.exe",
    "C:\Users\CodePAN\AppData\Local\Programs\Python\Python310\python.exe"
)

$python = $null
foreach ($candidate in $candidates) {
    if (Test-Path $candidate) {
        $python = $candidate
        break
    }
}

if (-not $python) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        $python = $pythonCommand.Source
    }
}

if (-not $python) {
    throw "Python was not found. Install Python 3.10+ or update run_project.ps1 with the correct path."
}

& $python (Join-Path $PSScriptRoot "main.py") @ProjectArgs
exit $LASTEXITCODE
