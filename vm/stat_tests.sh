#!/bin/sh
# Étape 7 - tests statistiques sur /dev/urandom BRUT (pas sur les modules), dans la VM.
# Sous-commandes (lancées par host/run_stat_tests.sh) :
#   capture N      : N lectures de 64 Kio de /dev/urandom par des processus séparés
#                    -> apres/urandom_apres.bin (même découpage que les captures early)
#   outils         : installe dieharder (paquet Debian) et compile NIST STS 2.1.2 dans $D/sts
#   sts JEU NSEQ   : NIST STS, NSEQ séquences de 10^6 bits, fichier JEU/urandom_*.bin
#   dieharder JEU  : dieharder -a sur le fichier JEU/urandom_*.bin (compte les rembobinages)
#   dieharder_flux : dieharder -a directement sur /dev/urandom (après boot, sans limite)
set -eu
D=/home/vboxuser/rsa-study/stat
mkdir -p "$D"; cd "$D"
STS_URL=https://csrc.nist.gov/CSRC/media/Projects/Random-Bit-Generation/documents/sts-2_1_2.zip

case "$1" in
capture)
    mkdir -p apres; : > apres/urandom_apres.bin
    {
        echo "debut_uptime=$(cut -d' ' -f1 /proc/uptime) realtime=$(date -u +%FT%TZ)"
        echo "crng_init_done=$(sudo dmesg | grep 'random: crng init done')"
        echo "getrandom_nonblock=$(/usr/local/sbin/crngstate)"
    } > apres/capture.txt
    i=0; while [ "$i" -lt "$2" ]; do head -c 65536 /dev/urandom >> apres/urandom_apres.bin; i=$((i+1)); done
    echo "fin_uptime=$(cut -d' ' -f1 /proc/uptime) octets=$(stat -c %s apres/urandom_apres.bin) lectures=$2" >> apres/capture.txt
    cat apres/capture.txt ;;
outils)
    sudo apt-get install -y dieharder unzip > /dev/null
    if [ ! -x sts/assess ]; then
        wget -q -O sts-2_1_2.zip "$STS_URL"
        sha256sum sts-2_1_2.zip | tee sts-2_1_2.zip.sha256
        rm -rf sts_src; mkdir sts_src; unzip -q sts-2_1_2.zip -d sts_src
        src=$(dirname "$(find sts_src -name makefile -o -name Makefile | head -n 1)")
        rm -rf sts; cp -r "$src" sts
        (cd sts && make > make.log 2>&1)
    fi
    dpkg -s dieharder | sed -n 's/^Version: /dieharder /p'; ls -l sts/assess ;;
sts)
    jeu=$2; nseq=$3; f=$(ls "$D/$jeu"/urandom_*.bin)
    rm -rf "sts_$jeu"; cp -r sts "sts_$jeu"; cd "sts_$jeu"
    # dossiers de résultats attendus par assess
    for t in Frequency BlockFrequency Runs LongestRun Rank FFT NonOverlappingTemplate OverlappingTemplate \
             Universal LinearComplexity Serial ApproximateEntropy CumulativeSums RandomExcursions \
             RandomExcursionsVariant; do mkdir -p "experiments/AlgorithmTesting/$t"; done
    # 0 = fichier ; nom ; 1 = tous les tests ; 0 = paramètres par défaut ; NSEQ séquences ; 1 = binaire
    # assess renvoie un code non nul même quand tout s'est bien passé : on vérifie le rapport
    printf '0\n%s\n1\n0\n%s\n1\n' "$f" "$nseq" | ./assess 1000000 > assess.log 2>&1 || true
    test -s experiments/AlgorithmTesting/finalAnalysisReport.txt
    cpexperiments/AlgorithmTesting/finalAnalysisReport.txt "$D/$jeu/nist_finalAnalysisReport.txt"
    echo "NIST $jeu : $D/$jeu/nist_finalAnalysisReport.txt" ;;
dieharder)
    jeu=$2; f=$(ls "$D/$jeu"/urandom_*.bin)
    dieharder -a -g 201 -f "$f" > "$D/$jeu/dieharder_fichier.txt" 2>&1
    grep -i rewound "$D/$jeu/dieharder_fichier.txt" | tail -n 1 ;;
dieharder_flux)
    mkdir -p apres
    # Octets bruts de /dev/urandom sur l'entrée standard (-g 200, stdin_input_raw).
    # PAS -g 501 : le générateur « /dev/urandom » intégré à dieharder est défectueux pour les
    # tests sur réels uniformes (contrôle : data/stat/apres/controle_g501_vs_g200.txt).
    # Code de sortie et état final consignés, pour savoir où et pourquoi un arrêt se produit.
    out=apres/dieharder_flux.txt
    echo "# debut $(date -u +%FT%TZ) uptime=$(cut -d' ' -f1 /proc/uptime) boot_id=$(cat /proc/sys/kernel/random/boot_id)" > "$out"
    set +e
    cat /dev/urandom | dieharder -a -g 200 >> "$out" 2>&1
    code=$?
    set -e
    echo "# fin $(date -u +%FT%TZ) code_sortie_dieharder=$code resultats=$(grep -cE 'PASSED|WEAK|FAILED' "$out")" >> "$out"
    tail -n 3 "$out" ;;
*) echo "sous-commande inconnue" >&2; exit 2 ;;
esac
