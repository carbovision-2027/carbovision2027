# DATA CARD — CARBOVISION 2027

## Objet et finalité
Étudier à l'échelle communale la vulnérabilité *territoriale estimée* à la hausse des carburants, pour explorer des scénarios publics en 2027. Ne permet pas d'identifier les personnes éligibles.

## Sources disponibles / en cours d'import
| Source | Unité | Période | Variables exploitées |
|---|---|---|---|
| INSEE Filosofi 2 | commune, géographie 2026 | 2023 | \`MED_SL\` (niveau de vie médian €/UC/an), \`PR_MD60\` (pauvreté %) |
| INSEE population légale | commune | 2023 | \`PMUN\` |
| INSEE Activité des résidents, exploitation complémentaire | IRIS → commune, géographie 2024 | 2022 | \`C22_ACTOCC15P\`, \`C22_ACTOCC15P_VOIT\` |
| État, Prix des carburants | station × carburant | 2025–2026 | \`maj\`, \`valeur\`, \`id\`, \`nom\` |
| Etalab, contours administratifs | commune | 2026 | \`properties.code\`, \`properties.nom\`, géométrie |

## Transformations
1. Jointure des sources communales par code INSEE sous forme texte; comparaison et signalement des communes non appariées.
2. Revenu/pauvreté : pas d'imputation des valeurs masquées; géographie de diffusion INSEE à respecter.
3. Mobilité : agréger les effectifs IRIS vers la commune puis calculer \`part_voiture_travail = 100 × actifs_voiture / actifs_total\`; un dénominateur nul donne NA.
4. Historique : reconstruire les prix en vigueur à dates hebdomadaires depuis les changements annoncés, sur un échantillon déterministe de cinq stations par préfixe départemental de code postal.
5. Les autres indicateurs de vulnérabilité sont des transformations exploratoires, non des mesures directes des ménages modestes automobilistes.

## Couverture mesurée lors du premier import, 13/11/2026
- 35 014 polygones de communes.
- 35 014 lignes de données communales (avec valeurs manquantes selon source).
- 29 772 valeurs de taux de pauvreté non diffusées/manquantes; seules 5 242 ont une valeur exploitable.
- 34 960 lignes agrégées de mobilité (RP 2022).
- 109 645 observations hebdomadaires reconstituées, panel de 476 stations de carburants (2025–2026).
Ces chiffres décrivent un import exécuté et **ne mesurent pas la représentativité**.

## Risques
- Absence de pauvreté dans de nombreuses petites communes par secret statistique : biais de sélection.
- Millésimes 2022/2023 et géographies 2024/2026 non parfaitement comparables.
- Mobilité observée chez les actifs, et non spécifiquement chez les ménages modestes.
- Échantillon historique des stations non représentatif des achats individuels; composition variable selon la date.
- Erreur écologique : ne pas attribuer une caractéristique communale à un individu.
- Pas de causalité établie. Scénarios 2027 non prévisionnels.

## Sources publiques
- https://www.insee.fr/fr/statistiques/8984752
- https://www.insee.fr/fr/statistiques/8647006
- https://www.prix-carburants.gouv.fr/rubrique/opendata/
- https://etalab-datasets.geo.data.gouv.fr/2026/geojson/

Pipeline : \`scripts/import_datasets.py\`; contrôles : workflow GitHub Actions, \`python -m pytest\`. Voir \`docs/SOURCES_IMPORT.md\`.
