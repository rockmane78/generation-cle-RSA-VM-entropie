#!/bin/sh
# Campagne A - à lancer sur l'HÔTE (Git Bash), VM démarrée et accessible par « ssh crypto-vm ».
# 1. attend « crng init done » dans la VM ;
# 2. attend 120 s mesurées avec l'horloge de l'HÔTE (celle de la VM n'est pas fiable sous Hyper-V) ;
# 3. lance vm/campaign_A.sh dans une unité systemd transitoire (survit à la déconnexion SSH).
#
# Usage : host/run_campaign_A.sh KEYS_PAR_PROCESSUS [NPROC] [TAILLES]
set -eu
KEYS=${1:?nombre de clés par processus et par taille}
NPROC=${2:-4}
SIZES=${3:-256,512,1024}
cd "$(dirname "$0")/.."

scp -q -o BatchMode=yes vm/campaign_A.sh crypto-vm:rsa-study/campaign_A.sh
ssh -o BatchMode=yes crypto-vm 'sed -i "s/\r$//" ~/rsa-study/campaign_A.sh'

until ssh -o BatchMode=yes crypto-vm 'sudo dmesg | grep -q "random: crng init done"'; do
    echo "attente de crng init done..."; sleep 5
done
echo "crng init done présent : $(ssh -o BatchMode=yes crypto-vm 'sudo dmesg | grep "random: crng init done"')"
echo "marge de 120 s (horloge hôte), début : $(date -u +%H:%M:%S)"
sleep 120
echo "lancement : $(date -u +%Y-%m-%dT%H:%M:%SZ)"
ssh -o BatchMode=yes crypto-vm "sudo systemd-run --unit=rsa-campaign-A --collect sh /home/vboxuser/rsa-study/campaign_A.sh $KEYS $NPROC $SIZES"
