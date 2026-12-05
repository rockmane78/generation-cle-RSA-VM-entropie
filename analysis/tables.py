#!/usr/bin/env python3
"""
Étape 8 - tableaux CSV et graphiques PNG à partir de :
  analysis/out/collisions_{256,512,1024}/  (sortie de batch_gcd.py)
  host/campaign_B.log                      (journal de la campagne B)
  data/raw/**                              (métadonnées des graines : uptime, CRNG ; jamais les modules)
  data/stat/{early,apres}/                 (rapports NIST STS et dieharder)
Sortie : results/*.csv et results/figures/*.png. Aucune clé n'est écrite.
Unité : la graine (un processus rsagen) ; les clés sont données à titre indicatif.
Usage : python analysis/tables.py
"""
import collections
import csv
import glob
import os
import re
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = "results"
FIG = os.path.join(OUT, "figures")
TAILLES = (256, 512, 1024)
ORDRE = ["A", "A-graines", "B-initramfs", "B-initramfs-echec_collecte", "B-systemd",
         "B-systemd-echec_collecte"]
# palette de référence (skill dataviz), ordre fixe
BLEU, ORANGE, AQUA, JAUNE, ROUGE = "#257de0", "#f47230", "#00b894", "#f2a600", "#ec4647"
TXT, TXT2, GRILLE = "#191919", "#666666", "#e6e6e6"


