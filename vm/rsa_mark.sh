#!/bin/sh
# Écrit un marqueur d'étape sur le port série : « RSAB <étape> uptime=... crng=... »
# Installé dans /usr/local/sbin/rsa_mark.sh
echo "RSAB $1 uptime=$(cut -d' ' -f1 /proc/uptime) crng=$(/usr/local/sbin/crngstate)" > /dev/ttyS0 2>/dev/null
exit 0
