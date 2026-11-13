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

## Structure

```
essence.py                 point d'entrée : configuration, thème, navigation entre les 8 vues
dep.geojson                contours des départements (clé properties.code)
dataset/
  prix.csv                 un prix par (station, carburant) — instantané
  stations.csv             attributs des stations (département, type de route…)
  prix-des-carburants-en-france-flux-instantane-v2.csv   fichier brut d'origine (non lu par l'app)
  historique/              (à fournir) prix_historique.csv
  insee/                   (à fournir) communes_revenus.csv, communes_mobilite.csv, communes.geojson
src/
  data_loader.py           lecture des fichiers, schémas attendus, cache Streamlit
  cleaning.py              normalisation des codes, prix invalides/atypiques, rapport qualité
  metrics.py               médianes, écarts, dispersion, historique, indice exploratoire, sensibilité
  simulation.py            Fuel Shock Simulator (surcoût, aide, scénarios)
  visualizations.py        figures Plotly (palette, cartes, graphiques)
  ui.py                    composants d'interface (bandeau, filtres, états d'attente, export CSV)
  views/                   une vue par fichier (accueil, carte, analyse_prix, historique,
                           communes, mobilite, simulateur, decision_lab)
tests/                     tests pytest (nettoyage, indicateurs, simulation, chargement)
.streamlit/config.toml     thème clair / sombre
```

## Les 8 vues

| Vue | Statut avec les données actuelles |
|---|---|
| 1. Tableau de bord | Opérationnelle |
| 2. Carte des départements | Opérationnelle (prix médian ou écart national, département mis en évidence, tableau triable, stations du département) |
| 3. Analyse des prix | Opérationnelle (boîtes, histogramme, autoroute vs route, extrêmes, nuage stations × prix, dispersion) |
| 4. Évolution historique | Conditionnelle — active avec `dataset/historique/prix_historique.csv` (panel échantillonné) |
| 5. Communes modestes | Conditionnelle — active avec `dataset/insee/communes_revenus.csv` |
| 6. Mobilité et analyse croisée | Conditionnelle — active avec les fichiers INSEE revenus et mobilité |
| 7. Fuel Shock Simulator 2027 | Opérationnel ; l'exposition des communes s'active avec les données INSEE |
| 8. Decision Lab | Indicateurs, qualité, méthodologie et téléchargements opérationnels ; ciblage exploratoire activé par les fichiers INSEE |

Les vues en attente s'activent **automatiquement** dès que les fichiers ci-dessous sont déposés.
Aucune donnée n'est inventée en leur absence.

## Données à ajouter

Conventions communes : séparateur `;`, décimale `,`, UTF-8, codes géographiques en texte.

**`dataset/historique/prix_historique.csv`** — historique prix-carburants (data.gouv.fr)

| Colonne | Contenu |
|---|---|
| `id_station` | identifiant de la station (comme `stations.csv`) |
| `date_maj` | date et heure du relevé `AAAA-MM-JJ HH:MM` |
| `carburant` | Gazole, E10, SP95, SP98, E85, GPLc |
| `prix_eur_litre` | prix affiché (€/L) |

Au moins 14 jours distincts sont nécessaires ; la moyenne mobile 7 jours demande 28 jours.

**`dataset/insee/communes_revenus.csv`** — INSEE Filosofi, niveau communal

| Colonne | Contenu |
|---|---|
| `code_insee` | code commune INSEE, 5 caractères (`01004`, `2A004`) |
| `nom_commune` | libellé |
| `code_departement` | `01`…`95`, `2A`, `2B`, `971`… |
| `population` | population municipale |
| `revenu_median_uc` | revenu disponible médian par unité de consommation (€/an) |
| `taux_pauvrete` | taux de pauvreté au seuil de 60 % (%) — vide si secret statistique |
| `annee` | millésime (optionnel) |

**`dataset/insee/communes_mobilite.csv`** — INSEE Recensement de la population

| Colonne | Contenu |
|---|---|
| `code_insee` | code commune INSEE |
| `part_voiture_travail` | part des actifs allant travailler en voiture (%) |
| `actifs_occupes` | nombre d'actifs occupés (optionnel) |
| `taux_motorisation` | part des ménages avec au moins une voiture (%) (optionnel) |
| `annee` | millésime (optionnel) |

**`dataset/insee/communes.geojson`** — contours communaux avec `properties.code` = code INSEE
(IGN Admin Express ou gregoiredavid/france-geojson, version simplifiée).

## Règles de méthode

- Médianes plutôt que moyennes ; prix invalides retirés (≤ 0,10 ou ≥ 5 €/L), prix atypiques
  (règle 3 × IQR par carburant) marqués et excluables ; par défaut, prix de 7 jours au plus.
- Départements de moins de 10 stations signalés comme fragiles.
- Une médiane départementale n'est pas un prix communal ; un prix affiché n'est pas le prix payé.
- Un taux de pauvreté communal n'identifie pas les ménages modestes automobilistes.
- Corrélation (ρ de Spearman) n'est pas causalité.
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
