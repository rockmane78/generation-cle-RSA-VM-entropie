#!/bin/sh
# Orchestration de la campagne B, indépendante de toute session interactive.
# Lancée par la tâche planifiée Windows « RSA-Campagne-B » (au lancement et à chaque ouverture
# de session, pour reprendre après une coupure).
#   1. démarrages SANS touche jusqu'à l'heure limite ; un boot dont le CRNG n'est pas prêt
#      après 90 s (horloge hôte) est compté « bloqué », éteint de force, et on recommence ;
#   2. puis 3 démarrages à attente longue (arrêt de l'attente dès crng_ready ou après 1 h),
#      pour mesurer la durée réelle d'un blocage.
# Idempotent : relancé après la fin, il ne fait rien.
set -u
cd "$(dirname "$0")/.."
DEADLINE=${DEADLINE:-$(date -d '2026-12-05T13:00:00Z' +%s)}   # samedi 5/12 14:00 heure de Paris
NOKEY_TARGET=3
LOCK=host/campaign.lock
NOKEY_DONE=host/nokey_done.count
LOG=host/campaign_B.log

# verrou : un seul exemplaire à la fois
if [ -f "$LOCK" ] && kill -0 "$(cat "$LOCK")" 2>/dev/null; then
    echo "déjà en cours (pid $(cat "$LOCK"))"; exit 0
fi
echo $$ > "$LOCK"
trap 'rm -f "$LOCK"' EXIT

echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) orchestrateur démarré (pid $$), heure limite $(date -u -d @"$DEADLINE" +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"

# 1. campagne principale avec touche
if [ "$(date +%s)" -lt "$DEADLINE" ]; then
    MODE=principal DEADLINE=$DEADLINE KEYPRESS_EVERY=0 TIMEOUT=90 TIMEOUT_AFTER_CRNG=120 \
        sh host/run_campaign_B.sh
fi
[ -f host/STOP ] && exit 0

# 2. démarrages sans touche (reprise : compteur dans host/nokey_done.count)
done_n=$(cat "$NOKEY_DONE" 2>/dev/null || echo 0)
while [ "$done_n" -lt "$NOKEY_TARGET" ]; do
    [ -f host/STOP ] && exit 0
    MODE=attente_longue MAX_BOOTS=1 KEYPRESS_EVERY=0 TIMEOUT=3600 TIMEOUT_AFTER_CRNG=300 \
        sh host/run_campaign_B.sh
    done_n=$((done_n + 1))
    echo "$done_n" > "$NOKEY_DONE"
done
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) orchestrateur : campagne B terminée" >> "$LOG"
