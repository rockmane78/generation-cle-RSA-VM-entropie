#!/bin/sh
# Appelé par rsa-b-collect.service. Installé dans /usr/local/sbin/rsa_b_collect.sh
set -eu
BOOT_ID=$(cat /proc/sys/kernel/random/boot_id)
DEST=/var/log/rsa_study/B/$BOOT_ID
mkdir -p "$DEST"
if [ -d /run/rsa_study_B ]; then
    cp -a /run/rsa_study_B/. "$DEST/"
else
    echo "absent" > "$DEST/run_rsa_study_B_absent"
fi
dmesg > "$DEST/dmesg.txt"
{
    echo "boot_id=$BOOT_ID"
    echo "collect_proc_uptime=$(cut -d' ' -f1 /proc/uptime)"
    echo "collect_realtime=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
    echo "rsagen_sha256=$(sha256sum /usr/local/sbin/rsagen | cut -d' ' -f1)"
} > "$DEST/collect.txt"
sync
echo "$DEST" > /run/rsa_study_done
/usr/local/sbin/rsa_mark.sh collecte_fin
