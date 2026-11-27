# Take the public site offline and show what is still exposed. Safe to run any time, as often as you like.
#   1. stops the Cloudflare tunnel (and Caddy, if you ever used it)  -> the site is down at once
#   2. stops ONLY the public game (port 8100); your private game on 8000 / Tailscale is left alone
#   3. removes the "Fixit web" Windows Firewall rule if an older setup added it (needs an administrator PowerShell)
# Nothing here touches Cloudflare itself: to retire the name, delete the DNS record there (docs\deploy.md, "Turn it off").
Write-Host "== Stopping the public site"
foreach ($n in "cloudflared", "caddy") { Get-Process $n -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host "stopped $n (pid $($_.Id))" } }
foreach ($port in 8100, 8101) { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force; Write-Host "stopped the server on $port (pid $($_.OwningProcess))" } }   # 8100 public game, 8101 staff pages

$rule = Get-NetFirewallRule -DisplayName "Fixit web" -ErrorAction SilentlyContinue
if ($rule) {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($admin) { Remove-NetFirewallRule -DisplayName "Fixit web"; Write-Host "removed the firewall rule" }
    else { Write-Host "firewall rule 'Fixit web' is still there (not needed with the tunnel): run this script again in an administrator PowerShell to remove it" }
}

Write-Host "`n== What is still exposed on this PC"
$open = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 80, 443, 8100 -and $_.LocalAddress -ne "127.0.0.1" -and $_.LocalAddress -ne "::1" }
if ($open) { $open | Select-Object LocalAddress, LocalPort, OwningProcess | Format-Table -AutoSize } else { Write-Host "nothing is listening on 80, 443 or 8100 for outside connections" }
Write-Host ("firewall rule 'Fixit web': " + $(if (Get-NetFirewallRule -DisplayName "Fixit web" -ErrorAction SilentlyContinue) { "STILL PRESENT" } else { "removed / never added" }))
try { $r = (Resolve-DnsName fixwithscrum.xrnozy.me -ErrorAction Stop | Where-Object { $_.Type -in "A", "CNAME" }); Write-Host "DNS fixwithscrum.xrnozy.me still resolves: delete the record in Cloudflare DNS to retire the name (the site is already down)" }
catch { Write-Host "DNS fixwithscrum.xrnozy.me: no record" }