def ecrire(nom, lignes, champs=None):
    champs = champs or list(lignes[0].keys())
    with open(os.path.join(OUT, nom), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        w.writerows(lignes)
    print("écrit", os.path.join(OUT, nom))


def style(ax, titre, xlabel="", ylabel=""):
    ax.set_title(titre, loc="left", color=TXT, fontsize=11)
    ax.set_xlabel(xlabel, color=TXT2)
    ax.set_ylabel(ylabel, color=TXT2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRILLE)
    ax.tick_params(colors=TXT2)


# ---------------------------------------------------------------- graines et collisions
def charger_graines():
    graines = list(csv.DictReader(open("analysis/out/collisions_1024/graines.csv", encoding="utf-8")))
    # uptime de la graine (seed_boottime_before, horloge de la VM) depuis les métadonnées
    uptimes = {}
    for g in graines:
        src = g["source"]
        cle = (g["boot_id"], g["cas"], g["pid"])
        if src.endswith(".txt"):
            with open(src, encoding="utf-8", errors="replace") as fh:
                for ligne in fh:
                    if ligne.startswith("# seed_boottime_before="):
                        uptimes[cle] = float(ligne.split("=", 1)[1])
                        break
                    if ligne.startswith("K "):
                        break
        else:  # console série (un fichier = un boot)
            pref = f"RSAG {g['cas']} {g['pid']} # seed_boottime_before="
            with open(src, encoding="utf-8", errors="replace") as fh:
                for ligne in fh:
                    ligne = ligne.replace("\r", "")
                    if ligne.startswith(pref):
                        uptimes[cle] = float(ligne.split("=", 1)[1])
                        break
        g["uptime"] = uptimes.get(cle)
    return graines


def tableaux_collisions(graines):
    resume, touches = [], []
    for b in TAILLES:
        resume += list(csv.DictReader(open(f"analysis/out/collisions_{b}/resume.csv", encoding="utf-8")))
        touches += list(csv.DictReader(open(f"analysis/out/collisions_{b}/collisions.csv", encoding="utf-8")))
    ecrire("collisions_par_taille.csv", resume)
    ecrire("collisions_detail.csv", touches)

    lignes = []
    for groupe in ORDRE + ["TEMOIN"]:
        gg = [g for g in graines if g["groupe"] == groupe]
        tt = [t for t in touches if t["groupe"] == groupe]
        rr = [r for r in resume if r["groupe"] == groupe]
        ups = [g["uptime"] for g in gg if g["uptime"] is not None]
        etats = collections.Counter(g["seed_vs_crng"] for g in gg)
        lignes.append({
            "groupe": groupe,
            "boots": len({g["boot_id"] for g in gg}) if gg else "",
            "graines": len(gg) if gg else sum(int(r["graines"]) for r in rr),
            "cles_indicatif": sum(int(r["cles"]) for r in rr),
            "graines_avant_init_crng": etats.get("avant_init", 0),
            "graines_pendant_init_crng": etats.get("pendant", 0),
            "graines_apres_init_crng": etats.get("apres_init", 0),
            "uptime_graine_min_s": f"{min(ups):.2f}" if ups else "",
            "uptime_graine_mediane_s": f"{statistics.median(ups):.2f}" if ups else "",
            "uptime_graine_max_s": f"{max(ups):.2f}" if ups else "",
            "messages_uninitialized_urandom_read": sum(int(g["seed_kmsg_unseeded_after"] or 0) for g in gg) if gg else "",
            "graines_doublon_exact": len({(t["boot_id"], t["pid"]) for t in tt if t["type"] == "doublon_exact"}),
            "graines_facteur_commun": len({(t["boot_id"], t["pid"]) for t in tt if t["type"] == "facteur_commun"}),
            "cles_doublon_exact_indicatif": sum(1 for t in tt if t["type"] == "doublon_exact"),
            "cles_facteur_commun_indicatif": sum(1 for t in tt if t["type"] == "facteur_commun"),
            "pq_egal_n_tous": all(t["pq_egal_n"] == "True" for t in tt if t["type"] == "facteur_commun"),
        })
    ecrire("tableau_cas.csv", lignes)
    return lignes


def fig_uptime(graines):
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    groupes = [g for g in ORDRE if g != "A"]
    for i, groupe in enumerate(groupes):
        ups = [g["uptime"] for g in graines if g["groupe"] == groupe and g["uptime"] is not None]
        if not ups:
            continue
        couleur = BLEU if groupe == "A-graines" else ORANGE
        y = [i + (k % 7 - 3) * 0.05 for k in range(len(ups))]
        ax.scatter(ups, y, s=8, color=couleur, alpha=0.35, linewidths=0)
        ax.text(max(ups) * 1.15, i, f"{len(ups)} graines, médiane {statistics.median(ups):.1f} s",
                va="center", color=TXT2, fontsize=8)
    ax.set_xscale("log")
    ax.set_yticks(range(len(groupes)))
    ax.set_yticklabels(groupes, color=TXT)
    ax.set_xlim(right=ax.get_xlim()[1] * 30)
    style(ax, "Moment de la lecture de /dev/urandom par chaque graine",
          "uptime de la VM au début de la lecture (s, horloge de la VM, échelle log)")
    ax.grid(axis="x", color=GRILLE, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.text(0.01, 0.01, "Horloge de la VM peu fiable (TSC mal étalonné sous Hyper-V) : les points isolés de B "
             "viennent de boots où l'horloge invitée avance trop vite ; à l'horloge hôte, CRNG prêt à 17-21 s.",
             color=TXT2, fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(FIG, "uptime_graines.png"))
    plt.close(fig)


# ---------------------------------------------------------------- boots B
def tableaux_boots():
    boots = []
    rx = re.compile(r"^(\S+) \[principal\] (ok|BLOQUE|ECHEC)(.*?) ; etape=(\S+) ; .*?crng_ready_hote=(\S+) ")
    for ligne in open("host/campaign_B.log", encoding="utf-8"):
        m = rx.match(ligne)
        if not m:
            continue
        ts, st, reste, etape, crng = m.groups()
        bid = re.search(r"boot_id=(\S+)", reste)
        boots.append({"horodatage_hote": ts,
                      "resultat": {"ok": "reussi", "BLOQUE": "bloque", "ECHEC": "echec_collecte"}[st],
                      "etape": etape, "boot_id": bid.group(1) if bid else "",
                      "crng_pret_hote_s": crng.rstrip("s") if crng != "non_vu" else ""})
    ecrire("boots_B.csv", boots)
    c = collections.Counter((b["resultat"], b["etape"]) for b in boots)
    ecrire("tableau_boots_B.csv", [{"resultat": r, "etape": e, "boots": n} for (r, e), n in sorted(c.items())])

    # figure : boots par résultat et étape
    couleurs = {"reussi": AQUA, "bloque": ROUGE, "echec_collecte": JAUNE}
    items = sorted(c.items(), key=lambda kv: (["reussi", "echec_collecte", "bloque"].index(kv[0][0]), -kv[1]))
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=150)
    for i, ((r, e), n) in enumerate(items):
        ax.barh(i, n, color=couleurs[r], height=0.6)
        ax.text(n + 5, i, str(n), va="center", color=TXT, fontsize=9)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([f"{r} - {e}" for (r, e), _ in items], fontsize=8, color=TXT)
    ax.invert_yaxis()
    style(ax, f"Campagne B : {len(boots)} boots, étape atteinte", "boots")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "boots_B_etapes.png"))
    plt.close(fig)

    # figure : délai CRNG prêt (horloge hôte)
    t = collections.Counter(int(b["crng_pret_hote_s"]) for b in boots if b["crng_pret_hote_s"])
    bloques = sum(1 for b in boots if not b["crng_pret_hote_s"])
    cats = [str(s) for s in range(min(t), max(t) + 1)] + ["> 90\n(bloqués)"]
    vals = [t.get(s, 0) for s in range(min(t), max(t) + 1)] + [bloques]
    fig, ax = plt.subplots(figsize=(7, 3.4), dpi=150)
    ax.bar(range(len(cats)), vals, color=[ORANGE] * (len(cats) - 1) + [ROUGE], width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v + 4, str(v), ha="center", color=TXT, fontsize=9)
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels(cats, color=TXT)
    style(ax, "Délai avant CRNG prêt (marqueur apres_lecture), par boot", "secondes depuis le démarrage de la VM (horloge hôte)", "boots")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "crng_pret_boots_B.png"))
    plt.close(fig)


