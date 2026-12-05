#!/usr/bin/env python3
"""
Recherche de collisions dans TOUS les modules RSA de l'étude, lus ensemble.

1. Doublons exacts de modules (toutes sources confondues).
2. Batch GCD (Bernstein ; Heninger et al. 2012, « Mining your Ps and Qs ») : arbre de
   produits puis arbre de restes, entiers GMP via gmpy2. Pour chaque module n_i :
   g_i = gcd(n_i, (P mod n_i^2) / n_i), P = produit de tous les modules de la même taille.
   g_i > 1 => n_i partage un premier avec au moins un autre module.
   Un calcul par taille : des clés de tailles différentes ont des premiers de longueurs
   différentes et ne peuvent pas en partager.
3. Pour chaque module touché : p * q == n vérifié, provenance du module ET de son partenaire.
   Les premiers des clés de l'étude ne sont jamais écrits.

Sources (option répétable) :
  --rsagen GROUPE=CHEMIN[:FORMATS]  fichiers rsagen (*.txt) ; GROUPE '@cas' = prendre le champ
                                    « cas » des métadonnées ; FORMATS acceptés séparés par '+'
                                    (défaut : rsagen-5)
  --serie  SUFFIXE=CHEMIN[:FORMATS] copies de la console série (lignes « RSAG <cas> <pid> ... ») ;
                                    groupe = <cas><SUFFIXE>
Unité statistique : la graine = un processus rsagen (un RAND_poll). Identifiant :
(boot_id, cas, pid).

Témoin positif (--temoin K) : K paires de modules synthétiques par taille, chaque paire
partageant EXPRÈS un premier ; groupe TEMOIN, jamais mêlé aux données.

Commande de l'étude :
  python analysis/batch_gcd.py --rsagen A=data/raw/A:rsagen-2 --rsagen A-graines=data/raw/A-graines \
      --rsagen @cas=data/raw/B --serie=-echec_collecte=data/raw/B_bloques --temoin 20 \
      --bits 1024 --sortie analysis/out/collisions_1024
"""
import argparse
import csv
import glob
import json
import os
import random
import re
import sys
import time

import gmpy2
from gmpy2 import mpz

FORMATS_DEFAUT = ("rsagen-5",)


def parse_source(txt):
    groupe, reste = txt.split("=", 1)
    m = re.match(r"^(.*?)(?::([A-Za-z0-9+\-]+))?$", reste)
    chemin, fmts = m.group(1), m.group(2)
    return groupe, chemin, tuple(fmts.split("+")) if fmts else FORMATS_DEFAUT


class Lecteur:
    def __init__(self, bits_voulus, maxn):
        self.bits_voulus = bits_voulus
        self.maxn = maxn
        self.par_taille = {}
        self.mods = []
        self.graines = {}       # (boot_id, cas, pid) -> métadonnées de la graine
        self.ecartes = {}       # raison -> nombre de graines écartées
        self.lignes_corrompues = []

    def _ecarte(self, raison):
        self.ecartes[raison] = self.ecartes.get(raison, 0) + 1

    def _ajoute_graine(self, groupe, meta, cles, source):
        cle_g = (meta.get("boot_id", "?"), meta.get("cas", "?"), meta.get("pid", "?"))
        if cle_g in self.graines:
            self._ecarte("doublon de graine (meme boot_id/cas/pid deja lu)")
            return
        self.graines[cle_g] = {"groupe": groupe, "boot_id": cle_g[0], "cas": cle_g[1],
                               "pid": cle_g[2], "seed_vs_crng": meta.get("seed_vs_crng", "?"),
                               "format": meta.get("format", "?"), "source": source,
                               "complete": meta.get("complete", "0"),
                               "seed_kmsg_unseeded_after": meta.get("seed_kmsg_unseeded_after", ""),
                               "nb_cles": len(cles)}
        for b, h in cles:
            if self.bits_voulus and b not in self.bits_voulus:
                continue
            if self.maxn and self.par_taille.get(b, 0) >= self.maxn:
                continue
            self.par_taille[b] = self.par_taille.get(b, 0) + 1
            self.mods.append({"n": mpz(h, 16), "bits": b, "groupe": groupe, "boot_id": cle_g[0],
                              "cas": cle_g[1], "pid": cle_g[2],
                              "seed_vs_crng": meta.get("seed_vs_crng", "?"), "source": source})

    def rsagen(self, groupe, racine, formats):
        for f in sorted(glob.glob(os.path.join(racine, "**", "*.txt"), recursive=True)):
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
                continue  # campaign.txt, collect.txt, dmesg.txt...
            if meta["format"] not in formats:
                self._ecarte(f"format {meta['format']} ({racine})")
                continue
            g = meta.get("cas", "?") if groupe == "@cas" else groupe
            self._ajoute_graine(g, meta, cles, os.path.relpath(f).replace("\\", "/"))

    def serie(self, suffixe, racine, formats, boot_ids_deja_lus):
        for f in sorted(glob.glob(os.path.join(racine, "*serial*"))):
            par_proc = {}  # (cas, pid) -> (meta, cles)
            with open(f, encoding="utf-8", errors="replace") as fh:
                for n_ligne, brute in enumerate(fh, 1):
                    ligne = brute.replace("\r", "").rstrip("\n")
                    m = re.match(r"^RSAG (\S+) (\d+) (.*)$", ligne)
                    if not m:
                        continue
                    cas, pid, corps = m.groups()
                    meta, cles = par_proc.setdefault((cas, pid), ({}, []))
                    if corps.startswith("# ") and "=" in corps:
                        k, v = corps[2:].split("=", 1)
                        meta.setdefault(k, v)
                    elif corps.startswith("K "):
                        parts = corps.split()
                        ok = (len(parts) == 3 and parts[1].isdigit()
                              and re.fullmatch(r"[0-9A-Fa-f]+", parts[2]) is not None
                              and int(parts[2], 16).bit_length() == int(parts[1]))
                        if ok:
                            cles.append((int(parts[1]), parts[2]))
                        else:
                            self.lignes_corrompues.append({"fichier": os.path.relpath(f).replace("\\", "/"),
                                                           "ligne": n_ligne, "cas": cas, "pid": pid})
            for (cas, pid), (meta, cles) in par_proc.items():
                if not cles:
                    continue
                if meta.get("format") not in formats:
                    self._ecarte(f"format {meta.get('format')} (serie)")
                    continue
                if meta.get("boot_id") in boot_ids_deja_lus:
                    self._ecarte("serie d'un boot deja collecte normalement")
                    continue
                meta.setdefault("cas", cas)
                meta.setdefault("pid", pid)
                self._ajoute_graine(cas + suffixe, meta, cles, os.path.relpath(f).replace("\\", "/"))


