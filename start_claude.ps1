# Start Claude Code with proxy configuration via apiKeyHelper
# Run this in Terminal 2 AFTER starting the proxy
#
# HOW IT WORKS:
#   1. --bare flag: Bypasses OAuth/keychain AND Anthropic API key format
#      validation. Only reads ANTHROPIC_API_KEY or the apiKeyHelper script.
#      THIS IS REQUIRED for interactive AND non-interactive mode when
#      using a custom proxy (Anthropic rejects non-"sk-ant-" keys otherwise).
#   2. apiKeyHelper in ~/.claude/settings.json: Points to api-key-helper.bat
#      which echoes "sk-nvidia-nim" - Claude uses this as the Bearer token
#   3. ANTHROPIC_BASE_URL: Points Claude to the local proxy at 127.0.0.1:4000
#      instead of api.anthropic.com
#   4. ANTHROPIC_MODEL: Tells Claude which model to request from the proxy

param(
    [switch]$Test,    # -Test: Quick non-interactive test (claude -p "hi")
    [string]$Prompt   # Custom prompt for a single interaction
)

$EnvFile = Join-Path $PSScriptRoot ".env"

# Load .env variables
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | Where-Object { $_ -match '^\s*[^#]\w+=.+' } | ForEach-Object {
        $parts = $_ -split '=', 2
        $key = $parts[0].Trim().Trim('"')
        $val = $parts[1].Trim().Trim('"')
        [System.Environment]::SetEnvironmentVariable($key, $val, "Process")
    }
}

# Clear any conflicting auth token (OAuth/keychain)
$env:ANTHROPIC_AUTH_TOKEN = ""

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Claude Code + NVIDIA NIM GPT-OSS 120B" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Model: claude-3-5-sonnet-20241022" -ForegroundColor Gray
Write-Host "  Proxy: http://127.0.0.1:4000" -ForegroundColor Gray
Write-Host "  Fallback: DeepSeek (on 429/5xx errors)" -ForegroundColor Gray
Write-Host ""

if ($Test) {
    # Quick non-interactive test
    & claude --bare -p "hi" --model $env:ANTHROPIC_MODEL
} elseif ($Prompt) {
    # Single non-interactive prompt
    & claude --bare -p $Prompt --model $env:ANTHROPIC_MODEL
} else {
    # Interactive session (--bare is REQUIRED to skip Anthropic key format validation)
    & claude --bare --model $env:ANTHROPIC_MODEL
}
