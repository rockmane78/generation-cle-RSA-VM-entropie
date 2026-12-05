#!/bin/sh
# Compile rsagen contre OpenSSL 1.0.2u statique (/opt/openssl-1.0.2), jamais contre l'OpenSSL
# du système, ainsi que crngstate (sans OpenSSL).
# Usage : build.sh [dossier_de_sortie]   (défaut : à côté des sources)
set -eu
OSSL=/opt/openssl-1.0.2
SRCDIR=$(cd "$(dirname "$0")" && pwd)
OUTDIR=${1:-$SRCDIR}
gcc -std=c11 -O2 -Wall -Wextra -I"$OSSL/include" -o "$OUTDIR/rsagen" "$SRCDIR/rsagen.c" "$OSSL/lib/libcrypto.a" -ldl -pthread
gcc -std=c11 -O2 -Wall -Wextra -o "$OUTDIR/crngstate" "$SRCDIR/crngstate.c"
echo "== $OUTDIR/rsagen : ldd (aucune libcrypto.so attendue)"
ldd "$OUTDIR/rsagen"
if ldd "$OUTDIR/rsagen" | grep -q libcrypto; then echo "ERREUR : libcrypto dynamique liée" >&2; exit 1; fi
echo "== version d'OpenSSL embarquée"
strings "$OUTDIR/rsagen" | grep -m1 '^OpenSSL 1\.0\.2'
echo "== crngstate : $("$OUTDIR/crngstate")"
