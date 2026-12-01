"""Local, deterministic explanation interface backed by allowlisted tools."""
from __future__ import annotations

import hashlib
import json

import pandas as pd
import streamlit as st

from src import copilot, pdf_report, ui


def _context() -> dict[str, object]:
    return {
        "active_scenario": st.session_state.get("carbovision_active_scenario"),
        "allocation_result": st.session_state.get("carbovision_allocation_result"),
        "selected_commune": st.session_state.get("carbovision_selected_commune"),
    }


def _fingerprint(context: dict[str, object]) -> str:
    encoded = json.dumps(context, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _render_details(tool: str | None, result: dict[str, object]) -> None:
    if not result:
        return
    if tool == "commune_profile" and result.get("found"):
        indicators = result.get("indicators", {})
        if isinstance(indicators, dict):
            rows = [{
                "Indicateur": values.get("label"),
                "Valeur": values.get("value"),
                "Poids (%)": values.get("weight_pct"),
                "Contribution (points)": values.get("contribution_points"),
            } for values in indicators.values() if isinstance(values, dict)]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                         alt="Valeurs observées, poids et contributions au score communal; une cellule vide signifie donnée manquante.")
        for source in result.get("sources", []):
            st.caption(str(source))
    elif tool == "active_scenario" and result.get("available"):
        inputs = result["inputs"]
        calc = result["calculation"]
        st.caption(
            f"Entrées : {inputs['fuel']}, prix {inputs['baseline_price_eur_litre']:.3f} €/L, "
            f"{inputs['annual_distance_km']:,.0f} km/an, {inputs['consumption_l_100km']:.2f} L/100 km, "
            f"aide {inputs['annual_aid_eur']:,.0f} €/an, budget public {inputs['public_budget_eur']:,.0f} €."
        )
        metrics = st.columns(3)
        metrics[0].metric("Prix après hausse hypothétique", f"{calc['new_price_eur_litre']:.3f} €/L")
        metrics[1].metric("Surcoût brut période", f"{calc['gross_period_eur']:,.0f} €")
        metrics[2].metric("Surcoût net modélisé", f"{calc['net_period_eur']:,.0f} €")
        st.caption(str(result["calculation_source"]))
    elif tool == "allocation_summary" and result.get("available"):
        strategies = result.get("strategies", [])
        if strategies:
            frame = pd.DataFrame(strategies)
            columns = [column for column in ("strategie_fr", "strategie", "allocation_eur",
                                                "reste_budget_eur", "part_objectif_pct",
                                                "communes_financees", "gini_enveloppes_communales")
                       if column in frame]
            st.dataframe(frame[columns], hide_index=True, width="stretch",
                         alt="Comparaison des stratégies territoriales, enveloppes, reliquats et objectifs modélisés.")
        sensitivity = result.get("sensitivity", [])
        if sensitivity:
            st.dataframe(pd.DataFrame(sensitivity), hide_index=True, width="stretch",
                         alt="Résultats de sensibilité des allocations aux variations de pondération.")
        st.caption(str(result["formulation"]))
        st.caption(str(result["limits"]))
    elif tool == "source_catalog":
        st.dataframe(pd.DataFrame(result.get("sources", [])), hide_index=True, width="stretch",
                     alt="Catalogue des sources publiques locales, fichiers versionnés et limites de provenance.")
        st.caption(str(result.get("documentation", "")))
    elif tool == "forecast_assessment" and result.get("available"):
        baselines = result.get("baselines", [])
        if baselines:
            st.dataframe(pd.DataFrame(baselines), hide_index=True, width="stretch",
                         alt="Erreurs rétrospectives des baselines de persistance sur l'historique échantillonné.")
        st.caption(str(result["limits"]))


def _answer(question: str) -> None:
    history = list(st.session_state.get("copilot_messages", []))
    response = copilot.repondre(question, _context())
    history.extend([
        {"role": "user", "content": question[:copilot.MAX_QUESTION_LENGTH]},
        {"role": "assistant", "content": response["message"],
         "tool": response["tool"], "result": response["result"]},
    ])
    st.session_state["copilot_messages"] = history[-16:]


def _render_message(entry: dict[str, object]) -> None:
    with st.chat_message(str(entry["role"])):
        st.write(entry["content"])
        if entry["role"] == "assistant":
            if entry.get("tool"):
                st.caption(f"Outil local autorisé : {entry['tool']} · sans API")
            result = entry.get("result")
            if isinstance(result, dict):
                _render_details(entry.get("tool"), result)


def afficher() -> None:
    ui.bandeau(
        "Copilote analytique",
        "Interroger les données et les calculs du projet avec des outils locaux déterministes et des sources vérifiables.",
    )
    st.info(
        "**Mode déterministe local.** Cette version n'appelle pas de modèle génératif, ne lit aucune clé API "
        "et n'accède ni au réseau ni à l'exécution de code. Elle route les questions vers un petit ensemble "
        "d'analyses autorisées et signale les demandes hors périmètre.",
        icon=":material/verified_user:",
    )
    st.caption(
        "Exemples : « profil commune 75056 », « résumer le scénario actif », « expliquer le budget et l'équité », "
        "« sources INSEE », « évaluer l'historique ». Les scores restent écologiques et les enveloppes sont hypothétiques."
    )

    existing_messages = st.session_state.get("copilot_messages", [])
    for entry in existing_messages:
        _render_message(entry)

    question = st.chat_input("Posez une question sur les scores, scénarios, budgets ou sources")
    if question:
        _answer(question)
        for entry in st.session_state["copilot_messages"][-2:]:
            _render_message(entry)

    st.divider()
    st.subheader("Rapport de décision")
    context = _context()
    fingerprint = _fingerprint(context)
    has_inputs = any(context.get(key) for key in ("active_scenario", "allocation_result", "selected_commune"))
    if not has_inputs:
        st.info("Sélectionnez une commune, transmettez un scénario ou calculez une allocation pour préparer un rapport contextualisé.")
    else:
        st.caption("Le PDF réunit uniquement les éléments disponibles dans cette session et leurs limites méthodologiques.")
        if (st.session_state.get("carbovision_report_fingerprint") != fingerprint
                or not st.session_state.get("carbovision_report_pdf")):
            try:
                document = pdf_report.generer_rapport_decision(context)
            except (TypeError, ValueError, RuntimeError) as exc:
                st.error(f"Le rapport n'a pas pu être préparé : {exc}")
            else:
                st.session_state["carbovision_report_pdf"] = document
                st.session_state["carbovision_report_fingerprint"] = fingerprint
        if (st.session_state.get("carbovision_report_fingerprint") == fingerprint
                and st.session_state.get("carbovision_report_pdf")):
            st.download_button(
                "Télécharger le rapport de décision (PDF)",
                data=st.session_state["carbovision_report_pdf"],
                file_name="carbovision_rapport_decision.pdf", mime="application/pdf",
                key="copilot_download_pdf", icon=":material/download:", on_click="ignore",
            )
