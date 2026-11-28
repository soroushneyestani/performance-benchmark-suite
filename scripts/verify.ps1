# Run deterministic source checks. Pass -Integration to run all real benchmark profiles.
param([switch]$Integration, [switch]$Compose)
$ErrorActionPreference = 'Stop'
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited $LASTEXITCODE" }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    New-Item -ItemType Directory -Force bin | Out-Null
    $version = & go version
    if ($LASTEXITCODE -ne 0 -or $version -notmatch 'go1\.27\.4\b') { throw 'Go 1.27.4 is required' }
    $env:GOTOOLCHAIN = 'local'
    Invoke-Checked go @('mod','verify')
    $formatted = & gofmt -l cmd
    if ($LASTEXITCODE -ne 0 -or $formatted) { throw "Unformatted Go files: $formatted" }
    Invoke-Checked go @('vet','./...')
    Invoke-Checked go @('test','-count=1','-v','./...')
    Invoke-Checked python @('-X','utf8','-B','-m','unittest','discover','-s','tests','-v')
    $target = if ($env:OS -eq 'Windows_NT') { 'bin/target.exe' } else { 'bin/target' }
    Invoke-Checked go @('build','-trimpath','-o',$target,'./cmd/target')
    if ($Integration) {
        $k6 = & python -X utf8 -B scripts/install_k6.py
        if ($LASTEXITCODE -ne 0) { throw 'Could not provision pinned k6' }
        $directory = 'bin/integration/' + [guid]::NewGuid().ToString('N').Substring(0,12)
        $options = @('-X','utf8','-B','scripts/run_suite.py','--k6',$k6,'--output',$directory)
        if ($Compose) { $options += '--compose' }
        else { $options += @('--target-binary',$target) }
        Invoke-Checked python $options
    }
}
finally {
    Pop-Location
}
