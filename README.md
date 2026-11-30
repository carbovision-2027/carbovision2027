# CARBOVISION 2027 — Observatoire décisionnel de la vulnérabilité au carburant

> *Dans quelles communes les ménages modestes sont-ils les plus touchés par la hausse de l'essence,
> pour que l'État y cible son aide carburant en 2027 ?*

Application **Python / Streamlit / Plotly** fonctionnant uniquement à partir de fichiers CSV et GeoJSON.

## Lancer l'application

```bash
pip install -r requirements.txt
streamlit run essence.py
```

Tests : `python -m pytest`

Les données préparées sont versionnées : l'application fonctionne directement après un `git clone`.
Pour les régénérer depuis les sources officielles, voir la section « Importer les datasets » ci-dessous.

## Structure

```
essence.py                 point d'entrée : configuration, thème, navigation entre les 9 vues
dep.geojson                contours des départements (clé properties.code)
dataset/
  prix.csv                 un prix par (station, carburant) — instantané du 02/11/2026
  stations.csv             attributs des stations (département, type de route…)
  prix-des-carburants-en-france-flux-instantane-v2.csv   fichier brut d'origine (non lu par l'app)
  historique/prix_historique.csv           panel hebdomadaire de stations (archives 2025-2026)
  insee/communes_revenus.csv               Filosofi 2023 : niveau de vie médian, taux de pauvreté
  insee/communes_mobilite.csv              RP 2022 : voiture domicile-travail (IRIS agrégés)
  insee/communes.geojson                   contours communaux 2026 (simplifiés)
scripts/import_datasets.py  import reproductible des sources officielles
src/
  data_loader.py           lecture des fichiers, schémas attendus, cache Streamlit
  cleaning.py              normalisation des codes, prix invalides/atypiques, rapport qualité
  metrics.py               médianes, écarts, dispersion, historique, indice exploratoire, sensibilité
  optimization.py          objectifs et contraintes pour les enveloppes territoriales
  simulation.py            Fuel Shock Simulator (surcoût, aide, scénarios)
  visualizations.py        figures Plotly (palette, cartes, graphiques)
  ui.py                    composants d'interface (bandeau, filtres, états d'attente, export CSV)
  views/                   une vue par page, dont l'optimisation des aides
tests/                     tests pytest (données, indicateurs, simulation, allocation et chargement)
```

## Les 9 vues

| Vue | Contenu |
|---|---|
| 1. Tableau de bord | KPI, prix médian et disponibilité par carburant, distribution des prix |
| 2. Carte des départements | prix médian ou écart national, département mis en évidence, tableau triable, stations |
| 3. Analyse des prix | boîtes, histogramme, autoroute vs route, extrêmes, stations × prix, dispersion |
| 4. Évolution historique | panel hebdomadaire échantillonné de stations (voir `docs/SOURCES_IMPORT.md`) ; activée par `dataset/historique/prix_historique.csv` |
| 5. Communes modestes | carte communale, niveau de vie médian, taux de pauvreté, distributions, recherche par nom ou code INSEE — activée par les fichiers INSEE |
| 6. Mobilité et analyse croisée | voiture domicile-travail, motorisation, nuage niveau de vie × voiture, tableau multicritère |
| 7. Fuel Shock Simulator 2027 | surcoût annuel/mensuel, avant/après aide, scénarios, export, exposition des communes |
| 8. Decision Lab | indicateurs, ciblage exploratoire + sensibilité, qualité, provenance, méthodologie, exports |
| 9. Optimisation des aides | comparaison d'enveloppes territoriales hypothétiques sous contraintes déclarées |

Toutes les vues fonctionnent avec les données du dépôt. Si un fichier externe est supprimé,
la vue correspondante affiche le format attendu au lieu d'inventer des valeurs.

## Sources

| Données | Source officielle | Géographie |
|---|---|---|
| Prix instantanés | [Flux instantané v2 (data.economie.gouv.fr)](https://data.economie.gouv.fr/explore/dataset/prix-des-carburants-en-france-flux-instantane-v2) | stations |
| Historique des prix | [Archives annuelles prix-carburants](https://donnees.roulez-eco.fr/opendata/annee/2025) (import officiel, panel hebdomadaire) | stations |
| Revenus, pauvreté | [INSEE Filosofi 2023, base communes](https://www.insee.fr/fr/statistiques/8984752) (voir `docs/SOURCES_IMPORT.md`) | communes |
| Voiture domicile-travail | [INSEE RP 2022, activité des résidents (IRIS)](https://www.insee.fr/fr/statistiques/8647006), agrégé à la commune | communes |
| Motorisation | [INSEE RP, logement](https://www.insee.fr/fr/statistiques/8202349) — `P21_RP_VOIT1P / P21_RP` | communes |
| Contours communaux | [Etalab, contours administratifs](https://www.data.gouv.fr/datasets/contours-administratifs) (millésime 2026 dans le dépôt) | communes |

Les arrondissements de Paris, Lyon et Marseille sont regroupés en communes. Les communes fusionnées
entre deux géographies ne s'apparient pas (24 communes Filosofi sans contour) : c'est signalé, pas corrigé.

## Règles de méthode

- Médianes plutôt que moyennes ; prix invalides retirés (≤ 0,10 ou ≥ 5 €/L), prix atypiques
  (règle 3 × IQR par carburant) marqués et excluables ; par défaut, prix de 7 jours au plus.
- Historique : panel hebdomadaire échantillonné de stations, pas une médiane nationale exhaustive
  (voir `docs/SOURCES_IMPORT.md`).
- Départements de moins de 10 stations signalés comme fragiles.
- Une médiane départementale n'est pas un prix communal ; un prix affiché n'est pas le prix payé.
- Le taux de pauvreté n'est diffusé que pour 4 351 communes (secret statistique) : sans imputation.
- Un taux de pauvreté communal n'identifie pas les ménages modestes automobilistes (erreur écologique).
- Corrélation (ρ de Spearman) n'est pas causalité.
- Revenus datent de 2023, mobilité de 2022, prix de 2025-2026; géographies IRIS 2024 et communales 2026 ne coïncident pas parfaitement.
- Les simulations affichent leurs hypothèses ; l'indice de vulnérabilité est exploratoire,
  accompagné d'une analyse de sensibilité, et ne constitue pas une liste de bénéficiaires.
- Les départements d'outre-mer sont absents du jeu de prix actuel et du GeoJSON.


## Importer les datasets manquants (officiels)

Un importeur reproductible a été ajouté dans `scripts/import_datasets.py`.
Il crée directement les CSV/GeoJSON attendus par les vues « Communes modestes »,
« Mobilité », « Historique » et « Decision Lab » :

```bash
pip install requests
python scripts/import_datasets.py --sources communes revenus mobilite historique
python -m pytest
streamlit run essence.py
```

Le workflow `.github/workflows/import-official-datasets.yml` permet aussi un import sur GitHub Actions.
Documentation scientifique, sources, millésimes et limites :
[`docs/SOURCES_IMPORT.md`](docs/SOURCES_IMPORT.md).

**À savoir :** la mobilité importée est issue du RP **2022** (IRIS agrégés),
Filosofi est **2023**, les contours sont **2026**. L'historique des prix est un
**panel hebdomadaire échantillonné** de stations et non une médiane nationale
exhaustive. Ne pas utiliser un résultat simulé comme une mesure réelle de 2027.
- Prix des carburants : départements d'outre-mer non couverts (le ciblage est limité par défaut à la
  métropole et à la Corse).
