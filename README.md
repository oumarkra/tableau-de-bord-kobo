# Du formulaire Kobo au tableau de bord avec carte

Un questionnaire prêt pour KoboToolbox, un contrôle de la qualité des fiches, et un tableau de bord interactif qui s'ouvre dans un navigateur, même sans connexion internet.

*From a KoboToolbox form to an offline interactive dashboard: XLSForm, data-quality checks (duplicates, short interviews, GPS outside the declared region), survey-weighted indicators with cluster-robust confidence intervals, and a regional map of Côte d'Ivoire. Demo data is fictional.*

![Tableau de bord](resultats/apercu.png)

**Les données de démonstration sont fictives.** Aucun chiffre ne décrit la situation réelle de ces régions.

**Pour l'essayer : [ouvrir le tableau de bord en ligne](https://oumarkra.github.io/tableau-de-bord-kobo/)**, sur ordinateur ou sur téléphone. Le même fichier fonctionne aussi sans connexion : `resultats/tableau_de_bord.html`.

## Le problème

Un tableau de bord affiche souvent un pourcentage et une couleur verte ou rouge. Il ne dit ni si les fiches sont fiables, ni si l'échantillon permet de conclure. Une équipe peut alors annoncer une cible atteinte sur la base du hasard.

## Ce que fait l'outil

1. **Collecter.** `formulaire/enquete_menages.xlsx` s'importe dans KoboToolbox. Les contrôles de saisie évitent les réponses impossibles, comme plus d'enfants scolarisés que d'enfants.
2. **Contrôler.** Les doublons, les refus et les entretiens de moins de 15 minutes sont écartés. Les fiches sans GPS, ou dont la position tombe hors de la région déclarée, sont signalées.
3. **Calculer.** Six indicateurs, par vague, par région et par sexe du chef de ménage. Chaque région pèse selon ses ménages ciblés.
4. **Décider.** Une cible est dite « atteinte » ou « non atteinte » seulement si tout l'intervalle de confiance est du même côté. Sinon, le résultat est « non concluant ».
5. **Protéger.** La page contient uniquement des résultats regroupés : aucune fiche, aucune position GPS. Un résultat fondé sur moins de 20 réponses n'est pas affiché.

## Indicateurs

| Indicateur | Définition | Cible |
|---|---|---:|
| Eau potable | Source améliorée, à 30 minutes au plus aller-retour | 75 % |
| Toilette améliorée | Avec dalle ou chasse d'eau, non partagée | 50 % |
| Lavage des mains | Eau et savon observés sur place | 45 % |
| Alimentation acceptable | Score de consommation alimentaire (PAM) supérieur à 35 | 70 % |
| Scolarisation | Enfants de 6 à 16 ans qui vont à l'école | 80 % |
| Diarrhée | Enfants de moins de 5 ans malades dans les deux semaines | 15 % au plus |

## Exemple

Sur les données fictives : 3 014 fiches reçues, 2 959 retenues, dans 100 villages de dix régions. Le contrôle retrouve toutes les erreurs glissées volontairement, dont 17 entretiens trop courts, tous réalisés par l'enquêteur E07.

Au dernier passage, 68,4 % des ménages ont accès à l'eau potable (intervalle : 64,5 à 72,0) pour une cible de 75 % : la cible n'est pas atteinte. Pourtant, huit régions sur dix restent « non concluantes », car une centaine d'entretiens par région ne suffit pas pour trancher.

## Utilisation

```bash
pip install -r requirements.txt
python src/construire.py donnees/export_kobo_demo.csv     # crée le tableau de bord dans resultats/
python -m pytest                                          # tests
```

**Avec vos données** : exportez vos fiches en CSV ou en Excel, avec les noms XML des questions, puis remplacez le nom du fichier. Pour télécharger directement depuis KoboToolbox :

```bash
export KOBO_TOKEN=votre_jeton
python src/construire.py --kobo IDENTIFIANT_DU_FORMULAIRE
```

Les régions et les ménages ciblés se règlent dans `donnees/regions_projet.csv`, les cibles dans `donnees/indicateurs.csv`, le questionnaire dans `src/formulaire.py` et les définitions dans `src/indicateurs.py`.

## Limites

- Le téléchargement par l'API est testé avec un serveur simulé, pas avec un vrai compte KoboToolbox.
- Le formulaire passe la validation officielle ODK, mais il n'a pas été utilisé sur le terrain.
- Les villages sont supposés tirés au hasard dans chaque région, et les mêmes sont revus à chaque vague.
- Avec dix villages par région, les intervalles régionaux restent approximatifs.
- Le seuil de 35 du score alimentaire se discute : le PAM propose 42 là où l'huile et le sucre sont consommés presque chaque jour.
- Les contours des régions sont simplifiés pour alléger la carte. Ils ne servent pas à fixer une limite administrative.

## Données

Contours : [geoBoundaries](https://www.geoboundaries.org), régions de Côte d'Ivoire, licence CC BY 4.0. Runfola et al. (2020), PLoS ONE 15(4), e0231866. Les autres données sont créées par `src/simuler.py`.
