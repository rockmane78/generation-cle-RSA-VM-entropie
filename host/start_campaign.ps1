# Lanceur appelé par la tâche planifiée « RSA-Campagne-B » (fenêtre cachée).
$repo = (Split-Path -Parent $PSScriptRoot) -replace '\\', '/'
& "C:\Program Files\Git\bin\bash.exe" -lc "cd '$repo' && sh host/campaign_night.sh >> host/campaign_night.out 2>&1"
