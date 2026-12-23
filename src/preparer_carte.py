"""Simplifie les contours des régions de Côte d'Ivoire (geoBoundaries, CC BY 4.0) pour une carte légère."""
import json
import sys
from pathlib import Path

import shapely
from shapely.geometry import mapping, shape

SORTIE = Path(__file__).parents[1] / "donnees/regions_ci.geojson"
NOMS = {"Agneby-Tiassa": "Agnéby-Tiassa", "Bagoue": "Bagoué", "Belier": "Bélier", "Bere": "Béré",
        "District Autonome D'Abidjan": "Abidjan", "District Autonome De Yamoussoukro": "Yamoussoukro", "Gbeke": "Gbêkê",
        "Gbokle": "Gbôklé", "Goh": "Gôh", "Grands Ponts": "Grands-Ponts", "Guemon": "Guémon",
        "Indenie-Djuablin": "Indénié-Djuablin", "Loh-Djiboua": "Lôh-Djiboua", "Marahoue": "Marahoué", "Me": "La Mé",
        "San Pedro": "San-Pédro", "Sud-Comoe": "Sud-Comoé"}


def code(nom):
    return nom.lower().replace("district autonome d'", "").replace("district autonome de ", "").replace("'", "").replace(" ", "_").replace("-", "_")


def main(source):
    entites = json.load(open(source, encoding="utf-8"))["features"]
    formes = shapely.coverage_simplify([shapely.make_valid(shape(e["geometry"])) for e in entites], 0.015)
    formes = shapely.set_precision(formes, 0.001)
    sortie = [{"type": "Feature", "properties": {"code": code(n), "nom": NOMS.get(n, n)}, "geometry": mapping(f)}
              for n, f in sorted((e["properties"]["shapeName"], f) for e, f in zip(entites, formes))]
    SORTIE.write_text(json.dumps({"type": "FeatureCollection", "features": sortie}, ensure_ascii=False), encoding="utf-8")
    print(len(sortie), "régions,", SORTIE.stat().st_size // 1024, "Ko")


if __name__ == "__main__":
    main(sys.argv[1])
