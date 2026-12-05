#!/bin/sh
# Étape 7 - à lancer sur l'HÔTE (Git Bash), VM ÉTEINTE.
#   host/run_stat_tests.sh lancer    : boot (nouvel essai si bloqué), crng init done + 120 s
#                                      (horloge hôte), capture « après boot », envoi des données
#                                      early, installation des outils, lancement des tests
#                                      (unités systemd transitoires, survivent à la coupure ssh)
#   host/run_stat_tests.sh rapatrier : attend la fin des tests, copie les rapports dans
#                                      data/stat/ (pas de clés ; aléa brut uniquement), éteint la VM
# Données early : concaténation des urandom_early.bin (64 Kio) des boots B rsagen-5, ordre des boot_id.
set -u
VBM="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
SERIAL="/c/Users/roman/VirtualBox VMs/Crypto/serial_ttyS0.log"
cd "$(dirname "$0")/.."
LOG=host/stat_tests.log
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a "$LOG"; }
vmstate() { "$VBM" showvminfo Crypto --machinereadable | sed -n 's/^VMState="\(.*\)"/\1/p'; }
vmssh() { ssh -o BatchMode=yes -o ConnectTimeout=3 crypto-vm "$@"; }
R=/home/vboxuser/rsa-study/stat
NSEQ=250
UNITES="rsa-sts-early rsa-sts-apres rsa-dh-early rsa-dh-apres rsa-dh-flux"

