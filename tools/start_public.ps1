# Start the game in PUBLIC mode behind Caddy (see deploy\Caddyfile and docs\deploy.md). The game listens on this PC only (127.0.0.1:8100); Caddy is the only thing the internet reaches.
# FIXIT_PUBLIC=1 makes the server refuse weak secrets and the debug shortcuts, and registration needs a class code.
param([string]$AiUrl = "", [switch]$Demo, [switch]$RateDemo)   # -RateDemo: the rate-limit banner trips after a few fast clicks (for showing it live)   # -Demo: no background problem writing, so the GPU only answers chat (use it while presenting)
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) ".secrets"   # keys, mail login and token live in the project (git-ignored), so every way of starting the game sees the SAME files
New-Item -ItemType Directory -Force $dir | Out-Null
function Secret($name, $bytes) {   # made once, then reused; never printed
    $f = Join-Path $dir $name
    if (-not (Test-Path $f)) {
        $buf = New-Object byte[] $bytes
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $rng.GetBytes($buf); $rng.Dispose()   # the static GetBytes only exists in newer .NET than Windows PowerShell 5.1 has
        [IO.File]::WriteAllText($f, [Convert]::ToBase64String($buf))
    }
    (Get-Content $f -Raw).Trim()
}
$env:FIXIT_PUBLIC = "1"
$env:FIXIT_PASSWORD_RULES = "1"   # passwords need a lowercase, a capital, a number and a special character
if ($RateDemo) { $env:FIXIT_RATE_DEMO = "1" } else { Remove-Item Env:FIXIT_RATE_DEMO -ErrorAction SilentlyContinue }
$env:FIXIT_CAPTCHA = "1"   # picture test on sign-up and password reset (srcixitpi\captcha.py)
$env:PORT = "8100"
Remove-Item Env:FIXIT_HOST, Env:FIXIT_DEBUG -ErrorAction SilentlyContinue
$env:SESSION_SECRET = Secret "fixit_session_secret.txt" 36
$env:FIXIT_DATA_KEY = Secret "fixit_data_key.txt" 36   # encrypts emails and names in the database; the same file start_all.ps1 uses. Back it up: without it that data cannot be read.
$env:FIXIT_ADMIN_KEY = Secret "fixit_admin_key.txt" 24   # opens /admin/ (the head admin page); instructors sign up with the 6-digit codes it makes
Remove-Item Env:INSTRUCTOR_CODE -ErrorAction SilentlyContinue
$tokenFile = Join-Path $dir "fixit_ai_token.txt"
if (-not $AiUrl) {   # the AI must answer /healthz: port 8765 can be some other program. If it is not running, bring it up warm (tools\start_ai_local.ps1)
    function Ai-Up($u) { try { (Invoke-RestMethod "$u/healthz" -TimeoutSec 2).status -eq "ok" } catch { $false } }
    $ai = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($ai -and (Ai-Up "http://$($ai.LocalAddress):8765")) { $AiUrl = "http://$($ai.LocalAddress):8765" }
    elseif (Get-Command ollama -ErrorAction SilentlyContinue) { & (Join-Path $PSScriptRoot "start_ai_local.ps1"); if (Ai-Up "http://127.0.0.1:8766") { $AiUrl = "http://127.0.0.1:8766" } }
}
if ($AiUrl -and (Test-Path $tokenFile)) {   # the AI is optional: without it the game plays with its authored content
    $token = (Get-Content $tokenFile -Raw).Trim()
    $env:FIXIT_AI_URL = $AiUrl; $env:FIXIT_AI_TOKEN = $token; $env:MODEL_URL = $AiUrl; $env:MODEL_TOKEN = $token
    $env:FIXIT_CHAT_MODEL = "qwen3.5:4b"   # chat teammates use the small fast model; the 9B is only for writing problems
    if ($AiUrl -match "^http://(127\.0\.0\.1|localhost)") { $env:FIXIT_AI_ALLOW_LOCAL = "1" }   # the AI server is on this same PC
}
if ($Demo) { $env:FIXIT_AI_GENERATE = "0"; $env:FIXIT_AI_PER_RUN = "0"; $env:FIXIT_AI_PROJECTS = "0" }   # the library already holds the generated problems
Write-Host $(if ($env:FIXIT_AI_URL) { "AI server: $AiUrl" } else { "AI server not found: playing with the authored content only (start tools\start_ai.ps1 first for AI problems)" })
Write-Host "Staff pages (head admin + security monitor) are NOT on the public site. They run on this PC only: http://127.0.0.1:8101/admin/ and http://127.0.0.1:8101/security/   admin key: $(Join-Path $dir 'fixit_admin_key.txt')"
# Outgoing mail for the verification and password-reset emails: KEY=VALUE lines in %LOCALAPPDATA%\fixit_mail.txt (template: deploy\fixit_mail.example.txt).
# Only these names are read, so the file cannot change anything else. It holds a password: keep it private and never commit it.
$mailFile = Join-Path $dir "fixit_mail.txt"
$allowed = "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM", "SMTP_STARTTLS", "FIXIT_BASE_URL"
if (Test-Path $mailFile) {
    foreach ($line in Get-Content $mailFile) {
        if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$' -and $Matches[1] -in $allowed) { Set-Item -Path "Env:$($Matches[1])" -Value $Matches[2] }
    }
}
if (-not $env:FIXIT_BASE_URL) { $env:FIXIT_BASE_URL = "https://fixwithscrum.xrnozy.me" }   # the address inside the emailed links
if ($env:SMTP_HOST) { Write-Host "Mail: sending through $($env:SMTP_HOST) as $($env:SMTP_FROM)" }
else { Write-Host "Mail is NOT set up ($mailFile not found). Nobody can confirm an email or reset a password, so students cannot log in. See docs\deploy.md, 'Email'." -ForegroundColor Yellow }
# the staff server: same database, its own port, never behind the tunnel (the tunnel only points at 8100)
$env:FIXIT_SURFACE = "staff"; $env:PORT = "8101"
Start-Process -FilePath python -ArgumentList "run_dev.py" -WorkingDirectory (Split-Path -Parent $PSScriptRoot) -WindowStyle Minimized
$env:FIXIT_SURFACE = "game"; $env:PORT = "8100"
python run_dev.py
