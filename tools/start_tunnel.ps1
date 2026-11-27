# Connect this PC to the Cloudflare Tunnel "fixit": https://fixwithscrum.xrnozy.me -> http://127.0.0.1:8100 (the public game, tools\start_public.ps1).
# The tunnel only reaches OUT from this PC, so no router port is opened. One-time setup is in docs\deploy.md.
# It uses its OWN config file, never ~\.cloudflared\config.yml, so another tunnel you may have there (for other sites) is left alone.
param([string]$Name = "fixit", [string]$Hostname = "fixwithscrum.xrnozy.me")
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { Write-Host "cloudflared is not installed: see docs\deploy.md, step 1"; exit 1 }
$t = cloudflared tunnel list --name $Name -o json | ConvertFrom-Json | Select-Object -First 1
if (-not $t) { Write-Host "no tunnel named '$Name': run  cloudflared tunnel create $Name  (docs\deploy.md, setup 3)"; exit 1 }
$cred = Join-Path $env:USERPROFILE ".cloudflared\$($t.id).json"
if (-not (Test-Path $cred)) { Write-Host "missing the credentials file $cred"; exit 1 }
$cfg = Join-Path $env:LOCALAPPDATA "fixit_tunnel.yml"
@"
tunnel: $($t.id)
credentials-file: $cred
ingress:
  - hostname: $Hostname
    service: http://127.0.0.1:8100
  - service: http_status:404
"@ | Set-Content -Path $cfg -Encoding ascii
Write-Host "tunnel '$Name' ($($t.id)) serves only $Hostname"
cloudflared tunnel --config $cfg run $Name