case "${1:-}" in
lancer)
    # données early
    mkdir -p data/stat/early
    : > data/stat/early/urandom_early.bin; n=0
    for d in data/raw/B/*/; do
        grep -q '^# format=rsagen-5' "$d/initramfs/proc1.txt" 2>/dev/null || continue
        cat "$d/initramfs/urandom_early.bin" >> data/stat/early/urandom_early.bin; n=$((n+1))
    done
    log "early : $n captures, $(stat -c %s data/stat/early/urandom_early.bin) octets"

    [ "$(vmstate)" = poweroff ] || { log "ERREUR : VM non éteinte"; exit 1; }
    for essai in 1 2 3 4 5 6; do
        rm -f "$SERIAL"; t0=$(date +%s)
        "$VBM" startvm Crypto --type headless > /dev/null
        ok=""
        while [ $(( $(date +%s) - t0 )) -lt 90 ]; do grep -q 'RSAB apres_lecture' "$SERIAL" 2>/dev/null && { ok=1; break; }; sleep 1; done
        [ -n "$ok" ] && until vmssh true 2>/dev/null; do sleep 2; [ $(( $(date +%s) - t0 )) -gt 400 ] && { ok=""; break; }; done
        [ -n "$ok" ] && { log "essai $essai : boot ok en $(( $(date +%s) - t0 )) s"; break; }
        log "essai $essai : boot bloqué, extinction forcée"
        "$VBM" controlvm Crypto poweroff > /dev/null 2>&1; sleep 4
    done
    [ -n "$ok" ] || { log "ERREUR : aucun boot réussi"; exit 1; }

    until vmssh 'sudo dmesg | grep -q "random: crng init done"'; do sleep 2; done
    log "crng init done : $(vmssh 'sudo dmesg | grep "random: crng init done"') ; marge 120 s (horloge hôte)"
    sleep 120
    vmssh "mkdir -p $R/early" && scp -q vm/stat_tests.sh crypto-vm:$R/stat_tests.sh && vmssh "sed -i 's/\r$//' $R/stat_tests.sh"
    log "capture après boot : $(vmssh "sh $R/stat_tests.sh capture $n" | tr '\n' ' ')"
    scp -q data/stat/early/urandom_early.bin crypto-vm:$R/early/urandom_early.bin
    log "boot_id du boot de test : $(vmssh 'cat /proc/sys/kernel/random/boot_id')"
    log "outils : $(vmssh "sh $R/stat_tests.sh outils" 2>&1 | tr '\n' ' ')"
    for j in early apres; do
        vmssh "sudo systemd-run --uid=vboxuser --unit=rsa-sts-$j sh $R/stat_tests.sh sts $j $NSEQ" > /dev/null
        vmssh "sudo systemd-run --uid=vboxuser --unit=rsa-dh-$j sh $R/stat_tests.sh dieharder $j" > /dev/null
    done
    vmssh "sudo systemd-run --uid=vboxuser --unit=rsa-dh-flux sh $R/stat_tests.sh dieharder_flux" > /dev/null
    log "tests lancés : $UNITES" ;;
rapatrier)
    for u in $UNITES; do while vmssh "systemctl is-active -q $u"; do sleep 30; done; done
    for u in $UNITES; do log "$u : $(vmssh "systemctl show -p Result,ExecMainStatus $u 2>/dev/null | tr '\n' ' '")"; done
    for j in early apres; do
        mkdir -p data/stat/$j
        vmssh "cd $R/$j && tar -cf - --exclude='*.bin' ." | tar -C data/stat/$j -xf -
        vmssh "tar -C $R/sts_$j -cf - assess.log experiments/AlgorithmTesting" | tar -C data/stat/$j -xf -
    done
    vmssh "cd $R && tar -cf - sts-2_1_2.zip.sha256 sts/make.log" | tar -C data/stat -xf -
    vmssh "sha256sum $R/early/urandom_early.bin $R/apres/urandom_apres.bin" | tee -a "$LOG"
    scp -q crypto-vm:$R/apres/urandom_apres.bin data/stat/apres/urandom_apres.bin
    log "rapatrié dans data/stat/"
    vmssh 'sudo systemctl poweroff' > /dev/null 2>&1
    while [ "$(vmstate)" != poweroff ]; do sleep 2; done
    log "VM éteinte" ;;
flux)
    # dieharder -a sur /dev/urandom (entrée standard, -g 200), nouveau boot, crng init done + 120 s
    [ "$(vmstate)" = poweroff ] || { log "ERREUR : VM non éteinte"; exit 1; }
    for essai in 1 2 3 4 5 6; do
        rm -f "$SERIAL"; t0=$(date +%s)
        "$VBM" startvm Crypto --type headless > /dev/null
        ok=""
        while [ $(( $(date +%s) - t0 )) -lt 90 ]; do grep -q 'RSAB apres_lecture' "$SERIAL" 2>/dev/null && { ok=1; break; }; sleep 1; done
        [ -n "$ok" ] && until vmssh true 2>/dev/null; do sleep 2; [ $(( $(date +%s) - t0 )) -gt 400 ] && { ok=""; break; }; done
        [ -n "$ok" ] && { log "flux, essai $essai : boot ok en $(( $(date +%s) - t0 )) s"; break; }
        log "flux, essai $essai : boot bloqué, extinction forcée"
        "$VBM" controlvm Crypto poweroff > /dev/null 2>&1; sleep 4
    done
    [ -n "$ok" ] || { log "ERREUR : aucun boot réussi"; exit 1; }
    until vmssh 'sudo dmesg | grep -q "random: crng init done"'; do sleep 2; done
    log "flux : $(vmssh 'sudo dmesg | grep "random: crng init done"') ; boot_id $(vmssh 'cat /proc/sys/kernel/random/boot_id') ; marge 120 s"
    sleep 120
    scp -q vm/stat_tests.sh crypto-vm:$R/stat_tests.sh && vmssh "sed -i 's/\r$//' $R/stat_tests.sh"
    vmssh "sudo systemd-run --uid=vboxuser --unit=rsa-dh-flux-stdin --property=RemainAfterExit=yes sh $R/stat_tests.sh dieharder_flux" > /dev/null
    while :; do s=$(vmssh 'systemctl show -p SubState --value rsa-dh-flux-stdin' 2>/dev/null); case "$s" in exited|dead|failed) break ;; esac; sleep 30; done   # vide = ssh indisponible : on attend
    log "rsa-dh-flux-stdin : $(vmssh 'systemctl show -p Result,ExecMainStatus rsa-dh-flux-stdin' | tr '\n' ' ')"
    scp -q crypto-vm:$R/apres/dieharder_flux.txt data/stat/apres/dieharder_flux.txt
    log "flux : $(grep -cE 'PASSED|WEAK|FAILED' data/stat/apres/dieharder_flux.txt) résultats rapatriés"
    vmssh 'sudo systemctl poweroff' > /dev/null 2>&1
    while [ "$(vmstate)" != poweroff ]; do sleep 2; done
    log "VM éteinte" ;;
*) echo "usage : $0 lancer|rapatrier|flux" >&2; exit 2 ;;
esac
