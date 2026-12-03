# Dot-source from PowerShell to use the pinned tools in the current session.
param([switch]$Install, [string]$Python = 'python')

function Get-LegaseeToolPaths {
    param([string]$ToolRoot)
    $pins = Get-Content -Raw (Join-Path $PSScriptRoot 'windows-toolchain.json') | ConvertFrom-Json
    foreach ($pin in $pins.PSObject.Properties) {
        if ($pin.Value.optional) { continue }
        $binary = Join-Path (Join-Path $ToolRoot $pin.Name) $pin.Value.binary
        if (!(Test-Path -LiteralPath $binary -PathType Leaf)) {
            throw "Missing $($pin.Name). Run this script with -Install."
        }
        Split-Path -Parent $binary
    }
}

$legaseeRoot = Join-Path $env:LOCALAPPDATA 'legasee-art\toolchains'
$legaseeLock = Join-Path $PSScriptRoot 'm1-js\package-lock.json'
$legaseeDigest = (Get-FileHash -LiteralPath $legaseeLock -Algorithm SHA256).Hash.ToLowerInvariant()
$legaseeJs = Join-Path $legaseeRoot "js-$legaseeDigest"
if ($Install) {
    & $Python (Join-Path $PSScriptRoot 'install_windows_toolchain.py')
    if ($LASTEXITCODE -ne 0) { throw 'Native tool installation failed.' }
}
$legaseeBins = @(Get-LegaseeToolPaths $legaseeRoot)
$env:PATH = (($legaseeBins + ($env:PATH -split ';') | Select-Object -Unique) -join ';')
if ($Install) {
    New-Item -ItemType Directory -Force $legaseeJs -ErrorAction Stop | Out-Null
    Copy-Item -LiteralPath $legaseeLock,(Join-Path $PSScriptRoot 'm1-js\package.json') -Destination $legaseeJs -ErrorAction Stop
    & npm.cmd ci --prefix $legaseeJs --ignore-scripts --no-fund --no-audit --registry=https://registry.npmjs.org
    if ($LASTEXITCODE -ne 0) { throw 'Locked npm installation failed.' }
}
$legaseeJsBin = Join-Path $legaseeJs 'node_modules\.bin'
if (!(Test-Path -LiteralPath (Join-Path $legaseeJsBin 'tsc.cmd'))) {
    throw 'Missing locked JavaScript tools. Run this script with -Install.'
}
$env:PATH = ((@($legaseeJsBin) + ($env:PATH -split ';') | Select-Object -Unique) -join ';')
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:REDOCLY_TELEMETRY = 'off'
$env:FLUTTER_SUPPRESS_ANALYTICS = 'true'
$env:DART_SUPPRESS_ANALYTICS = 'true'
