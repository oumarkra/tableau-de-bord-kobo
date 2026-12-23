"""Calcule les indicateurs, avec des intervalles qui tiennent compte des villages et du poids des régions."""
import numpy as np
import pandas as pd
from scipy import stats

AMELIOREES = ["robinet", "forage", "puits_protege"]
POIDS_ALIMENTS = {"cereales": 2, "legumineuses": 3, "legumes": 1, "fruits": 1, "proteines": 4, "lait": 4, "sucre": .5, "huile": .5}


def score_alimentaire(d):
    """Score de consommation alimentaire du Programme alimentaire mondial, de 0 à 112."""
    return sum(d[f"jours_{a}"] * p for a, p in POIDS_ALIMENTS.items())


def compter(d):
    """Numérateur et dénominateur de chaque indicateur, pour chaque ménage."""
    un = lambda condition: condition.astype(float)  # noqa: E731
    tous = pd.Series(1.0, d.index)
    return {
        "eau": (un(d.source_eau.isin(AMELIOREES) & (d.minutes_eau <= 30)), tous),
        "assainissement": (un(d.toilette.isin(["chasse_eau", "latrine_dalle"]) & (d.toilette_partagee == "non")), tous),
        "hygiene": (un(d.lave_mains == "eau_savon"), tous),
        "alimentation": (un(score_alimentaire(d) > 35), tous),
        "ecole": (d.enfants_scolarises.fillna(0), d.enfants_6_16.fillna(0)),
        "diarrhee": (d.enfants_diarrhee.fillna(0), d.enfants_moins_5.fillna(0))}


def ponderer(d, regions):
    """Chaque région pèse selon ses ménages ciblés, pas selon le nombre d'entretiens réalisés."""
    cibles = regions.set_index("region").menages_cibles
    n = d.groupby(["vague", "region"])["region"].transform("size")
    return d.region.map(cibles) / n


def _residus(num, den, poids, strate, grappe, domaine):
    """Taux et contribution de chaque village à l'erreur (linéarisation d'un ratio)."""
    w = poids * domaine
    total = (w * den).sum()
    taux = (w * num).sum() / total
    return taux, (w * (num - taux * den) / total).groupby([strate, grappe]).sum()


def _variance(z):
    g = z.groupby(level=0)
    k = g.transform("size")
    ecarts = (z - g.transform("mean")) ** 2 * k / (k - 1).clip(lower=1)
    return float(ecarts.sum()), max(int(len(z) - g.ngroups), 1)


def estimer(num, den, poids, strate, grappe, domaine=None):
    """Taux en %, intervalle à 95 % et effectif. L'échelle logistique garde l'intervalle entre 0 et 100."""
    domaine = pd.Series(True, num.index) if domaine is None else domaine
    n = int((den * domaine).sum())
    if n == 0:
        return None
    taux, z = _residus(num, den, poids, strate, grappe, domaine)
    variance, ddl = _variance(z)
    # avec peu de villages, la variance peut être trop faible par hasard : jamais moins qu'un tirage aléatoire simple
    variance = max(variance, taux * (1 - taux) / n)
    if taux <= 0 or taux >= 1:
        q = stats.norm.ppf(.975) ** 2  # intervalle de Wilson quand tout le monde répond pareil
        bas, haut = sorted(((taux + q / (2 * n)) / (1 + q / n) + s * np.sqrt(q * (taux * (1 - taux) / n + q / (4 * n * n))) / (1 + q / n)) for s in (-1, 1))
    else:
        marge = stats.t.ppf(.975, ddl) * np.sqrt(variance) / (taux * (1 - taux))
        logit = np.log(taux / (1 - taux))
        bas, haut = (1 / (1 + np.exp(-(logit + s * marge))) for s in (-1, 1))
    return {"valeur": 100 * taux, "bas": 100 * bas, "haut": 100 * haut, "n": n}


def evolution(num, den, poids, strate, grappe, avant, apres):
    """Changement entre deux vagues, en points. Les mêmes villages sont revus : leur ressemblance réduit la marge."""
    if (den * avant).sum() == 0 or (den * apres).sum() == 0:
        return None
    t0, z0 = _residus(num, den, poids, strate, grappe, avant)
    t1, z1 = _residus(num, den, poids, strate, grappe, apres)
    variance, ddl = _variance(z1.sub(z0, fill_value=0))
    marge = stats.t.ppf(.975, ddl) * np.sqrt(variance)
    return {"ecart": 100 * (t1 - t0), "bas": 100 * (t1 - t0 - marge), "haut": 100 * (t1 - t0 + marge)}


def statut(e, cible, sens):
    """Une cible n'est déclarée atteinte ou manquée que si tout l'intervalle est du même côté."""
    if (e["bas"] >= cible) if sens == "hausse" else (e["haut"] <= cible):
        return "atteinte"
    if (e["haut"] < cible) if sens == "hausse" else (e["bas"] > cible):
        return "non atteinte"
    return "non concluant"
