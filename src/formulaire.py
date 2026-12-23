"""Crée le questionnaire au format XLSForm, prêt à importer dans KoboToolbox."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

RACINE = Path(__file__).parents[1]
ALIMENTS = {"cereales": "Céréales et tubercules", "legumineuses": "Haricots, arachides et autres légumineuses",
            "legumes": "Légumes et feuilles", "fruits": "Fruits", "proteines": "Viande, poisson ou œufs",
            "lait": "Lait et produits laitiers", "sucre": "Sucre et produits sucrés", "huile": "Huile et matières grasses"}
CHOIX = {
    "vague": [("reference", "Enquête de référence"), ("suivi_1", "Suivi 1"), ("suivi_2", "Suivi 2")],
    "oui_non": [("oui", "Oui"), ("non", "Non")],
    "sexe": [("femme", "Femme"), ("homme", "Homme")],
    "source_eau": [("robinet", "Robinet ou borne-fontaine"), ("forage", "Forage ou pompe"), ("puits_protege", "Puits protégé"),
                   ("puits_non_protege", "Puits non protégé"), ("surface", "Rivière, marigot ou retenue")],
    "toilette": [("chasse_eau", "Toilette à chasse d'eau"), ("latrine_dalle", "Latrine avec dalle"),
                 ("latrine_sans_dalle", "Latrine sans dalle"), ("aucune", "Aucune, dans la nature")],
    "lave_mains": [("eau_savon", "Eau et savon présents"), ("eau_seule", "Eau sans savon"), ("rien", "Aucun dispositif")],
    "enqueteur": [(f"E{i:02d}", f"Enquêteur {i:02d}") for i in range(1, 11)]}


def lignes():
    oui = "${consentement} = 'oui'"
    q = lambda t, n, l, **k: {"type": t, "name": n, "label": l, **k}  # noqa: E731
    o = {"required": "yes"}
    return [
        q("start", "start", ""), q("end", "end", ""),
        q("begin_group", "identification", "Identification"),
        q("select_one vague", "vague", "Vague d'enquête", **o),
        q("select_one enqueteur", "enqueteur", "Enquêteur", **o),
        q("select_one region", "region", "Région", **o),
        q("select_one village", "village", "Village", choice_filter="region = ${region}", **o),
        q("geopoint", "position", "Position du ménage", hint="Attendez une précision inférieure à 10 mètres.", **o),
        q("select_one oui_non", "consentement", "Acceptez-vous de répondre à cette enquête ?", **o),
        q("end_group", "", ""),
        q("begin_group", "menage", "Ménage", relevant=oui),
        q("select_one sexe", "sexe_chef", "Sexe du chef de ménage", **o),
        q("integer", "enfants_6_16", "Combien d'enfants de 6 à 16 ans vivent dans le ménage ?", constraint=". >= 0 and . <= 20",
          constraint_message="Entre 0 et 20", **o),
        q("integer", "enfants_scolarises", "Parmi eux, combien vont à l'école cette année ?", relevant="${enfants_6_16} > 0",
          constraint=". >= 0 and . <= ${enfants_6_16}", constraint_message="Pas plus que le nombre d'enfants de 6 à 16 ans", **o),
        q("integer", "enfants_moins_5", "Combien d'enfants de moins de 5 ans vivent dans le ménage ?",
          constraint=". >= 0 and . <= 15", constraint_message="Entre 0 et 15", **o),
        q("integer", "enfants_diarrhee", "Parmi eux, combien ont eu la diarrhée ces deux dernières semaines ?",
          relevant="${enfants_moins_5} > 0", constraint=". >= 0 and . <= ${enfants_moins_5}",
          constraint_message="Pas plus que le nombre d'enfants de moins de 5 ans", **o),
        q("end_group", "", ""),
        q("begin_group", "eau_hygiene", "Eau, hygiène et assainissement", relevant=oui),
        q("select_one source_eau", "source_eau", "Quelle est la principale source d'eau de boisson ?", **o),
        q("integer", "minutes_eau", "Combien de minutes faut-il pour aller chercher l'eau, attente et retour compris ?",
          hint="0 si l'eau est dans la concession", constraint=". >= 0 and . <= 480", constraint_message="Entre 0 et 480 minutes", **o),
        q("select_one toilette", "toilette", "Quel type de toilette le ménage utilise-t-il ?", **o),
        q("select_one oui_non", "toilette_partagee", "Cette toilette est-elle partagée avec un autre ménage ?",
          relevant="${toilette} != 'aucune'", **o),
        q("select_one lave_mains", "lave_mains", "Observation : que trouve-t-on à l'endroit où l'on se lave les mains ?", **o),
        q("end_group", "", ""),
        q("begin_group", "alimentation", "Alimentation des sept derniers jours", relevant=oui),
        *[q("integer", f"jours_{c}", f"{n} : combien de jours sur sept ?", constraint=". >= 0 and . <= 7",
            constraint_message="Entre 0 et 7 jours", **o) for c, n in ALIMENTS.items()],
        q("end_group", "", "")]


def creer(chemin=RACINE / "formulaire/enquete_menages.xlsx"):
    regions = list(csv.DictReader(open(RACINE / "donnees/regions_projet.csv", encoding="utf-8")))
    classeur = Workbook()
    f = classeur.active
    f.title = "survey"
    colonnes = ["type", "name", "label", "hint", "required", "relevant", "constraint", "constraint_message", "choice_filter"]
    f.append(colonnes)
    for ligne in lignes():
        f.append([ligne.get(c, "") for c in colonnes])
    c = classeur.create_sheet("choices")
    c.append(["list_name", "name", "label", "region"])
    for liste, options in CHOIX.items():
        for nom, libelle in options:
            c.append([liste, nom, libelle, ""])
    for r in regions:
        c.append(["region", r["region"], r["nom"], ""])
    for r in regions:
        for v in range(1, int(r["villages"]) + 1):
            c.append(["village", f"{r['region']}_{v:02d}", f"{r['nom']}, village {v}", r["region"]])
    s = classeur.create_sheet("settings")
    s.append(["form_title", "form_id", "version"])
    s.append(["Enquête ménages, projet fictif", "enquete_menages_demo", "1"])
    for feuille in classeur:
        for cellule in feuille[1]:
            cellule.font = Font(bold=True)
        for col in feuille.columns:
            feuille.column_dimensions[col[0].column_letter].width = min(60, max(len(str(x.value or "")) for x in col) + 2)
        feuille.freeze_panes = "A2"
    classeur.save(chemin)
    return chemin


if __name__ == "__main__":
    print(creer())
