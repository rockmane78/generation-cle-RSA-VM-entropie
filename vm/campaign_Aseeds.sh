#!/bin/sh
# Campagne A-graines (témoin principal) - à lancer DANS la VM, en root, par
# host/run_campaign_Aseeds.sh, au moins 2 min (horloge hôte) après « crng init done ».
# NPROC processus courts au total, 1 graine par processus, 1 clé par taille ;
# PAR processus en parallèle. Un fichier de sortie par processus.
#
# Usage : campaign_Aseeds.sh [NPROC] [PAR] [TAILLES]
set -eu
NPROC=${1:-20000}
PAR=${2:-4}
SIZES=${3:-256,512,1024}
RSAGEN=/usr/local/sbin/rsagen

if ! dmesg | grep -q 'random: crng init done'; then
    echo "ERREUR : crng init done absent" >&2; exit 1
fi
BOOT_ID=$(cat /proc/sys/kernel/random/boot_id)
OUT=/var/log/rsa_study/A-graines/$BOOT_ID
mkdir -p "$OUT/proc"
{
    echo "cas=A-graines"
    echo "boot_id=$BOOT_ID"
    echo "nproc=$NPROC"
    echo "parallel=$PAR"
    echo "keys_per_process_per_size=1"
    echo "sizes=$SIZES"
    echo "e=65537"
    echo "rsagen_sha256=$(sha256sum $RSAGEN | cut -d' ' -f1)"
    echo "cmdline=$(cat /proc/cmdline)"
    echo "launch_proc_uptime=$(cut -d' ' -f1 /proc/uptime)"
    echo "launch_realtime=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
    dmesg | grep 'random: crng init done' | sed 's/^/dmesg: /'
} > "$OUT/campaign.txt"

seq 1 "$NPROC" | xargs -P "$PAR" -I{} "$RSAGEN" -c A-graines -b "$SIZES" -n 1 -o "$OUT/proc/g{}.txt"
echo "rsagen_failures=$(grep -L '^# complete=1' "$OUT"/proc/g*.txt | wc -l)" >> "$OUT/campaign.txt"
echo "end_proc_uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$OUT/campaign.txt"
echo "end_realtime=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)" >> "$OUT/campaign.txt"
echo "done=1" >> "$OUT/campaign.txt"
