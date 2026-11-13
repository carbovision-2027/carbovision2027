# CARBOVISION 2027 — Datasets officiels et import reproductible

## Commandes

\`\`\`bash
pip install -r requirements.txt
pip install requests
python scripts/import_datasets.py --sources communes revenus mobilite historique
streamlit run essence.py
\`\`\`

Le script exige Internet. Il n'invente **aucune** donnée. Une source indisponible ou un schéma inattendu provoque une erreur explicite. L'application Streamlit existante et \`src/data_loader.py\` restent inchangés.

| Fichier produit | Origine | Année et remarque |
|---|---|---|
| \`dataset/insee/communes.geojson\` | [Etalab / contours administratifs 2026](https://etalab-datasets.geo.data.gouv.fr/2026/geojson/) | GeoJSON communes simplifié; \`properties.code\` |
| \`dataset/insee/communes_revenus.csv\` | [INSEE Filosofi 2023](https://www.insee.fr/fr/statistiques/8984752) via API Melodi \`DS_FILOSOFI_CC\` | Niveau de vie médian / UC (\`MED_SL\`), pauvreté (\`PR_MD60\`), population via \`DS_POPULATIONS_HISTORIQUES\` |
| \`dataset/insee/communes_mobilite.csv\` | [INSEE RP Activité des résidents 2022](https://www.insee.fr/fr/statistiques/8647006) | Somme des effectifs IRIS par commune (voiture / tous actifs occupés). **2022 et non 2023** |
| \`dataset/historique/prix_historique.csv\` | [État / archives prix carburants 2025–2026](https://www.prix-carburants.gouv.fr/rubrique/opendata/) | Prix hebdomadaire *reconstitué* d'un **panel échantillonné**, 5 stations par préfixe de département |

## Limitations à afficher dans l'interface et en soutenance

- **Filosofi 2023** : \`revenu_median_uc\` est un *niveau de vie par unité de consommation*, **pas un revenu médian individuel ou par ménage**. Les communes soumises au secret statistique doivent garder leur valeur manquante. Couverture : métropole et La Réunion selon diffusion 2023; pas de données universelles pour tous les DOM. Certaines communes fusionnées/associées ne sont pas publiées séparément.
- **Mobilité 2022** : géographie 2024 pour les IRIS, alors que Filosofi et les contours sont géographie 2026. La jointure par code INSEE peut manquer des communes et doit être auditée. Les données incluent les actifs qui vont au travail, pas tous les trajets, et n'identifient pas les ménages modestes automobilistes. La colonne \`taux_motorisation\` reste vide car absente de cette source.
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
for p in ('dataset/insee/communes_revenus.csv','dataset/insee/communes_mobilite.csv','dataset/historique/prix_historique.csv'):
    d=pd.read_csv(p,sep=';',decimal=',',dtype={'code_insee':str,'id_station':str})
    print(p, d.shape, d.isna().sum().to_dict())
PY
\`\`\`

Comparer ensuite la couverture des codes commune entre les millésimes et vérifier que les séries de prix montrent les tailles d'échantillon par jour. Privilégier une visualisation sans historique si le panel n'est pas documenté.

## Améliorations restantes

- Ajouter la motorisation des ménages issue d'une source INSEE logement harmonisée.
- Migrer la mobilité vers les tableaux 2023 NAV2A/NAV2B uniquement après validation des codes des dimensions 2023.
- Fournir dans l'interface une mention explicite « série hebdomadaire échantillonnée », et des informations sur le nombre de stations suivies.
- Documenter dans \`AI_USAGE.md\` l'assistance IA à l'écriture des scripts et **vérifier** chaque source, chaque calcul et chaque résultat.

Aucune estimation communale ne prouve qu'un ménage modeste précis achète de l'essence. Ce projet est un observatoire *exploratoire*, pas un système d'attribution d'aides.