def temoin_positif(nb_paires, bits, rng):
    def premier(nbits):
        x = mpz(rng.getrandbits(nbits)) | (mpz(1) << (nbits - 1)) | 1
        return gmpy2.next_prime(x)
    mods = []
    for i in range(nb_paires):
        p = premier(bits // 2)
        for j in range(2):
            mods.append({"n": p * premier(bits // 2), "bits": bits, "groupe": "TEMOIN",
                         "boot_id": "synthetique", "cas": "TEMOIN", "pid": f"paire{i}_{j}",
                         "seed_vs_crng": "-", "source": "synthetique"})
    return mods


def arbre_produits(ns):
    niveaux = [ns]
    while len(niveaux[-1]) > 1:
        prec = niveaux[-1]
        niveaux.append([prec[i] * prec[i + 1] if i + 1 < len(prec) else prec[i]
                        for i in range(0, len(prec), 2)])
    return niveaux


def batch_gcd(ns):
    niveaux = arbre_produits(ns)
    restes = [niveaux[-1][0]]
    for niveau in reversed(niveaux[:-1]):
        restes = [restes[i // 2] % (niveau[i] * niveau[i]) for i in range(len(niveau))]
    return [gmpy2.gcd(r // n, n) for r, n in zip(restes, ns)]


def ident(m):
    return f"{m['groupe']}|{m['boot_id']}|{m['pid']}"


CHAMPS_M = ("groupe", "boot_id", "cas", "pid", "seed_vs_crng", "source")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rsagen", action="append", default=[])
    ap.add_argument("--serie", action="append", default=[])
    ap.add_argument("--sortie", required=True)
    ap.add_argument("--bits", default="", help="tailles à traiter, ex. 1024 ou 256,512 (défaut : toutes)")
    ap.add_argument("--temoin", type=int, default=0, help="paires synthétiques par taille")
    ap.add_argument("--max", type=int, default=None, help="limiter le nombre de modules par taille (test)")
    ap.add_argument("--graine-rng", type=int, default=20261205)
    a = ap.parse_args()
    os.makedirs(a.sortie, exist_ok=True)
    bits_voulus = {int(x) for x in a.bits.split(",") if x}
    rng = random.Random(a.graine_rng)

    t0 = time.time()
    lec = Lecteur(bits_voulus, a.max)
    for s in a.rsagen:
        lec.rsagen(*parse_source(s))
    deja = {g["boot_id"] for g in lec.graines.values()}
    for s in a.serie:
        suf, chemin, fmts = parse_source(s)
        lec.serie(suf, chemin, fmts, deja)
    print(f"{len(lec.graines)} graines, {len(lec.mods)} modules lus en {time.time() - t0:.1f} s ; "
          f"écartés : {lec.ecartes} ; lignes série corrompues : {len(lec.lignes_corrompues)}", flush=True)

    with open(os.path.join(a.sortie, "graines.csv"), "w", newline="", encoding="utf-8") as f:
        champs = ["groupe", "boot_id", "cas", "pid", "seed_vs_crng", "format", "complete",
                  "seed_kmsg_unseeded_after", "nb_cles", "source"]
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        w.writerows(sorted(lec.graines.values(), key=lambda g: (g["groupe"], g["boot_id"], g["pid"])))
    with open(os.path.join(a.sortie, "lecture.json"), "w", encoding="utf-8") as f:
        json.dump({"ecartes": lec.ecartes, "lignes_corrompues": lec.lignes_corrompues,
                   "sources_rsagen": a.rsagen, "sources_serie": a.serie, "bits": a.bits,
                   "temoin_paires_par_taille": a.temoin, "max": a.max,
                   "gmpy2": gmpy2.version(), "gmp": gmpy2.mp_version()},
                  f, indent=1, ensure_ascii=False)

    resume, touches = [], []
    for bits in sorted({m["bits"] for m in lec.mods}):
        lot = [m for m in lec.mods if m["bits"] == bits]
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
        for x, y in doublons:
            for m, autre in ((x, y), (y, x)):
                touches.append({"bits": bits, "type": "doublon_exact", **{c: m[c] for c in CHAMPS_M},
                                "partenaire": ident(autre), "p_bits": "", "p_hex_temoin": "",
                                "pq_egal_n": ""})

        # 2. batch GCD sur les modules distincts
        t = time.time()
        gs = batch_gcd([m["n"] for m in uniques]) if len(uniques) > 1 else []
        duree = time.time() - t
        print(f"{bits} bits : batch GCD sur {len(uniques)} modules distincts en {duree:.1f} s", flush=True)

        # 3. facteurs : partenaires, p*q == n
        marques = [(m, g) for m, g in zip(uniques, gs) if g != 1]
        for m, g in marques:
            partenaires = [o for o, _ in marques if o is not m and gmpy2.gcd(m["n"], o["n"]) > 1]
            if g == m["n"]:  # les deux premiers partagés : un facteur par gcd deux à deux
                for o in partenaires:
                    h = gmpy2.gcd(m["n"], o["n"])
                    if 1 < h < m["n"]:
                        g = h
                        break
            p = g
            ok = bool((1 < p < m["n"]) and p * (m["n"] // p) == m["n"])
            touches.append({"bits": bits, "type": "facteur_commun", **{c: m[c] for c in CHAMPS_M},
                            "partenaire": ";".join(ident(o) for o in partenaires),
                            "p_bits": int(p).bit_length(),
                            "p_hex_temoin": format(int(p), "x") if m["groupe"] == "TEMOIN" else "",
                            "pq_egal_n": ok})

        for groupe in sorted({m["groupe"] for m in lot}):
            du_groupe = [m for m in lot if m["groupe"] == groupe]
            t_g = [x for x in touches if x["bits"] == bits and x["groupe"] == groupe]
            resume.append({
                "bits": bits, "groupe": groupe,
                "graines": len({(m["boot_id"], m["pid"]) for m in du_groupe}),
                "cles": len(du_groupe),
                "graines_doublon_exact": len({(x["boot_id"], x["pid"]) for x in t_g if x["type"] == "doublon_exact"}),
                "graines_facteur_commun": len({(x["boot_id"], x["pid"]) for x in t_g if x["type"] == "facteur_commun"}),
                "cles_doublon_exact": sum(1 for x in t_g if x["type"] == "doublon_exact"),
                "cles_facteur_commun": sum(1 for x in t_g if x["type"] == "facteur_commun"),
                "pq_tous_verifies": all(x["pq_egal_n"] for x in t_g if x["type"] == "facteur_commun"),
                "modules_distincts_taille": len(uniques),
                "batch_gcd_secondes_taille": round(duree, 1),
            })
            print(resume[-1], flush=True)

    with open(os.path.join(a.sortie, "resume.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(resume[0].keys()))
        w.writeheader()
        w.writerows(resume)
    with open(os.path.join(a.sortie, "collisions.csv"), "w", newline="", encoding="utf-8") as f:
        champs = ["bits", "type", *CHAMPS_M, "partenaire", "p_bits", "p_hex_temoin", "pq_egal_n"]
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        w.writerows(touches)

    code = 0
    if a.temoin:
        for r in resume:
            if r["groupe"] == "TEMOIN" and r["cles_facteur_commun"] != 2 * a.temoin:
                print(f"ERREUR : témoin positif incomplet à {r['bits']} bits", file=sys.stderr)
                code = 1
    if any(x["pq_egal_n"] is False for x in touches):
        print("ERREUR : un facteur ne vérifie pas p*q == n", file=sys.stderr)
        code = 1
    print(f"terminé en {time.time() - t0:.1f} s, code {code}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
