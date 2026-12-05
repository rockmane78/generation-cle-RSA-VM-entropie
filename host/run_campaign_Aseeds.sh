#!/bin/sh
# Campagne A-graines - à lancer sur l'HÔTE (Git Bash), VM ÉTEINTE.
# 1. démarre la VM (même ligne de commande du noyau que B) ; si le boot reste bloqué
#    (marqueur apres_lecture absent après 90 s, horloge hôte), extinction forcée et nouvel essai ;
# 2. attend « crng init done » puis 120 s d'horloge HÔTE ;
# 3. lance vm/campaign_Aseeds.sh (unité systemd transitoire), attend la fin, rapatrie les
#    résultats dans data/raw/A-graines/, éteint la VM.
# Le boot utilisé produit aussi une collecte B normale (rapatriée comme les autres).
# Usage : host/run_campaign_Aseeds.sh [NPROC] [PAR]
set -u
NPROC=${1:-20000}
PAR=${2:-4}
VBM="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
SERIAL="/c/Users/roman/VirtualBox VMs/Crypto/serial_ttyS0.log"
cd "$(dirname "$0")/.."
LOG=host/campaign_Aseeds.log
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a "$LOG"; }
vmstate() { "$VBM" showvminfo Crypto --machinereadable | sed -n 's/^VMState="\(.*\)"/\1/p'; }
vmssh() { ssh -o BatchMode=yes -o ConnectTimeout=3 crypto-vm "$@"; }

[ "$(vmstate)" = poweroff ] || { log "ERREUR : VM non éteinte"; exit 1; }
for essai in 1 2 3 4 5 6; do
    rm -f "$SERIAL"; t0=$(date +%s)
    "$VBM" startvm Crypto --type headless > /dev/null
    ok=""
    while [ $(( $(date +%s) - t0 )) -lt 90 ]; do grep -q 'RSAB apres_lecture' "$SERIAL" 2>/dev/null && { ok=1; break; }; sleep 1; done
    if [ -n "$ok" ]; then
        until vmssh true 2>/dev/null; do sleep 2; [ $(( $(date +%s) - t0 )) -gt 400 ] && { ok=""; break; }; done
    fi
    [ -n "$ok" ] && { log "essai $essai : boot ok en $(( $(date +%s) - t0 )) s"; break; }
    log "essai $essai : boot bloqué, extinction forcée"
    "$VBM" controlvm Crypto poweroff > /dev/null 2>&1; sleep 4
done
[ -n "$ok" ] || { log "ERREUR : aucun boot réussi"; exit 1; }

scp -q -o BatchMode=yes vm/campaign_Aseeds.sh crypto-vm:rsa-study/campaign_Aseeds.sh
vmssh 'sed -i "s/\r$//" ~/rsa-study/campaign_Aseeds.sh'
until vmssh 'sudo dmesg | grep -q "random: crng init done"'; do sleep 5; done
log "crng init done : $(vmssh 'sudo dmesg | grep "random: crng init done"') ; marge 120 s (horloge hôte)"
sleep 120
log "lancement de $NPROC processus ($PAR en parallèle)"
vmssh "sudo systemd-run --unit=rsa-campaign-Aseeds --collect sh /home/vboxuser/rsa-study/campaign_Aseeds.sh $NPROC $PAR"
t1=$(date +%s)
while vmssh 'systemctl is-active -q rsa-campaign-Aseeds.service'; do sleep 10; done
log "génération terminée en $(( $(date +%s) - t1 )) s (horloge hôte)"

bid=$(vmssh 'cat /proc/sys/kernel/random/boot_id')
mkdir -p "data/raw/A-graines/$bid"
vmssh "sudo tar -C /var/log/rsa_study/A-graines/$bid -czf - ." | tar -C "data/raw/A-graines/$bid" -xzf -
log "rapatrié : $(ls data/raw/A-graines/$bid/proc | wc -l) fichiers ; $(cat data/raw/A-graines/$bid/campaign.txt | grep -E '^(rsagen_failures|done)=' | tr '\n' ' ')"

# collecte B de ce boot, comme dans la boucle B
d=$(vmssh 'cat /run/rsa_study_done 2>/dev/null')
if [ -n "$d" ]; then
    mkdir -p "data/raw/B/$(basename "$d")"
    vmssh "sudo tar -C '$d' -cf - ." | tar -C "data/raw/B/$(basename "$d")" -xf -
    cp "$SERIAL" "data/raw/B/$(basename "$d")/serial_ttyS0.log"
    log "collecte B de ce boot : $(basename "$d")"
fi
vmssh 'sudo systemctl poweroff' > /dev/null 2>&1
while [ "$(vmstate)" != poweroff ]; do sleep 2; done
log "VM éteinte"
