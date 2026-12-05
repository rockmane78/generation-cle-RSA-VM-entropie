#!/bin/sh
# Campagne A (témoin) - à lancer DANS la VM, en root, par host/run_campaign_A.sh.
# Lance NPROC processus rsagen en parallèle (un fichier de sortie par processus),
# chacun générant KEYS clés par taille. Refuse de démarrer si « crng init done »
# n'est pas dans le tampon du noyau.
#
# Usage : campaign_A.sh KEYS_PAR_PROCESSUS [NPROC] [TAILLES]
set -eu
KEYS=${1:?nombre de clés par processus et par taille}
NPROC=${2:-4}
SIZES=${3:-256,512,1024}
RSAGEN=/home/vboxuser/rsa-study/src/rsagen

if ! dmesg | grep -q 'random: crng init done'; then
    echo "ERREUR : crng init done absent, la campagne A doit tourner après l'initialisation" >&2
    exit 1
fi

BOOT_ID=$(cat /proc/sys/kernel/random/boot_id)
OUT=/var/log/rsa_study/A/$BOOT_ID
mkdir -p "$OUT"
{
    echo "cas=A"
    echo "boot_id=$BOOT_ID"
    echo "keys_per_process_per_size=$KEYS"
    echo "nproc=$NPROC"
    echo "sizes=$SIZES"
    echo "launch_proc_uptime=$(cut -d' ' -f1 /proc/uptime)"
    echo "launch_realtime=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
    dmesg | grep 'random: crng init done' | sed 's/^/dmesg: /'
} > "$OUT/campaign.txt"

i=1
while [ "$i" -le "$NPROC" ]; do
    "$RSAGEN" -c A -b "$SIZES" -n "$KEYS" -o "$OUT/proc$i.txt" 2> "$OUT/proc$i.log" &
    i=$((i + 1))
done
wait
echo "end_proc_uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$OUT/campaign.txt"
echo "end_realtime=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)" >> "$OUT/campaign.txt"
echo "done=1" >> "$OUT/campaign.txt"
