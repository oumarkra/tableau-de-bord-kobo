"""Transforme un export KoboToolbox en tableau de bord : une page web autonome et un tableau de résultats."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import indicateurs as ind
import kobo

RACINE = Path(__file__).parents[1]
FICTIVES = "Données fictives, créées pour la démonstration. Aucun chiffre ne décrit la situation réelle de ces régions."
EFFECTIF_MINIMAL = 20  # en dessous, le résultat d'une région n'est pas publié
VAGUES = {"reference": "Référence, mars 2025", "suivi_1": "Suivi 1, octobre 2025", "suivi_2": "Suivi 2, mai 2026"}
GROUPES = {"tous": "Tous les ménages", "femme": "Femme cheffe de ménage", "homme": "Homme chef de ménage"}


def calculer(d, regions, definitions):
    """Tous les résultats affichés : par indicateur, groupe, vague et région."""
    poids = ind.ponderer(d, regions)
    vagues = [v for v in VAGUES if (d.vague == v).any()]
    resultats = {}
    for code, (num, den) in ind.compter(d).items():
        cible, sens = definitions.loc[code, ["cible", "sens"]]
        base = (num, den, poids, d.region, d.village)
        for groupe in GROUPES:
            g = pd.Series(True, d.index) if groupe == "tous" else d.sexe_chef == groupe
            for vague in vagues:
                case = {}
                for lieu in ["projet", *regions.region]:
                    ici = g if lieu == "projet" else g & (d.region == lieu)
                    e = ind.estimer(*base, ici & (d.vague == vague))
                    if e is None or e["n"] < EFFECTIF_MINIMAL:
                        case[lieu] = None  # l'effectif trop faible n'est pas écrit dans la page
                        continue
                    e["statut"] = ind.statut(e, cible, sens)
                    if vague != vagues[0]:
                        e["evolution"] = ind.evolution(*base, ici & (d.vague == vagues[0]), ici & (d.vague == vague))
                    case[lieu] = e
                resultats.setdefault(code, {}).setdefault(groupe, {})[vague] = case
    return resultats, vagues


def tracer(carte, largeur=520):
    """Convertit les contours en tracés SVG."""
    entites = json.load(open(carte, encoding="utf-8"))["features"]
    morceaux = lambda g: [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]  # noqa: E731
    points = np.array([p for e in entites for poly in morceaux(e["geometry"]) for anneau in poly for p in anneau])
    (x0, y0), (x1, y1) = points.min(0), points.max(0)
    kx = np.cos(np.radians((y0 + y1) / 2))
    k = largeur / ((x1 - x0) * kx)
    sortie = []
    for e in entites:
        trace = "".join("M" + "L".join(f"{(x - x0) * kx * k:.1f} {(y1 - y) * k:.1f}" for x, y in anneau) + "Z"
                        for poly in morceaux(e["geometry"]) for anneau in poly)
        sortie.append({**e["properties"], "trace": trace})
    return {"largeur": largeur, "hauteur": round(float((y1 - y0) * k), 1), "regions": sortie}


def arrondir(x):
    if isinstance(x, dict):
        return {k: arrondir(v) for k, v in x.items()}
    return round(float(x), 1) if isinstance(x, float) else x


def en_tableau(resultats, noms, definitions):
    lignes = []
    for code, groupes in resultats.items():
        for groupe, vagues in groupes.items():
            for vague, lieux in vagues.items():
                for lieu, e in lieux.items():
                    e = e or {}
                    lignes.append({"indicateur": code, "libelle": definitions.libelle[code], "groupe": groupe, "vague": vague,
                                   "lieu": noms.get(lieu, "Ensemble du projet"), "valeur": e.get("valeur"), "ic_bas": e.get("bas"),
                                   "ic_haut": e.get("haut"), "effectif": e.get("n"), "cible": definitions.cible[code],
                                   "statut": e.get("statut", "effectif insuffisant"),
                                   "evolution": (e.get("evolution") or {}).get("ecart")})
    return pd.DataFrame(lignes).round(1).astype({"effectif": "Int64"})


def construire(d, sortie, titre, avertissement=""):
    if d["_uuid"].astype(str).str.startswith("demo-").any():
        avertissement = FICTIVES  # les données de démonstration sont toujours signalées
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    regions = pd.read_csv(RACINE / "donnees/regions_projet.csv")
    definitions = pd.read_csv(RACINE / "donnees/indicateurs.csv").set_index("indicateur")
    fiches, bilan = kobo.controler(d)
    hors_projet = sorted(set(fiches.region) - set(regions.region))
    if hors_projet:
        raise ValueError(f"Régions absentes de regions_projet.csv : {', '.join(hors_projet)}")
    resultats, vagues = calculer(fiches, regions, definitions)
    noms = regions.set_index("region").nom.to_dict()
    contenu = {"titre": titre, "avertissement": avertissement, "minimum": EFFECTIF_MINIMAL, "duree_minimale": kobo.DUREE_MINIMALE,
               "vagues": {v: VAGUES[v] for v in vagues}, "groupes": GROUPES, "projet": noms, "carte": tracer(kobo.CARTE),
               "indicateurs": definitions.reset_index().to_dict("records"), "resultats": resultats, "qualite": bilan,
               "villages": int(fiches.village.nunique())}
    # « < » est neutralisé pour qu'un texte de l'export ne puisse jamais devenir du code dans la page
    donnees = json.dumps(arrondir(contenu), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = (Path(__file__).parent / "modele.html").read_text(encoding="utf-8").replace("/*DONNEES*/null", donnees)
    (sortie / "tableau_de_bord.html").write_text(page, encoding="utf-8")
    en_tableau(resultats, noms, definitions).to_csv(sortie / "indicateurs.csv", index=False)
    return contenu


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fichier", nargs="?", help="export Kobo, CSV ou Excel")
    p.add_argument("--kobo", metavar="FORMULAIRE", help="identifiant du formulaire à télécharger par l'API (jeton dans KOBO_TOKEN)")
    p.add_argument("--serveur", default="https://kf.kobotoolbox.org")
    p.add_argument("--titre", default="Eau, hygiène et alimentation : suivi des indicateurs")
    p.add_argument("--avertissement", default="", help="bandeau affiché en haut de la page")
    p.add_argument("--sortie", default="resultats")
    a = p.parse_args()
    if bool(a.fichier) == bool(a.kobo):
        p.error("indiquez un fichier ou --kobo, l'un des deux")
    d = kobo.telecharger(a.kobo, a.serveur) if a.kobo else kobo.lire(a.fichier)
    c = construire(d, a.sortie, a.titre, a.avertissement)
    print(f"{c['qualite']['retenues']} fiches retenues sur {c['qualite']['recues']}. Ouvrez {a.sortie}/tableau_de_bord.html")


if __name__ == "__main__":
    main()
