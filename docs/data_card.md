# DATA CARD — CARBOVISION 2027

## Objet et finalité
Étudier à l'échelle communale la vulnérabilité *territoriale estimée* à la hausse des carburants, pour explorer des scénarios publics en 2027. Ne permet pas d'identifier les personnes éligibles.

## Sources disponibles / en cours d'import
| Source | Unité | Période | Variables exploitées |
|---|---|---|---|
| INSEE Filosofi 2 | commune, géographie 2026 | 2023 | \`MED_SL\` (niveau de vie médian €/UC/an), \`PR_MD60\` (pauvreté %) |
| INSEE population légale | commune | 2023 | \`PMUN\` |
| INSEE Activité des résidents, exploitation complémentaire | IRIS → commune, géographie 2024 | 2022 | \`C22_ACTOCC15P\`, \`C22_ACTOCC15P_VOIT\` |
| INSEE Logement - principaux indicateurs | commune, géographie 2026 | 2023 | `CARS=C_GE1` / `CARS=_T` : résidences principales avec au moins une voiture / ensemble des résidences principales |
| État, Prix des carburants | station × carburant | 2025–2026 | \`maj\`, \`valeur\`, \`id\`, \`nom\` |
| Etalab, contours administratifs | commune | 2026 | \`properties.code\`, \`properties.nom\`, géométrie |
| Etalab, contours régionaux 2026 | région, géographie 2026 | 2026 | `properties.code`, `properties.nom` |

## Transformations
1. Jointure des sources communales par code INSEE sous forme texte; comparaison et signalement des communes non appariées.
2. Revenu/pauvreté : pas d'imputation des valeurs masquées; géographie de diffusion INSEE à respecter.
3. Mobilité : agréger les effectifs IRIS vers la commune puis calculer \`part_voiture_travail = 100 × actifs_voiture / actifs_total\`; un dénominateur nul donne NA.
4. Motorisation : calculer `100 × résidences_principales_avec_voiture / résidences_principales`; un dénominateur nul laisse un taux manquant.
5. Historique : reconstruire les prix en vigueur à dates hebdomadaires depuis les changements annoncés, sur un échantillon déterministe de cinq stations par préfixe départemental de code postal.
6. Les autres indicateurs de vulnérabilité sont des transformations exploratoires, non des mesures directes des ménages modestes automobilistes.

## Proxy d’exposition brute pour l’allocation territoriale
- En mode exposition, le calcul combine `residences_principales_avec_voiture` (INSEE RP Logement 2023) avec le scénario choisi : `Bᵢ = résidences motoriséesᵢ × kilomètres annuels × consommation (L/100 km) / 100 × hausse (€/L) × durée / 12`.
- Le scénario d’usage est appliqué uniformément aux résidences principales estimées avec au moins une voiture. Les kilomètres, la consommation et la hausse ne sont pas observés au niveau communal.
- Le plafond d’allocation de chaque commune est le minimum entre la capacité fondée sur la population, la part maximale du budget et ce proxy d’exposition brute.
- Un plafond régional facultatif limite la somme des enveloppes de chaque région à une part choisie du budget total; il s’applique à l’identique aux cinq stratégies. C’est une contrainte territoriale de distribution, pas une mesure d’équité entre personnes.
- L’objectif optionnel maximise `Σ prioritéᵢ × min(enveloppeᵢ, Bᵢ)` sous le budget et les planchers. Il mesure une enveloppe territoriale pondérée compatible avec le proxy; il ne mesure ni dépenses observées, ni bénéficiaires éligibles, ni dépenses effectivement évitées.
- Les valeurs INSEE manquantes ne sont pas imputées et les communes concernées sont exclues de ce mode. Revenu/pauvreté et motorisation restent des marges communales séparées : aucune distribution conjointe de ménages modestes motorisés n’est inférée.

## Fraîcheur de l’instantané des prix
- L’instantané versionné dans `dataset/prix.csv` contient des relevés jusqu’au **02/11/2026**.
- Au **01/12/2026**, le relevé le plus récent a 29 jours; l’âge est recalculé au chargement dans le fuseau Europe/Paris car les colonnes d’âge exportées avec le CSV sont périssables.
- Aucune observation de cet instantané n’entre dans une fenêtre de fraîcheur de 7 jours au 01/12/2026. La vue d’ensemble ouvre l’archive complète et affiche son âge; les autres vues signalent l’absence de prix dans la fenêtre choisie.
- L’instantané n’a pas été rafraîchi pendant cette phase; l’application n’émet pas de valeur substitutive.

## Couverture mesurée lors du premier import, 13/11/2026
- 35 014 polygones de communes.
- 35 014 lignes de données communales (avec valeurs manquantes selon source).
- 29 772 valeurs de taux de pauvreté non diffusées/manquantes; seules 5 242 ont une valeur exploitable.
- 34 960 lignes agrégées de mobilité (RP 2022).
- Source RP 2023 motorisation : 34 858 communes importées et appariées aux contours; 6 taux manquants car dénominateur nul; 156 contours sans code dans ce fichier, dont arrondissements municipaux et territoires hors couverture.
- 109 645 observations hebdomadaires reconstituées, panel de 476 stations de carburants (2025–2026).
Ces chiffres décrivent un import exécuté et **ne mesurent pas la représentativité**.

## Risques
- Absence de pauvreté dans de nombreuses petites communes par secret statistique : biais de sélection.
- Millésimes 2022/2023 et géographies 2024/2026 non parfaitement comparables.
- Mobilité observée chez les actifs, et non spécifiquement chez les ménages modestes.
- Motorisation et revenu sont agrégés à la commune; leur association ne mesure pas la motorisation des ménages modestes.
- Échantillon historique des stations non représentatif des achats individuels; composition variable selon la date.
- Erreur écologique : ne pas attribuer une caractéristique communale à un individu.
- Pas de causalité établie. Scénarios 2027 non prévisionnels.

## Sources publiques
- https://www.insee.fr/fr/statistiques/8984752
- https://www.insee.fr/fr/statistiques/8647006
- https://www.insee.fr/fr/statistiques/8997194
- https://www.prix-carburants.gouv.fr/rubrique/opendata/
- https://etalab-datasets.geo.data.gouv.fr/2026/geojson/

Pipeline : \`scripts/import_datasets.py\`; contrôles : workflow GitHub Actions, \`python -m pytest\`. Voir \`docs/SOURCES_IMPORT.md\`.
