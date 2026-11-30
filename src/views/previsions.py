"""Historical-panel assessment and explicitly conditional price scenarios."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

from src import forecasting, metrics as m, ui
from src.data_loader import charger_source


def afficher() -> None:
    ui.bandeau(
        "Intelligence prédictive",
        "Évaluer ce que permet réellement le panel historique, puis explorer un scénario de prix conditionnel.",
    )
    history, problems = charger_source("historique")
    if history is None:
        ui.etat_attente("historique", problems)
        return

    fuels = m.carburants_disponibles(history)
    if not fuels:
        st.info("Aucun prix historique valide n’est disponible pour l’analyse.")
        return
    preferred = "Gazole" if "Gazole" in fuels else fuels[0]
    fuel = st.selectbox("Carburant observé", fuels, index=fuels.index(preferred), key="forecast_fuel")
    weekly = forecasting.weekly_price_panel(history, fuel)
    if weekly.empty:
        st.info(f"Aucune observation hebdomadaire n’est disponible pour le {fuel}.")
        return
    diagnostics = forecasting.diagnostiquer_panel(weekly)
    diagnostics["unique_stations"] = int(history.loc[history["carburant"].eq(fuel), "id_station"].nunique())
    latest = pd.Timestamp(diagnostics["date_end"])
    age = (datetime.now(ZoneInfo("Europe/Paris")).date() - latest.date()).days

    st.warning(
        "**Aucune prévision nationale de prix 2027 n’est publiée.** Le fichier suit un échantillon de stations "
        "hebdomadaire non exhaustif et non représentatif. Moins de deux cycles annuels complets ne permettent "
        "pas d’estimer une saisonnalité stable; le test saisonnier rétrospectif est nettement moins performant "
        "que la simple persistance dans cet échantillon.",
        icon=":material/science:",
    )
    kpis = st.columns(4)
    kpis[0].metric("Observations hebdomadaires", str(diagnostics["weeks"]))
    kpis[1].metric("Période couverte", f"{diagnostics['date_start']:%d/%m/%Y} – {latest:%d/%m/%Y}")
    kpis[2].metric("Stations distinctes", ui.nombre(diagnostics["unique_stations"]))
    kpis[3].metric("Dernière observation", f"{age} jours", delta="échantillon ancien",
                   delta_color="inverse")
    st.caption(
        f"Nombre de stations par semaine : médiane {diagnostics['stations_median']:.0f}, "
        f"minimum {diagnostics['stations_min']}, maximum {diagnostics['stations_max']}. "
        f"Semaines attendues à cadence de 7 jours : {diagnostics['expected_weeks']}; "
        f"semaines sans prix pour ce carburant : {diagnostics['missing_weeks']}."
    )

    history_chart = px.line(
        weekly, x="date_maj", y="prix_median", markers=True,
        hover_data={"stations": True},
        labels={"date_maj": "Date de relevé hebdomadaire", "prix_median": "Prix médian observé (€/L)",
                "stations": "Stations de l’échantillon"},
    )
    history_chart.update_traces(line_color="#155fa0", marker_size=4)
    history_chart.update_yaxes(title="Prix médian observé (€/L)")
    history_chart.update_xaxes(title="Semaine observée")
    st.subheader("Historique du panel")
    st.plotly_chart(history_chart, width="stretch",
                    alt=f"Prix médian hebdomadaire observé pour le {fuel}, du {diagnostics['date_start']:%d/%m/%Y} au {latest:%d/%m/%Y}, à partir d’un échantillon variable de stations.")

    backtest = forecasting.evaluer_baselines(weekly)
    st.subheader("Validation chronologique des baselines")
    if backtest.empty:
        st.info("L’historique est trop court pour calculer ces baselines.")
    else:
        backtest_display = backtest.rename(columns={
            "modele": "Baseline", "horizon_semaines": "Horizon (semaines)",
            "origines": "Origines évaluées", "mae_eur_litre": "MAE (€/L)", "rmse_eur_litre": "RMSE (€/L)",
        })
        st.dataframe(
            backtest_display, hide_index=True, width="stretch",
            alt="Erreurs absolues et quadratiques des baselines naïve et saisonnière, évaluées en origine glissante sur un à huit semaines.",
            column_config={
                "MAE (€/L)": st.column_config.NumberColumn(format="%.3f"),
                "RMSE (€/L)": st.column_config.NumberColumn(format="%.3f"),
            },
        )
        error_chart = px.bar(
            backtest, x="horizon_semaines", y="mae_eur_litre", color="modele", barmode="group",
            labels={"horizon_semaines": "Horizon de vérification (semaines)",
                    "mae_eur_litre": "MAE rétrospective (€/L)", "modele": "Baseline"},
            hover_data={"rmse_eur_litre": ":.3f", "origines": True},
        )
        error_chart.update_yaxes(title="MAE rétrospective (€/L)")
        st.plotly_chart(error_chart, width="stretch",
                        alt="Comparaison des erreurs MAE des baselines de persistance et saisonnière aux horizons de une, quatre et huit semaines.")
        ui.note(
            "Évaluation walk-forward : chaque origine n’utilise que les semaines précédentes; les fenêtres "
            "se chevauchent et les erreurs ne sont donc pas indépendantes. Les 52 semaines précédentes "
            "représentent au plus un seul cycle annuel d’apprentissage et d’évaluation. Ces scores décrivent "
            "le panel historique, pas la performance future nationale. Aucun intervalle d’incertitude n’est justifié."
        )
        st.download_button(
            "Télécharger les résultats du backtest (CSV)", backtest.to_csv(index=False).encode("utf-8-sig"),
            file_name="validation_baselines_historique.csv", mime="text/csv", key="forecast_backtest_csv",
        )

    st.subheader("Projection conditionnelle, sans probabilité")
    st.caption(
        "Le tracé ci-dessous est une hypothèse saisie, pas un modèle ni une prévision : le prix de référence "
        "reste figé au dernier prix médian observé, puis une hausse constante s’applique pendant la durée choisie."
    )
    p1, p2 = st.columns(2)
    shock = p1.slider("Hausse hypothétique (%)", 0, 100, 30, 5, key="forecast_shock")
    horizon = p2.slider("Durée de l’hypothèse (semaines)", 1, 52, 12, 1, key="forecast_horizon")
    scenario_path = forecasting.projection_conditionnelle(weekly, float(shock), int(horizon))
    full_path = pd.concat([
        weekly.rename(columns={"prix_median": "prix_eur_litre"})
        .assign(trajectoire="Panel observé")[["date_maj", "trajectoire", "prix_eur_litre"]],
        scenario_path,
    ], ignore_index=True)
    scenario_chart = px.line(
        full_path, x="date_maj", y="prix_eur_litre", color="trajectoire",
        line_dash="trajectoire",
        labels={"date_maj": "Semaine", "prix_eur_litre": "Prix (€/L)", "trajectoire": "Série"},
    )
    scenario_chart.update_yaxes(title="Prix (€/L)")
    scenario_chart.update_xaxes(title="Date")
    st.plotly_chart(scenario_chart, width="stretch",
                    alt="Historique du panel suivi de deux chemins conditionnels: référence figée et hausse hypothétique constante, sans intervalle ni probabilité.")
    base_price = float(weekly["prix_median"].iloc[-1])
    st.metric("Dernière médiane du panel", f"{base_price:.3f} €/L")
    st.dataframe(scenario_path, hide_index=True, width="stretch",
                 alt="Prix des deux hypothèses conditionnelles par semaine, calculés depuis la dernière médiane du panel.",
                 column_config={"prix_eur_litre": st.column_config.NumberColumn("Prix hypothétique (€/L)", format="%.3f")})
    st.download_button(
        "Télécharger les chemins conditionnels (CSV)", scenario_path.to_csv(index=False).encode("utf-8-sig"),
        file_name="projection_conditionnelle_prix.csv", mime="text/csv", key="forecast_scenario_csv",
    )

    with st.expander("Pourquoi aucun modèle 2027 n’est publié"):
        st.markdown(
            "- Le panel contient moins de deux années complètes et au plus un cycle de 52 semaines pour une baseline saisonnière.\n"
            "- La composition de l’échantillon varie d’une semaine à l’autre; le panel n’est pas un échantillon national exhaustif ou représentatif.\n"
            "- Les prix sont des relevés affichés en station, pas les prix réellement payés par les ménages.\n"
            "- Les backtests courts réutilisent des origines qui se chevauchent; ils ne démontrent ni une stabilité temporelle ni une performance en 2027.\n"
            "- Une modélisation de 2027 demanderait un historique plus long, un plan d’échantillonnage documenté et une évaluation temporelle hors période."
        )
