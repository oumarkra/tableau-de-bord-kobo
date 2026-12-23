"""Lit un export KoboToolbox (fichier CSV, Excel, ou téléchargement par l'API) et contrôle la qualité des fiches."""
import json
import os
import urllib.request
from pathlib import Path

import pandas as pd
from shapely import contains_xy
from shapely.geometry import shape

CARTE = Path(__file__).parents[1] / "donnees/regions_ci.geojson"
DUREE_MINIMALE = 15  # minutes
NOMBRES = ["enfants_6_16", "enfants_scolarises", "enfants_moins_5", "enfants_diarrhee", "minutes_eau"]
OBLIGATOIRES = ["_uuid", "start", "end", "vague", "enqueteur", "region", "village", "position", "consentement", "sexe_chef",
                "source_eau", "toilette", "toilette_partagee", "lave_mains"] + NOMBRES


def telecharger(formulaire, serveur="https://kf.kobotoolbox.org", jeton=None):
    """Récupère toutes les fiches d'un formulaire. Le jeton se place dans la variable d'environnement KOBO_TOKEN."""
    jeton = jeton or os.environ["KOBO_TOKEN"]
    url, fiches = f"{serveur}/api/v2/assets/{formulaire}/data/?format=json&limit=1000", []
    while url:
        if not url.startswith(serveur + "/"):
            raise ValueError("Le serveur renvoie vers une autre adresse : téléchargement arrêté.")
        page = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Token {jeton}"}), timeout=60))
        fiches, url = fiches + page["results"], page["next"]
    return preparer(pd.DataFrame(fiches))


def lire(chemin):
    chemin = Path(chemin)
    if chemin.suffix == ".xlsx":
        return preparer(pd.read_excel(chemin))
    return preparer(pd.read_csv(chemin, sep=None, engine="python", encoding="utf-8-sig"))


def preparer(d):
    d = d.rename(columns=lambda c: c.rsplit("/", 1)[-1])  # retire le nom du groupe
    absentes = [c for c in OBLIGATOIRES if c not in d]
    if absentes:
        raise ValueError(f"Colonnes absentes de l'export : {', '.join(absentes)}")
    d = d.copy()
    for c in ("start", "end"):
        d[c] = pd.to_datetime(d[c], utc=True, format="ISO8601")
    for c in NOMBRES + [c for c in d if c.startswith("jours_")]:
        d[c] = pd.to_numeric(d[c])
    d["duree"] = (d["end"] - d["start"]).dt.total_seconds() / 60
    gps = d["position"].astype("string").str.split(expand=True).reindex(columns=range(4)).astype("Float64")
    d["latitude"], d["longitude"] = gps[0].astype(float), gps[1].astype(float)
    return d


def controler(d, carte=CARTE):
    """Écarte les fiches inutilisables et signale les autres anomalies. Rend les fiches retenues et le bilan."""
    motif = pd.Series("", d.index)
    motif[d.duree < DUREE_MINIMALE] = "trop_court"
    motif[d.consentement != "oui"] = "sans_consentement"
    motif[d.duplicated("_uuid")] = "doublon"
    d = d.assign(motif=motif)
    formes = {f["properties"]["code"]: shape(f["geometry"]) for f in json.load(open(carte, encoding="utf-8"))["features"]}
    inconnues = sorted(set(d.region) - set(formes))
    if inconnues:
        raise ValueError(f"Régions absentes de la carte : {', '.join(inconnues)}")
    bonnes = d[d.motif == ""].copy()
    bonnes["sans_gps"] = bonnes.latitude.isna()
    bonnes["hors_region"] = False
    for code, g in bonnes[~bonnes.sans_gps].groupby("region"):
        # marge d'environ 2 km : les contours de la carte sont simplifiés
        bonnes.loc[g.index, "hors_region"] = ~contains_xy(formes[code].buffer(0.02), g.longitude.to_numpy(), g.latitude.to_numpy())
    equipe = d.groupby("enqueteur").agg(fiches=("motif", "size"), ecartees=("motif", lambda m: int((m != "").sum())),
                                        trop_court=("motif", lambda m: int((m == "trop_court").sum())), duree=("duree", "median"))
    equipe = equipe.join(bonnes.groupby("enqueteur")[["sans_gps", "hors_region"]].sum()).fillna(0)
    bilan = {"recues": len(d), "retenues": len(bonnes),
             "ecartees": {m: int((d.motif == m).sum()) for m in ("doublon", "sans_consentement", "trop_court")},
             "a_verifier": {"sans_gps": int(bonnes.sans_gps.sum()), "hors_region": int(bonnes.hors_region.sum())},
             "equipe": [{"enqueteur": e, **{k: round(float(v), 1) if k == "duree" else int(v) for k, v in l.items()}}
                        for e, l in equipe.iterrows()]}
    return bonnes, bilan
