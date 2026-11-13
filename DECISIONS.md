# DECISIONS — CARBOVISION 2027

## 2026-11-13 — Données publiques communales
**Décision** : ajouter INSEE Filosofi 2023, population 2023 et mobilité RP 2022 sous forme de CSV dérivés. Conserver `code_insee` en texte pour les jointures. Aucun remplissage fictif des valeurs soumises au secret statistique.

**Motif** : la seule carte des prix par département ne répond pas à la problématique sur les communes et les ménages modestes.

**Limites** : géographies et millésimes différents ; mobilité de tous les actifs occupés et non des seuls ménages modestes.

## 2026-11-13 — Historique des prix
**Décision** : exploiter les archives 2025–2026, reconstruire le dernier prix connu à fréquence hebdomadaire pour un panel déterministe de stations, et documenter l'échantillonnage.

**Motif** : les dates de dernière mise à jour du flux instantané ne constituent pas une série temporelle.

**Limite** : panel de stations non exhaustif, non représentatif des achats des ménages.

## 2026-11-13 — Architecture
**Décision** : conserver Python, Streamlit, Pandas et Plotly. Ajouter un script de préparation indépendant et une GitHub Action. Les 8 vues existantes sont préservées.

**Contrôle** : pipeline testable, sources citées, statut GitHub Actions vérifiable.
