import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RACINE = Path(__file__).parents[1]
sys.path.insert(0, str(RACINE / "src"))
import construire as c  # noqa: E402
import formulaire  # noqa: E402
import indicateurs as ind  # noqa: E402
import kobo  # noqa: E402

DEMO = RACINE / "donnees/export_kobo_demo.csv"
D = kobo.lire(DEMO)


def test_controles_retrouvent_les_erreurs_glissees():
    bonnes, q = kobo.controler(D)
    assert q["ecartees"] == {"doublon": 14, "sans_consentement": 24, "trop_court": 17}
    assert q["a_verifier"] == {"sans_gps": 18, "hors_region": 11}
    assert q["recues"] - sum(q["ecartees"].values()) == q["retenues"] == len(bonnes)
    assert [e["enqueteur"] for e in q["equipe"] if e["trop_court"]] == ["E07"]


def test_excel_et_csv_donnent_les_memes_fiches(tmp_path):
    pd.read_csv(DEMO, sep=";").to_excel(tmp_path / "export.xlsx", index=False)
    a, b = kobo.controler(kobo.lire(tmp_path / "export.xlsx"))[1], kobo.controler(D)[1]
    assert a == b


def test_telechargement_par_pages():
    fiches = json.loads(pd.read_csv(DEMO, sep=";").head(5).to_json(orient="records"))

    class Faux(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            assert self.headers["Authorization"] == "Token secret"
            suite = "start=3" in self.path
            page = {"results": fiches[3:] if suite else fiches[:3],
                    "next": None if suite else f"http://127.0.0.1:{self.server.server_port}/api/v2/assets/abc/data/?start=3"}
            if "piege" in self.path:
                page["next"] = "http://ailleurs.exemple/vol"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(page).encode())

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), Faux)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    adresse = f"http://127.0.0.1:{s.server_port}"
    assert list(kobo.telecharger("abc", adresse, "secret")._uuid) == [f["_uuid"] for f in fiches]
    with pytest.raises(ValueError, match="autre adresse"):  # le jeton ne part jamais vers un autre serveur
        kobo.telecharger("piege", adresse, "secret")
    s.shutdown()


def test_colonnes_absentes_signalees():
    with pytest.raises(ValueError, match="consentement"):
        kobo.preparer(D.drop(columns="consentement"))


def test_formulaire_valide_et_compatible(tmp_path):
    from pyxform.xls2xform import convert
    chemin = formulaire.creer(tmp_path / "f.xlsx")
    assert "<h:html" in convert(str(chemin)).xform
    noms = set(pd.read_excel(chemin, sheet_name="survey").name.dropna())
    assert set(kobo.OBLIGATOIRES) - {"_uuid"} <= noms
    assert {f"jours_{a}" for a in ind.POIDS_ALIMENTS} <= noms


def test_definitions_des_indicateurs():
    base = {"source_eau": "forage", "minutes_eau": 30, "toilette": "latrine_dalle", "toilette_partagee": "non", "lave_mains": "eau_savon",
            "enfants_6_16": 3, "enfants_scolarises": 2, "enfants_moins_5": 0, "enfants_diarrhee": None,
            **{f"jours_{a}": j for a, j in zip(ind.POIDS_ALIMENTS, [7, 2, 5, 0, 2, 0, 1, 5])}}
    d = pd.DataFrame([base, {**base, "minutes_eau": 31, "toilette_partagee": "oui", "lave_mains": "eau_seule", "jours_proteines": 7}])
    assert list(ind.score_alimentaire(d)) == [36, 56]
    r = {k: (list(n), list(m)) for k, (n, m) in ind.compter(d).items()}
    assert r["eau"][0] == r["assainissement"][0] == r["hygiene"][0] == [1, 0]
    assert r["ecole"] == ([2, 2], [3, 3]) and r["diarrhee"] == ([0, 0], [0, 0])


def test_erreur_identique_a_statsmodels():
    sm = pytest.importorskip("statsmodels.api")
    r = np.random.default_rng(1)
    village = np.repeat(np.arange(40), 12)
    y = pd.Series((r.random(480) < np.clip(.5 + r.normal(0, .25, 40)[village], 0, 1)).astype(float))
    w, un, v = pd.Series(r.uniform(.5, 2, 480)), pd.Series(1.0, y.index), pd.Series(village)
    ref = sm.WLS(y, np.ones(480), weights=w).fit(cov_type="cluster", cov_kwds={"groups": village})
    taux, z = ind._residus(y, un, w, pd.Series("a", y.index), v, un > 0)
    assert taux == pytest.approx(ref.params.iloc[0]) and ind._variance(z)[0] ** .5 == pytest.approx(ref.bse.iloc[0])


def test_intervalle_contient_la_vraie_valeur():
    r, dedans = np.random.default_rng(5), 0
    for _ in range(400):
        p = 1 / (1 + np.exp(-(.4 + r.normal(0, .5, 40))))
        village = pd.Series(np.repeat(np.arange(40), 10))
        y = pd.Series((r.random(400) < p[village]).astype(float))
        un = pd.Series(1.0, y.index)
        e = ind.estimer(y, un, un, village // 10, village)
        dedans += e["bas"] <= 59.34 <= e["haut"]  # moyenne de la loi logistique-normale ci-dessus, en %
    assert .92 <= dedans / 400 <= .985


def test_ponderation():
    d = pd.DataFrame({"vague": "v", "region": ["a"] * 9 + ["b"], "village": list("cdecdecde") + ["f"]})
    poids = ind.ponderer(d, pd.DataFrame({"region": ["a", "b"], "menages_cibles": [100, 300]}))
    y = pd.Series([1.0] * 9 + [0.0])
    assert ind.estimer(y, y * 0 + 1, poids, d.region, d.village)["valeur"] == pytest.approx(25)


def test_statut():
    e = {"bas": 60, "haut": 70}
    assert [ind.statut(e, c, "hausse") for c in (55, 65, 75)] == ["atteinte", "non concluant", "non atteinte"]
    assert [ind.statut(e, c, "baisse") for c in (55, 65, 75)] == ["non atteinte", "non concluant", "atteinte"]


def test_page_sans_donnee_individuelle(tmp_path):
    contenu = c.construire(D, tmp_path, "Titre </script><script>alert(1)</script>")
    page = (tmp_path / "tableau_de_bord.html").read_text(encoding="utf-8")
    assert "demo-0" not in page and "latitude" not in page and not re.search(r"_0\d\b", page)
    assert page.count("</script>") == 1 and contenu["avertissement"] == c.FICTIVES
    masques = sum(e is None for g in contenu["resultats"]["diarrhee"]["femme"].values() for e in g.values())
    assert masques > 0
    for i in contenu["resultats"].values():
        for g in i.values():
            for v in g.values():
                assert all(e is None or e["n"] >= c.EFFECTIF_MINIMAL for e in v.values())
    t = pd.read_csv(tmp_path / "indicateurs.csv")
    assert len(t) == 6 * 3 * 3 * 11 and t.dropna(subset=["valeur"]).eval("ic_bas <= valeur <= ic_haut").all()
