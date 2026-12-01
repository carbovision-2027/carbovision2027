# CARBOVISION 2027 — Datasets officiels et import reproductible

## Commandes

Le workflow `.github/workflows/import-official-datasets.yml` est manuel ou hebdomadaire et n'adopte aucun fichier dans Git. Il valide un staging puis le publie comme artefact de revue conservé 7 jours. Le jeton reçoit `contents: read` et `artifact-metadata: write`; le checkout désactive la persistance des identifiants. Les actions sont épinglées à `actions/checkout` v7.0.1 (`3d3c42e5…`), `actions/setup-python` v7.1.0 (`6d4fd22b…`) et `actions/upload-artifact` v7.0.2 (`cf430e03…`). Le workflow n'a pas été déclenché pendant cette phase.

\`\`\`bash
pip install -r requirements.txt
pip install requests
# téléchargement et validation en staging; aucun fichier existant n'est remplacé
python scripts/import_datasets.py --dry-run --sources communes regions revenus mobilite motorisation historique --staging-output output/refresh-review
# après examen du staging, exécution explicite avec adoption transactionnelle
python scripts/import_datasets.py --sources communes regions revenus mobilite motorisation historique
streamlit run essence.py
\`\`\`

Le script exige Internet et n'invente **aucune** donnée. Une source indisponible, un schéma inattendu, une clé dupliquée ou une couverture insuffisante fait échouer le lot avant adoption. `--dry-run` valide les données dans un répertoire temporaire; `--staging-output` peut copier ce lot validé vers un nouveau dossier de revue hors de `dataset/`. L'exécution sans `--dry-run` adopte les fichiers un par un avec sauvegarde des versions précédentes et restauration en cas d'échec. `dataset/import_manifest.json` enregistre l'horodatage UTC, les URL sources, le millésime, la géographie, les unités, les transformations, les lignes/features et le SHA-256 des fichiers produits. `src/data_loader.py` lit les sources communales et les joint par code INSEE.

À l’exécution, `src/data_loader.py` recalcule l’âge de chaque prix depuis `date_maj` dans `Europe/Paris`; les valeurs d’âge du CSV sont traitées comme périssables. L’instantané versionné va jusqu’au 02/11/2026 et n’a aucun relevé âgé de 7 jours ou moins au 01/12/2026. Un import de prix explicite est requis pour actualiser les fenêtres de fraîcheur.

| Fichier produit | Origine | Année et remarque |
|---|---|---|
| \`dataset/insee/communes.geojson\` | [Etalab / contours administratifs 2026](https://etalab-datasets.geo.data.gouv.fr/2026/geojson/) | GeoJSON communes simplifié; \`properties.code\` |
| \`dataset/insee/communes_revenus.csv\` | [INSEE Filosofi 2023](https://www.insee.fr/fr/statistiques/8984752) via API Melodi \`DS_FILOSOFI_CC\` | Niveau de vie médian / UC (\`MED_SL\`), pauvreté (\`PR_MD60\`), population via \`DS_POPULATIONS_HISTORIQUES\` |
| \`dataset/insee/communes_mobilite.csv\` | [INSEE RP Activité des résidents 2022](https://www.insee.fr/fr/statistiques/8647006) | Somme des effectifs IRIS par commune (voiture / tous actifs occupés). **2022 et non 2023** |
| `dataset/insee/communes_motorisation.csv` | [INSEE Logement 2023](https://www.insee.fr/fr/statistiques/8997194), Melodi `DS_RP_LOGEMENT_PRINC` | `CARS=C_GE1` / `CARS=_T`, `RP_MEASURE=DWELLINGS`, `OCS=DW_MAIN`; part des résidences principales avec au moins une voiture, géographie 01/01/2026 |
| `dataset/insee/regions.geojson` | [Etalab / contours administratifs 2026](https://etalab-datasets.geo.data.gouv.fr/2026/geojson/) | 26 régions et territoires pour libeller les comparaisons régionales |
| \`dataset/historique/prix_historique.csv\` | [État / archives prix carburants 2025–2026](https://www.prix-carburants.gouv.fr/rubrique/opendata/) | Prix hebdomadaire *reconstitué* d'un **panel échantillonné**, 5 stations par préfixe de département |

## Limitations à afficher dans l'interface et en soutenance

- **Filosofi 2023** : \`revenu_median_uc\` est un *niveau de vie par unité de consommation*, **pas un revenu médian individuel ou par ménage**. Les communes soumises au secret statistique doivent garder leur valeur manquante. Couverture : métropole et La Réunion selon diffusion 2023; pas de données universelles pour tous les DOM. Certaines communes fusionnées/associées ne sont pas publiées séparément.
- **Mobilité 2022** : géographie 2024 pour les IRIS, alors que Filosofi, la motorisation et les contours sont géographie 2026. Les données de mobilité incluent les actifs qui vont au travail, pas tous les trajets, et n’identifient pas les ménages modestes automobilistes.
- **Motorisation 2023** : le ratio est calculé comme `C_GE1 / _T × 100` sur les résidences principales. C’est un indicateur agrégé du recensement, pas le taux de ménages modestes possédant une voiture. Les valeurs indéfinies (dénominateur nul) restent manquantes. Les 34 858 codes importés s’alignent sur une partie des contours; les arrondissements municipaux et territoires absents de cette base gardent leurs valeurs manquantes.
- **Historique** : panel échantillonné avec tirage déterministe par hash, 5 stations/zone si disponibles; **ce n'est pas une série exhaustive nationale**. Les instantanés du panel sont hebdomadaires, reconstruits à partir des derniers prix connus. Les dates \`date_maj\` sont les dates d'observation reconstituées, pas celles de changement de prix. La carte des prix instantanés utilise un autre panel; ne pas les comparer naïvement.
- **Échantillonnage par code postal** : la Corse est groupée sous préfixe 20; le périmètre n'est pas calibré statistiquement sur la distribution de stations. Signaler toute variation de couverture des carburants et stations d'une semaine à l'autre.
- **2027** : prix, distances et montants d'aide sont des hypothèses de simulation et pas une prévision officielle.
- **Corrélation ≠ causalité** ; un score territorial ne permet pas d'identifier les individus éligibles.

## Contrôles manuels recommandés

\`\`\`bash
python -m pytest
python - <<'PY'
import pandas as pd
from pathlib import Path
for p in ('dataset/insee/communes_revenus.csv','dataset/insee/communes_mobilite.csv','dataset/insee/communes_motorisation.csv','dataset/historique/prix_historique.csv'):
    d=pd.read_csv(p,sep=';',decimal=',',dtype={'code_insee':str,'id_station':str})
    print(p, d.shape, d.isna().sum().to_dict())
PY
\`\`\`

Comparer ensuite la couverture des codes commune entre les millésimes et vérifier que les séries de prix montrent les tailles d'échantillon par jour. Privilégier une visualisation sans historique si le panel n'est pas documenté.

## Améliorations restantes

- Migrer la mobilité vers les tableaux 2023 NAV2A/NAV2B uniquement après validation des codes des dimensions 2023.
- Évaluer une prévision nationale uniquement après obtention d'un historique plus long et d'un plan d'échantillonnage documenté; la vue actuelle publie des diagnostics et des chemins conditionnels, pas une prévision.

Aucune estimation communale ne prouve qu'un ménage modeste précis achète de l'essence. Ce projet est un observatoire *exploratoire*, pas un système d'attribution d'aides.
