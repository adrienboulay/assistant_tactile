# Regles de pare-feu de l'assistant tactile (a lancer en administrateur).
# Autorise UNIQUEMENT les appareils du reseau local (Wi-Fi, partage de connexion iPhone)
# et du reseau prive Tailscale (100.64.0.0/10) :
#  - TCP 8765 : la page et la connexion du telephone
#  - UDP 5353 : l'annonce du nom fixe "...-tactile.local" (mDNS / Bonjour)
# Rien n'est ouvert vers Internet. Option -Retirer pour tout enlever.
param([int]$Port = 8765, [switch]$Retirer)
$ErrorActionPreference = "Stop"

Get-NetFirewallRule -DisplayName "Assistant tactile*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Retirer) { Write-Host "Regles de pare-feu retirees."; exit 0 }

New-NetFirewallRule -DisplayName "Assistant tactile" -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort $Port -RemoteAddress LocalSubnet,100.64.0.0/10 -Profile Any | Out-Null
New-NetFirewallRule -DisplayName "Assistant tactile (nom .local)" -Direction Inbound -Action Allow `
    -Protocol UDP -LocalPort 5353 -RemoteAddress LocalSubnet -Profile Any | Out-Null
Write-Host "Regles de pare-feu ajoutees (reseau local + Tailscale uniquement)."
