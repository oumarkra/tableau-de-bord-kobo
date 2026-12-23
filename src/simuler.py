"""Crée un export KoboToolbox fictif : dix régions, trois vagues, et des erreurs de terrain glissées volontairement."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Point, shape

from formulaire import ALIMENTS

RACINE = Path(__file__).parents[1]
DEBUTS = {"reference": "2025-03-03", "suivi_1": "2025-10-06", "suivi_2": "2026-05-04"}


def simuler(graine=7, menages=10):
    r = np.random.default_rng(graine)
    regions = pd.read_csv(RACINE / "donnees/regions_projet.csv")
    formes = {f["properties"]["code"]: shape(f["geometry"])
              for f in json.load(open(RACINE / "donnees/regions_ci.geojson", encoding="utf-8"))["features"]}
    lignes = []
    for i, reg in regions.iterrows():
        niveau, progres = r.normal(0, .45), r.uniform(.35, 1.25)
        zone = formes[reg.region].buffer(-.05)
        for v in range(reg.villages):
            while not zone.contains(centre := Point(r.uniform(zone.bounds[0], zone.bounds[2]), r.uniform(zone.bounds[1], zone.bounds[3]))):
                pass
            effet_village = r.normal(0, .35, 6)
            for t, (vague, debut) in enumerate(DEBUTS.items()):
                jour = pd.Timestamp(debut) + pd.Timedelta(days=int(v * 1.3))
                for k in range(menages):
                    # le hasard est fabriqué sur l'échelle logistique : base, région, village, progrès avec le temps
                    p = lambda base, pente, j: 1 / (1 + np.exp(-(base + niveau + effet_village[j] + pente * progres * t)))  # noqa: E731,B023
                    femme = r.random() < .30
                    eau, toilette = r.random() < p(.15, .55, 0), r.random() < p(-.75, .30, 1)
                    savon, bien_nourri = r.random() < p(-1.1, .45, 2), r.random() < p(.55 - .3 * femme, .28, 3)
                    ecole, jeunes = r.poisson(1.9), r.poisson(1.0)
                    jours = np.clip(r.normal([6.6, 3.4, 5, 2.4, 4.4, 1.2, 3, 5] if bien_nourri else [6, 1.2, 3.2, .8, 1.3, .2, 1.4, 3], .9), 0, 7).round().astype(int)
                    debut_e = jour + pd.Timedelta(minutes=int(r.integers(450, 1020)))
                    lignes.append({
                        "start": debut_e, "end": debut_e + pd.Timedelta(minutes=float(np.clip(r.normal(38, 7), 20, 70))),
                        "vague": vague, "enqueteur": f"E{(i + v % 2 * 5) % 10 + 1:02d}", "region": reg.region,
                        "village": f"{reg.region}_{v + 1:02d}",
                        "position": f"{centre.y + r.normal(0, .003):.6f} {centre.x + r.normal(0, .003):.6f} {r.uniform(180, 420):.1f} {r.uniform(3, 9):.1f}",
                        "consentement": "oui", "sexe_chef": "femme" if femme else "homme", "enfants_6_16": ecole,
                        "enfants_scolarises": r.binomial(ecole, p(.6, .30, 4)) if ecole else None, "enfants_moins_5": jeunes,
                        "enfants_diarrhee": r.binomial(jeunes, 1 / (1 + np.exp(1.0 + .5 * eau + .5 * savon + effet_village[5]))) if jeunes else None,
                        "source_eau": r.choice(["robinet", "forage", "puits_protege"], p=[.25, .6, .15]) if eau else r.choice(["forage", "puits_non_protege", "surface"], p=[.3, .5, .2]),
                        "minutes_eau": int(r.integers(0, 31)) if eau else int(r.integers(35, 120)),
                        "toilette": r.choice(["chasse_eau", "latrine_dalle"], p=[.2, .8]) if toilette else r.choice(["latrine_dalle", "latrine_sans_dalle", "aucune"], p=[.2, .4, .4]),
                        "toilette_partagee": "non" if toilette else "oui",
                        "lave_mains": "eau_savon" if savon else r.choice(["eau_seule", "rien"]),
                        **dict(zip([f"jours_{a}" for a in ALIMENTS], jours.tolist()))})
    d = pd.DataFrame(lignes)
    d.loc[d.toilette == "aucune", "toilette_partagee"] = None
    # erreurs volontaires
    libres = r.permutation(len(d))
    refus, sans_gps, hors_region = libres[:24], libres[24:42], libres[42:53]
    questions = d.columns[d.columns.get_loc("sexe_chef"):]
    d.loc[refus, "consentement"] = "non"
    d[questions] = d[questions].astype(object)
    d.loc[refus, questions] = None
    d.loc[sans_gps, "position"] = None
    d.loc[hors_region, "position"] = [f"{5.33 + r.normal(0, .01):.6f} {-4.02 + r.normal(0, .01):.6f} 20.0 5.0" for _ in hors_region]
    rapides = r.choice(np.setdiff1d(np.flatnonzero((d.enqueteur == "E07") & (d.vague == "suivi_2")), libres[:53]), 17, replace=False)
    d.loc[rapides, "end"] = d.loc[rapides, "start"] + pd.to_timedelta(r.uniform(3, 9, 17), unit="min")
    d["_uuid"] = [f"demo-{i:05d}" for i in range(len(d))]
    for c in ("start", "end"):
        d[c] = d[c].dt.strftime("%Y-%m-%dT%H:%M:%S.000+00:00")
    d["_submission_time"] = d["end"].str[:19]
    d = pd.concat([d, d.sample(14, random_state=graine)], ignore_index=True)
    return d


if __name__ == "__main__":
    d = simuler()
    # Kobo place le nom du groupe devant chaque question et sépare les colonnes par des points-virgules
    groupes = {"identification": ["vague", "enqueteur", "region", "village", "position", "consentement"],
               "menage": ["sexe_chef", "enfants_6_16", "enfants_scolarises", "enfants_moins_5", "enfants_diarrhee"],
               "eau_hygiene": ["source_eau", "minutes_eau", "toilette", "toilette_partagee", "lave_mains"],
               "alimentation": [c for c in d if c.startswith("jours_")]}
    d.rename(columns={c: f"{g}/{c}" for g, cs in groupes.items() for c in cs}).to_csv(
        RACINE / "donnees/export_kobo_demo.csv", sep=";", index=False)
    print(len(d), "fiches")
