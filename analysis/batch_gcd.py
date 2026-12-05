#!/usr/bin/env python3
"""
Recherche de collisions dans les modules RSA de l'étude.

1. Doublons exacts de modules.
2. Batch GCD (Bernstein / Heninger et al. 2012, « Mining your Ps and Qs ») : arbre de
   produits puis arbre de restes, opérations entières de gmpy2 (GMP). Pour chaque module
   n_i : g_i = gcd(n_i, (P mod n_i^2) / n_i) avec P = produit de tous les modules.
   g_i > 1 => n_i partage un premier avec au moins un autre module.
3. Pour chaque facteur trouvé : vérification p * q == n, et provenance de la clé
   (cas, boot_id, fichier de graine, taille).

Témoin positif (--temoin) : ajoute des modules synthétiques qui partagent EXPRÈS un premier,
pour prouver que la détection fonctionne. Les modules synthétiques sont marqués
cas=TEMOIN et ne sont jamais confondus avec les données de l'étude.

Usage :
  python analysis/batch_gcd.py --cas A-graines --racine data/raw/A-graines --sortie analysis/out/A-graines [--temoin 20] [--max N]
Formats lus : fichiers rsagen (lignes « K <bits> <hex> », métadonnées « # cle=valeur »).
"""
import argparse
import csv
import glob
import os
import random
import sys
import time

import gmpy2
from gmpy2 import mpz


# B et A-graines : seuls les fichiers rsagen-5 (même ligne de commande du noyau, console série)
# sont comptés ; rsagen-3 et rsagen-4 sont conservés mais écartés. L'ancien A (rsagen-2) est lu
# uniquement avec --cas A.
def lire_modules(racine, cas, formats_exclus=("rsagen-1", "rsagen-2", "rsagen-3", "rsagen-4"), maxn=None):
    """Retourne une liste de dicts : n, bits, cas, boot_id, graine (fichier), format."""
    sortie = []
    fichiers = sorted(glob.glob(os.path.join(racine, "**", "*.txt"), recursive=True))
    for f in fichiers:
        meta, cles = {}, []
        with open(f, encoding="utf-8", errors="replace") as fh:
            for ligne in fh:
                if ligne.startswith("# ") and "=" in ligne:
                    k, v = ligne[2:].rstrip("\n").split("=", 1)
                    meta.setdefault(k, v)
                elif ligne.startswith("K "):
                    _, b, h = ligne.split()
                    cles.append((int(b), h))
        if "format" not in meta:
            continue  # pas un fichier rsagen (campaign.txt, etc.)
        if meta["format"] in formats_exclus and cas != "A":
            continue  # boots rsagen-3 écartés des statistiques (A ancien : rsagen-2, conservé)
        for b, h in cles:
            sortie.append({
                "n": mpz(h, 16), "bits": b, "cas": meta.get("cas", cas),
                "boot_id": meta.get("boot_id", "?"), "graine": os.path.relpath(f, racine),
                "pid": meta.get("pid", "?"), "seed_vs_crng": meta.get("seed_vs_crng", "?"),
                "format": meta["format"],
            })
            if maxn and len(sortie) >= maxn:
                return sortie
    return sortie


