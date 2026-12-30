# Etapes "systeme" de l'installation, appelees par installer.bat.
#  -Test : ne touche ni au pare-feu, ni au demarrage, ni au Bureau (verification de l'installation)
#  -Retirer : enleve le demarrage automatique, l'icone du Bureau et les regles de pare-feu
param([switch]$Test, [switch]$Retirer)
$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$startupLnk = Join-Path ([Environment]::GetFolderPath("Startup")) "Assistant tactile.lnk"
$desktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Assistant tactile.lnk"
$firewall = Join-Path $PSScriptRoot "pare-feu.ps1"

function Stop-Server {
    # Arrete un serveur deja lance en arriere-plan (pour charger la nouvelle version).
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*server.main*--background*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Invoke-Elevated([string]$file, [string]$extra = "") {
    try {
        $p = Start-Process powershell -Verb RunAs -Wait -PassThru `
            -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$file`" $extra"
        return ($p.ExitCode -eq 0)
    } catch { return $false }   # fenetre Windows refusee
}

function New-Shortcut([string]$path, [string]$arguments, [string]$description) {
    $shell = New-Object -ComObject WScript.Shell
    $s = $shell.CreateShortcut($path)
    $s.TargetPath = $pythonw
    $s.Arguments = $arguments
    $s.WorkingDirectory = $root
    $s.Description = $description
    $s.Save()
}

if ($Retirer) {
    Stop-Server
    Remove-Item $startupLnk, $desktopLnk -ErrorAction SilentlyContinue
    if (Invoke-Elevated $firewall "-Retirer") { Write-Host "  Pare-feu : regles retirees." }
    Write-Host "  Demarrage automatique et icone du Bureau retires."
    exit 0
}

if ($Test) { Write-Host "  [mode test] pare-feu, demarrage et Bureau ignores."; exit 0 }

Write-Host "  [3/5] Pare-feu : accepte la fenetre Windows qui s'ouvre (reseau local uniquement)..."
if (Invoke-Elevated $firewall) { Write-Host "        Pare-feu configure." }
else { Write-Host "        Pare-feu non modifie (fenetre refusee). Relance installer.bat pour le faire plus tard." }

New-Shortcut $startupLnk "-m server.main --background" "Assistant tactile (demarre avec Windows)"
New-Shortcut $desktopLnk "-m server.main --background --open" "Assistant tactile : connecter mon telephone"
Write-Host "  [4/5] Demarrage automatique avec Windows + icone 'Assistant tactile' sur le Bureau."

Stop-Server
Start-Process -FilePath $pythonw -ArgumentList "-m server.main --background --open" -WorkingDirectory $root
Write-Host "  [5/5] Serveur lance : la page 'Connecter mon telephone' va s'ouvrir."
exit 0
