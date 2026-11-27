# Bring the AI up on THIS PC for a presentation, with nothing cold: tuned engine, both models loaded into the GPU and kept there, AI server on 127.0.0.1.
# tools\start_public.ps1 calls this when no AI server answers. Safe to run again: it does nothing if the AI server is already healthy.
#   the 4B model answers chat in about 2 s once loaded (measured), and writes problems when background writing is on.
param([string]$Model = "qwen3.5:4b", [string]$ChatModel = "qwen3.5:4b", [int]$Port = 8766)   # ONE model: on this PC loading a second one while the first is in the GPU crashes the NVIDIA driver (0xc0000005)

function Ai-Healthy { try { (Invoke-RestMethod "http://127.0.0.1:$Port/healthz" -TimeoutSec 2).status -eq "ok" } catch { $false } }   # port 8765 can be some other program: only this answer counts
if (Ai-Healthy) { Write-Host "AI server already running on $Port"; return }

$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root ".secrets"; New-Item -ItemType Directory -Force $dir | Out-Null   # the same folder start_public.ps1 uses
$tokenFile = Join-Path $dir "fixit_ai_token.txt"
if (-not (Test-Path $tokenFile)) { python -m ai_server token | Set-Content -Path $tokenFile -NoNewline }
$env:AI_TOKEN = (Get-Content $tokenFile -Raw).Trim()

# Engine: flash attention, half-size KV cache, one request at a time, BOTH models resident for a day (they fit together in 16 GB).
Get-Process -Name "ollama", "ollama app" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
$env:OLLAMA_FLASH_ATTENTION = "1"; $env:OLLAMA_KV_CACHE_TYPE = "q8_0"; $env:OLLAMA_NUM_PARALLEL = "1"; $env:OLLAMA_MAX_LOADED_MODELS = "1"; $env:OLLAMA_KEEP_ALIVE = "24h"; $env:OLLAMA_HOST = "127.0.0.1:11434"
Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
for ($i = 0; $i -lt 30; $i++) { try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Seconds 1 } }

# Load them now, so the first student never waits for a model to load (about 13 s each, cold).
foreach ($m in ($Model, $ChatModel | Select-Object -Unique)) {
    try { Invoke-RestMethod http://127.0.0.1:11434/api/generate -Method Post -ContentType "application/json" -TimeoutSec 180 -Body (@{ model = $m; prompt = "ok"; stream = $false; keep_alive = "24h"; think = $false; options = @{ num_ctx = 3072; num_predict = 1 } } | ConvertTo-Json -Depth 4) | Out-Null; Write-Host "Loaded $m" }
    catch { Write-Host "Could not preload $m : $_"; if ($m -eq $ChatModel) { $chatFailed = $true } }
}

if ($chatFailed) { Write-Host "The chat model would not load (the engine itself is failing), so the AI stays OFF and the game plays with its authored lines: that is faster than waiting for a model that cannot answer." -ForegroundColor Yellow; return }
$env:AI_MODEL = $Model; $env:AI_ALLOWED_MODELS = "$Model,$ChatModel"; $env:AI_BIND = "127.0.0.1"; $env:AI_PORT = "$Port"; $env:AI_KEEP_ALIVE = "24h"
Start-Process -FilePath "python" -ArgumentList "-m", "ai_server" -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dir "fixit_ai_server.log") -RedirectStandardError (Join-Path $dir "fixit_ai_server.err.log")
for ($i = 0; $i -lt 30 -and -not (Ai-Healthy); $i++) { Start-Sleep -Seconds 1 }
Write-Host $(if (Ai-Healthy) { "AI server up on 127.0.0.1:$Port" } else { "AI server NOT answering: see $dir\fixit_ai_server.err.log" })