def temoin_positif(nb_paires, bits, rng):
    """Modules synthétiques : nb_paires paires partageant chacune un premier p commun."""
    def premier(nbits):
        x = mpz(rng.getrandbits(nbits)) | (mpz(1) << (nbits - 1)) | 1
        return gmpy2.next_prime(x)
    mods = []
    for i in range(nb_paires):
        p = premier(bits // 2)
        for j in range(2):
            q = premier(bits // 2)
            mods.append({"n": p * q, "bits": bits, "cas": "TEMOIN", "boot_id": "synthetique",
                         "graine": f"temoin_paire{i}_{j}", "pid": "-", "seed_vs_crng": "-",
                         "format": "temoin"})
    return mods


def arbre_produits(ns):
    niveaux = [ns]
    while len(niveaux[-1]) > 1:
        prec = niveaux[-1]
        niveaux.append([prec[i] * prec[i + 1] if i + 1 < len(prec) else prec[i]
                        for i in range(0, len(prec), 2)])
    return niveaux


def batch_gcd(ns):
    """Retourne la liste des g_i = gcd(n_i, prod(autres)) (Bernstein)."""
    niveaux = arbre_produits(ns)
    restes = [niveaux[-1][0]]
    for niveau in reversed(niveaux[:-1]):
        restes = [restes[i // 2] % (niveau[i] * niveau[i]) for i in range(len(niveau))]
    return [gmpy2.gcd(r // n, n) for r, n in zip(restes, ns)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cas", required=True)
    ap.add_argument("--racine", required=True)
    ap.add_argument("--sortie", required=True)
    ap.add_argument("--temoin", type=int, default=0, help="paires synthétiques par taille")
    ap.add_argument("--max", type=int, default=None, help="limiter le nombre de modules lus")
    ap.add_argument("--graine-rng", type=int, default=20261205)
    a = ap.parse_args()
    os.makedirs(a.sortie, exist_ok=True)
    rng = random.Random(a.graine_rng)

    t = time.time()
    mods = lire_modules(a.racine, a.cas, maxn=a.max)
    print(f"{len(mods)} modules lus ({a.cas}) en {time.time() - t:.1f} s", flush=True)

    resume, trouves = [], []
    for bits in sorted({m["bits"] for m in mods}):
        lot = [m for m in mods if m["bits"] == bits]
        nb_etude = len(lot)
        graines = len({(m["boot_id"], m["graine"]) for m in lot})
        if a.temoin:
            lot = lot + temoin_positif(a.temoin, bits, rng)
            rng.shuffle(lot)

        # 1. doublons exacts
        vus, doublons = {}, []
        for m in lot:
            k = int(m["n"])
            if k in vus:
                doublons.append((vus[k], m))
            else:
                vus[k] = m
        uniques = list(vus.values())

        # 2. batch GCD sur les modules distincts
        t = time.time()
        gs = batch_gcd([m["n"] for m in uniques]) if len(uniques) > 1 else []
        duree = time.time() - t

        # 3. facteurs : vérification p*q == n et provenance
        nb_fact_etude = nb_fact_temoin = 0
        for m, g in zip(uniques, gs):
            if g == 1:
                continue
            if g == m["n"]:
                # les deux premiers sont partagés : retrouver un facteur par gcd deux à deux
                for o in uniques:
                    if o is not m:
                        h = gmpy2.gcd(m["n"], o["n"])
                        if 1 < h < m["n"]:
                            g = h
                            break
            p, q = g, m["n"] // g
            ok = (p * q == m["n"]) and 1 < p < m["n"]
            if m["cas"] == "TEMOIN":
                nb_fact_temoin += 1
            else:
                nb_fact_etude += 1
            # p est un secret (facteur de la clé privée) : jamais écrit pour les clés de l'étude
            trouves.append({"bits": bits, "cas": m["cas"], "boot_id": m["boot_id"],
                            "graine": m["graine"], "pid": m["pid"],
                            "seed_vs_crng": m["seed_vs_crng"], "p_bits": int(p).bit_length(),
                            "p_hex_temoin": format(int(p), "x") if m["cas"] == "TEMOIN" else "",
                            "pq_egal_n": ok})
        attendus_temoin = 2 * a.temoin
        resume.append({
            "cas": a.cas, "bits": bits, "modules_etude": nb_etude, "graines_etude": graines,
            "doublons_exacts_etude": sum(1 for x, y in doublons if "TEMOIN" not in (x["cas"], y["cas"])),
            "modules_facteur_commun_etude": nb_fact_etude,
            "temoin_modules_injectes": attendus_temoin,
            "temoin_modules_detectes": nb_fact_temoin,
            "temoin_ok": (nb_fact_temoin == attendus_temoin) if a.temoin else "",
            "batch_gcd_secondes": round(duree, 2),
        })
        print(resume[-1], flush=True)

    with open(os.path.join(a.sortie, "resume.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(resume[0].keys()))
        w.writeheader()
        w.writerows(resume)
    with open(os.path.join(a.sortie, "facteurs.csv"), "w", newline="", encoding="utf-8") as f:
        champs = ["bits", "cas", "boot_id", "graine", "pid", "seed_vs_crng", "p_bits",
                  "p_hex_temoin", "pq_egal_n"]
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        w.writerows(trouves)
    if a.temoin and not all(r["temoin_ok"] for r in resume):
        print("ERREUR : le témoin positif n'est pas entièrement détecté", file=sys.stderr)
        return 1
    if any(not t["pq_egal_n"] for t in trouves):
        print("ERREUR : un facteur ne vérifie pas p*q == n", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
