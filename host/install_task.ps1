# Crée la tâche planifiée Windows « RSA-Campagne-B » qui lance host/start_campaign.ps1
# (donc host/campaign_night.sh) :
#  - une fois, 30 s après la création ;
#  - à chaque ouverture de session (reprise automatique après une coupure ou un redémarrage).
# La tâche est indépendante de toute session Claude Code ou terminal.
# Supprimer la tâche : Unregister-ScheduledTask -TaskName RSA-Campagne-B -Confirm:$false
$launcher = Join-Path $PSScriptRoot "start_campaign.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$launcher`""
$triggers = @(
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(30)),
    (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME)
)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Days 2) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "RSA-Campagne-B" -Action $action -Trigger $triggers `
    -Settings $settings -Description "Etude RSA/entropie : campagne B (reprise automatique)" -Force
