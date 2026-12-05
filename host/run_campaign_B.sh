#!/bin/sh
# Boucle de démarrages du cas B - à lancer sur l'HÔTE (Git Bash).
#   démarrer la VM en headless -> horodater (horloge hôte) le marqueur « crng_ready » envoyé
#   par l'initramfs sur le port série -> attendre /run/rsa_study_done -> rapatrier les
#   résultats -> éteindre proprement -> recommencer.
#
# Reprise : chaque boot collecté est un dossier data/raw/B/<boot_id> ; relancer le script
# reprend là où il s'était arrêté (une VM restée allumée est d'abord collectée puis éteinte).
# Arrêt propre : créer le fichier host/STOP (le cycle en cours se termine).
#
# Variables :
#   MODE=avec_touche|sans_touche   étiquette écrite dans le journal
#   DEADLINE=<epoch UTC>           ne pas démarrer de nouveau cycle après cette heure
#   MAX_BOOTS=<n>                  nombre maximal de cycles (défaut : illimité)
#   KEYPRESS_EVERY=10              touche Maj gauche toutes les N s pendant le boot (0 = jamais)
#   TIMEOUT=600                    attente maximale de crng_ready (s, horloge hôte)
#   TIMEOUT_AFTER_CRNG=300         attente maximale de la collecte après crng_ready (s)
set -u
MODE=${MODE:-avec_touche}
DEADLINE=${DEADLINE:-9999999999}
MAX_BOOTS=${MAX_BOOTS:-999999}
KEYPRESS_EVERY=${KEYPRESS_EVERY:-10}
TIMEOUT=${TIMEOUT:-600}
TIMEOUT_AFTER_CRNG=${TIMEOUT_AFTER_CRNG:-300}

VBM="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
VM=Crypto
SERIAL="/c/Users/roman/VirtualBox VMs/Crypto/serial_ttyS0.log"
cd "$(dirname "$0")/.."
RAW=data/raw/B
LOG=host/campaign_B.log
mkdir -p "$RAW"

vmstate() { "$VBM" showvminfo "$VM" --machinereadable | sed -n 's/^VMState="\(.*\)"/\1/p'; }
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a "$LOG"; }
vmssh() { ssh -o BatchMode=yes -o ConnectTimeout=3 crypto-vm "$@" 2>/dev/null; }