# ---------------------------------------------------------------- tests statistiques
def lire_nist(f):
    rx = re.compile(r"^\s*((?:\d+\s+){10})(\S+)\s+(\d+)\s*/\s*(\d+)\s*\*?\s+(\S+)")
    lignes = []
    for ligne in open(f, encoding="utf-8", errors="replace"):
        m = rx.match(ligne)
        if m:
            pv = m.group(2).rstrip("*")
            lignes.append({"test": m.group(5), "p_value_uniformite": pv,
                           "reussis": int(m.group(3)), "sequences": int(m.group(4))})
    return lignes


def tableaux_stat():
    nist = {}
    for jeu in ("early", "apres"):
        f = f"data/stat/{jeu}/nist_finalAnalysisReport.txt"
        if os.path.exists(f):
            nist[jeu] = lire_nist(f)
            ecrire(f"nist_{jeu}.csv", nist[jeu])
        for nom, fd in (("fichier", f"data/stat/{jeu}/dieharder_fichier.txt"),
                        ("flux", f"data/stat/{jeu}/dieharder_flux.txt")):
            if os.path.exists(fd):
                rows = []
                for ligne in open(fd, encoding="utf-8", errors="replace"):
                    p = [x.strip() for x in ligne.split("|")]
                    if len(p) == 6 and re.fullmatch(r"[0-9.]+", p[4] or "x"):
                        rows.append({"test": p[0], "ntup": p[1], "tsamples": p[2], "psamples": p[3],
                                     "p_value": p[4], "verdict": p[5]})
                if rows:
                    ecrire(f"dieharder_{jeu}_{nom}.csv", rows)
    # synthèse dieharder : un résultat n'est valable que si le fichier n'a jamais été rembobiné
    synth = []
    for jeu, nom, fd in (("early", "fichier", "data/stat/early/dieharder_fichier.txt"),
                         ("apres", "fichier", "data/stat/apres/dieharder_fichier.txt"),
                         ("apres", "flux /dev/urandom (stdin, -g 200)", "data/stat/apres/dieharder_flux.txt"),
                         ("apres", "flux -g 501 (generateur defectueux, arrete)", "data/stat/apres/dieharder_flux_g501_invalide.txt")):
        if not os.path.exists(fd):
            continue
        txt = open(fd, encoding="utf-8", errors="replace").read()
        rw = [int(x) for x in re.findall(r"rewound (\d+) times", txt)]
        taille = os.path.getsize(f"data/stat/{jeu}/urandom_{jeu}.bin") if nom == "fichier" else ""
        synth.append({"jeu": jeu, "entree": nom, "octets_fichier": taille,
                      "rembobinages": max(rw) if rw else 0,
                      "octets_consommes_estimes": (max(rw) + 1) * taille if rw and taille else "",
                      "PASSED": len(re.findall(r"\|\s*PASSED", txt)), "WEAK": len(re.findall(r"\|\s*WEAK", txt)),
                      "FAILED": len(re.findall(r"\|\s*FAILED", txt)),
                      "valide": "non (donnees reutilisees)" if rw else
                                ("non (generateur -g 501 defectueux)" if "g501" in fd else "oui")})
    if synth:
        ecrire("dieharder_synthese.csv", synth)
    if len(nist) == 2:
        # seuils imprimés par NIST STS dans chaque rapport (« minimum pass rate ... approximately = X
        # for a sample size = N »), et marquage « * » de NIST pour les échecs
        seuils, synth = {}, []
        for jeu in ("early", "apres"):
            txt = open(f"data/stat/{jeu}/nist_finalAnalysisReport.txt", encoding="utf-8", errors="replace").read()
            sx = re.findall(r"approximately = (\d+) for a\s+sample size = (\d+)", txt)
            seuils[jeu] = {int(n): int(m) for m, n in sx}
            sous = [r for r in nist[jeu] if r["reussis"] < seuils[jeu].get(r["sequences"], 0)]
            synth.append({"jeu": {"early": "debut_de_boot (B-initramfs)", "apres": "apres_boot (A)"}[jeu],
                          "octets": os.path.getsize(f"data/stat/{jeu}/urandom_{jeu}.bin") if os.path.exists(f"data/stat/{jeu}/urandom_{jeu}.bin") else "",
                          "sous_tests": len(nist[jeu]),
                          "sequences": max(seuils[jeu]),
                          "seuils_nist": "; ".join(f"{m}/{n}" for n, m in sorted(seuils[jeu].items(), reverse=True)),
                          "sous_tests_sous_seuil": len(sous),
                          "lignes_marquees_etoile_par_nist": sum(1 for l in txt.splitlines() if "*" in l and not l.strip().startswith("-")),
                          "uniformite_p_inf_0.0001": sum(1 for r in nist[jeu] if r["p_value_uniformite"] not in ("----", "") and float(r["p_value_uniformite"]) < 0.0001)})
        ecrire("nist_synthese.csv", synth)

        fam = collections.OrderedDict()
        for jeu in ("early", "apres"):
            for r in nist[jeu]:
                fam.setdefault(r["test"], {}).setdefault(jeu, []).append(
                    (r["reussis"] / r["sequences"], seuils[jeu][r["sequences"]] / r["sequences"]))
        noms = list(fam)
        fig, ax = plt.subplots(figsize=(8, 4.4), dpi=150)
        for jeu, coul, dec, lab in (("early", ORANGE, -0.17, "début de boot (B-initramfs)"),
                                    ("apres", BLEU, 0.17, "après boot (A)")):
            for i, nom in enumerate(noms):
                pts = fam[nom].get(jeu, [])
                ax.scatter([p for p, _ in pts], [i + dec] * len(pts), s=14, color=coul, alpha=0.6,
                           linewidths=0, label=lab if i == 0 else None)
                s0 = pts[0][1]
                ax.plot([s0, s0], [i + dec - 0.13, i + dec + 0.13], color=TXT2, linewidth=1.2)
        ax.set_yticks(range(len(noms)))
        ax.set_yticklabels(noms, fontsize=8, color=TXT)
        ax.invert_yaxis()
        n = max(seuils["early"])
        style(ax, f"NIST SP 800-22 : séquences réussies ({n} × 10^6 bits par jeu)",
              "proportion réussie (point = un sous-test ; trait gris = seuil minimal imprimé par NIST)")
        ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
        fig.tight_layout()
        fig.savefig(os.path.join(FIG, "nist_proportions.png"))
        plt.close(fig)


def main():
    os.makedirs(FIG, exist_ok=True)
    tableaux_boots()
    graines = charger_graines()
    tableaux_collisions(graines)
    fig_uptime(graines)
    tableaux_stat()


if __name__ == "__main__":
    main()
