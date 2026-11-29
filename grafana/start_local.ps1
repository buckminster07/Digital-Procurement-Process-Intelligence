param([string]$OutputDirectory = 'outputs/demo')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $projectRoot '.runtime'
$pythonExecutable = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable)) { $pythonExecutable = (Get-Command python).Source }
$grafanaExecutable = Get-ChildItem -LiteralPath (Join-Path $runtimeRoot 'grafana') -Recurse -Filter grafana.exe | Select-Object -First 1 -ExpandProperty FullName
$prometheusExecutable = Get-ChildItem -LiteralPath (Join-Path $runtimeRoot 'prometheus') -Recurse -Filter prometheus.exe | Select-Object -First 1 -ExpandProperty FullName
if (-not $grafanaExecutable -or -not $prometheusExecutable) { throw 'Run grafana/install_local.py first.' }
$resolvedOutput = (Resolve-Path -LiteralPath (Join-Path $projectRoot $OutputDirectory)).Path
if (-not (Test-Path -LiteralPath (Join-Path $resolvedOutput 'summary.json'))) { throw 'Run the procurement pipeline first.' }
foreach ($port in @(3000, 9090, 9169)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Stop the prior project services before restarting."
    }
}
& $pythonExecutable (Join-Path $PSScriptRoot 'configure_local.py')
if ($LASTEXITCODE -ne 0) { throw 'Local configuration failed.' }
$grafanaHome = Split-Path -Parent (Split-Path -Parent $grafanaExecutable)
$prometheusHome = Split-Path -Parent $prometheusExecutable
$exporterPath = Join-Path $PSScriptRoot 'exporter.py'
$exporterArgs = '"{0}" --output "{1}"' -f $exporterPath, $resolvedOutput
$exporterProcess = Start-Process -FilePath $pythonExecutable -ArgumentList $exporterArgs -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'exporter.log') -RedirectStandardError (Join-Path $runtimeRoot 'exporter.err.log')
$prometheusArgs = '--config.file="{0}" --storage.tsdb.path="{1}" --web.listen-address=127.0.0.1:9090 --storage.tsdb.retention.time=7d' -f (Join-Path $runtimeRoot 'prometheus.yml'), (Join-Path $runtimeRoot 'prometheus-data')
$prometheusProcess = Start-Process -FilePath $prometheusExecutable -ArgumentList $prometheusArgs -WorkingDirectory $prometheusHome -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'prometheus.log') -RedirectStandardError (Join-Path $runtimeRoot 'prometheus.err.log')
$grafanaArgs = 'server --homepath "{0}" --config "{1}"' -f $grafanaHome, (Join-Path $runtimeRoot 'grafana.ini')
$grafanaProcess = Start-Process -FilePath $grafanaExecutable -ArgumentList $grafanaArgs -WorkingDirectory $grafanaHome -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'grafana.log') -RedirectStandardError (Join-Path $runtimeRoot 'grafana.err.log')
$state = @{}
foreach ($entry in @{ exporter = $exporterProcess; prometheus = $prometheusProcess; grafana = $grafanaProcess }.GetEnumerator()) {
    $state[$entry.Key] = @{ id = $entry.Value.Id; started = $entry.Value.StartTime.ToUniversalTime().ToString('o') }
}
$state | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeRoot 'processes.json')
foreach ($endpoint in @('http://127.0.0.1:9169/metrics', 'http://127.0.0.1:9090/-/ready', 'http://127.0.0.1:3000/api/health')) {
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try { $null = Invoke-WebRequest -Uri $endpoint -TimeoutSec 2; $ready = $true; break }
        catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw "Service did not become ready: $endpoint. Inspect .runtime logs and run stop_local.ps1 before retrying." }
}
Write-Output 'Started local services. Dashboard: http://127.0.0.1:3000/d/procurement-local'