collect() { # $1 = chemin du dossier de résultats dans la VM ; affiche le nombre de clés
    bid=$(basename "$1")
    mkdir -p "$RAW/$bid"
    vmssh "sudo tar -C '$1' -cf - ." | tar -C "$RAW/$bid" -xf -
    cat "$RAW/$bid"/*/proc*.txt 2>/dev/null | grep -c '^K '
}

poweroff_vm() { # extinction propre si SSH répond (forcée après 180 s), sinon forcée tout de suite
    if ! vmssh 'sudo systemctl poweroff' > /dev/null && [ "$(vmstate)" != "poweroff" ]; then
        sleep 2
        if [ "$(vmstate)" != "poweroff" ]; then
            "$VBM" controlvm "$VM" poweroff > /dev/null 2>&1; sleep 3; echo "forcée_sans_ssh"; return
        fi
    fi
    t=$(date +%s)
    while [ "$(vmstate)" != "poweroff" ] && [ $(( $(date +%s) - t )) -lt 180 ]; do sleep 2; done
    if [ "$(vmstate)" != "poweroff" ]; then
        "$VBM" controlvm "$VM" poweroff > /dev/null 2>&1; sleep 3; echo "forcée"
    else
        echo "propre"
    fi
}

# Reprise après coupure : VM restée allumée
if [ "$(vmstate)" != "poweroff" ]; then
    d=$(vmssh 'cat /run/rsa_study_done 2>/dev/null')
    if [ -n "$d" ] && [ ! -d "$RAW/$(basename "$d")" ]; then
        log "reprise : VM allumée, collecte de $(basename "$d") ($(collect "$d") clés)"
    fi
    log "reprise : extinction $(poweroff_vm)"
fi

k=1
while [ "$k" -le "$MAX_BOOTS" ]; do
    [ -f host/STOP ] && { log "[$MODE] STOP trouvé, arrêt"; break; }
    [ "$(date +%s)" -ge "$DEADLINE" ] && { log "[$MODE] heure limite atteinte, arrêt"; break; }

    rm -f "$SERIAL"
    t0=$(date +%s)
    "$VBM" startvm "$VM" --type headless > /dev/null || { log "[$MODE] échec startvm"; exit 1; }

    # 1) attendre le marqueur crng_ready sur le port série (horloge hôte)
    t_crng=""
    last_key=$t0
    while [ $(( $(date +%s) - t0 )) -lt "$TIMEOUT" ]; do
        if [ "$KEYPRESS_EVERY" -gt 0 ] && [ $(( $(date +%s) - last_key )) -ge "$KEYPRESS_EVERY" ]; then
            "$VBM" controlvm "$VM" keyboardputscancode 2a aa > /dev/null 2>&1
            last_key=$(date +%s)
        fi
        if grep -q 'RSAB apres_lecture' "$SERIAL" 2>/dev/null; then t_crng=$(date +%s); break; fi
        sleep 1
    done

    # 2) attendre la collecte dans la VM
    dest=""
    if [ -n "$t_crng" ]; then
        while [ $(( $(date +%s) - t_crng )) -lt "$TIMEOUT_AFTER_CRNG" ]; do
            if [ "$KEYPRESS_EVERY" -gt 0 ] && [ $(( $(date +%s) - last_key )) -ge "$KEYPRESS_EVERY" ]; then
                "$VBM" controlvm "$VM" keyboardputscancode 2a aa > /dev/null 2>&1
                last_key=$(date +%s)
            fi
            dest=$(vmssh 'cat /run/rsa_study_done 2>/dev/null') && [ -n "$dest" ] && break
            sleep 2
        done
    fi
    t_ready=$(date +%s)

    if [ -n "$dest" ]; then
        nk=$(collect "$dest")
        status="ok boot_id=$(basename "$dest") cles=$nk"
    elif [ -n "$t_crng" ]; then
        status="ECHEC collecte (crng_ready vu, pas de rsa_study_done en ${TIMEOUT_AFTER_CRNG} s)"
    else
        status="BLOQUE crng_ready non vu en ${TIMEOUT} s"
    fi
    crng_txt=$([ -n "$t_crng" ] && echo "$((t_crng - t0))s" || echo "non_vu")
    ext=$(poweroff_vm)
    t1=$(date +%s)

    # étape atteinte, d'après la console série (marqueurs RSAB et lignes RSAG de rsagen)
    S=$(tr -d '\r' < "$SERIAL" 2>/dev/null)
    last=$(printf '%s\n' "$S" | grep -o '^RSAB [a-z_]*' | tail -n 1 | cut -d' ' -f2)
    if printf '%s\n' "$S" | grep -q '^RSAB collecte_fin'; then etape=complet
    elif printf '%s\n' "$S" | grep -q -E '^RSAB (initramfs_fin|systemd_debut|systemd_fin)'; then etape="apres_initramfs(dernier=$last)"
    elif printf '%s\n' "$S" | grep -q -E '^RSAG B-initramfs [0-9]+ K '; then etape="apres_lecture_cle_generee(dernier=$last)"
    elif printf '%s\n' "$S" | grep -q '^RSAB avant_lecture'; then etape=pendant_lecture_urandom
    elif printf '%s\n' "$S" | grep -q '^RSAB initramfs_debut'; then etape=avant_lecture_urandom
    else etape=avant_script_initramfs
    fi
    markers=$(printf '%s\n' "$S" | grep '^RSAB' | tr '\n' ' ')

    # conserver la console série de CHAQUE boot (y compris les bloqués)
    if [ -n "$dest" ]; then
        cp "$SERIAL" "$RAW/$(basename "$dest")/serial_ttyS0.log" 2>/dev/null
    else
        mkdir -p data/raw/B_bloques
        cp "$SERIAL" "data/raw/B_bloques/$(date -u -d @"$t0" +%Y%m%dT%H%M%SZ)_serial_ttyS0.log" 2>/dev/null
    fi
    log "[$MODE] $status ; etape=$etape ; touche=${KEYPRESS_EVERY}s crng_ready_hote=$crng_txt pret_en=$((t_ready - t0))s extinction=$ext cycle=$((t1 - t0))s ; marqueurs: $markers"
    k=$((k + 1))
done
