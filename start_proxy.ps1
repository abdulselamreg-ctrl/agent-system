# Start the proxy server
# Run this in Terminal 1, then run claude in Terminal 2

$EnvFile = Join-Path $PSScriptRoot ".env"

# Load .env variables
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | Where-Object { $_ -match '^\s*[^#]\w+=.+' } | ForEach-Object {
        $parts = $_ -split '=', 2
        $key = $parts[0].Trim().Trim('"')
        $val = $parts[1].Trim().Trim('"')
        [System.Environment]::SetEnvironmentVariable($key, $val, "Process")
    }
    Write-Host "✓ Loaded .env" -ForegroundColor Green
}

# Check if already running
$existing = Get-NetTCPConnection -LocalPort 4000 -ErrorAction SilentlyContinue
if ($existing -and $existing.State -eq "Listen") {
    Write-Host "✓ Proxy already running on port 4000" -ForegroundColor Green
    exit 0
}

Write-Host "Starting proxy on http://127.0.0.1:4000 ..." -ForegroundColor Cyan
python "$PSScriptRoot\openai_proxy.py"