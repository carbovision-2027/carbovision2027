"""Vue 2 — Carte interactive des départements (évolution de la carte d'origine)."""
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_geojson_dep, charger_prix_stations


def afficher() -> None:
    _, _, df = charger_prix_stations()
    geojson = charger_geojson_dep()

    ui.bandeau("Carte des prix par département",
               "Prix médian affiché en station, par département, pour le carburant choisi.")

    f = ui.filtres_prix(df, "carte")
    d = m.filtrer(df, f["carburants"], f["anciennete_max"], f["sans_autoroute"], f["exclure_atypiques"])
    if ui.vide_si_necessaire(d):
        return
    med_nat = m.mediane_nationale(d)
    par_dep = m.ajouter_ecart_national(m.stats_departement(d), med_nat)

    c1, c2 = st.columns([2, 1])
    noms = dict(zip(par_dep["code_departement"], par_dep["departement"]))
    codes = sorted(noms)
    code = c1.selectbox("Département à mettre en évidence", [None] + codes,
                        format_func=lambda c: "France entière" if c is None else f"{c} — {noms[c]}",
                        key="carte_dep")
    mode = c2.radio("Couleur de la carte", ["Prix médian", "Écart à la médiane nationale"],
                    horizontal=True, key="carte_mode")

    k = st.columns(4)
    k[0].metric("Médiane nationale", viz.eur(med_nat))
    if code:
        ligne = par_dep.set_index("code_departement").loc[code]
        k[1].metric(f"Médiane — {ligne['departement']}", viz.eur(ligne["prix_median"]),
                    delta=f"{ligne['ecart_eur']:+.3f} €/L ({ligne['ecart_pct']:+.1f} %) vs national"
                    .replace(".", ","), delta_color="inverse")
        k[2].metric("Stations du département", ui.nombre(ligne["nb_stations"]))
        k[3].metric("Écart interquartile", viz.eur(ligne["iqr"]),
                    help="Différence entre le 3e et le 1er quartile des prix du département.")
        if ligne["nb_stations"] < m.SEUIL_FAIBLE_EFFECTIF:
            st.warning(f"Seulement {int(ligne['nb_stations'])} stations : médiane peu robuste, "
                       "à comparer avec prudence.", icon=":material/warning:")
    else:
        bas, haut = par_dep.nsmallest(1, "prix_median").iloc[0], par_dep.nlargest(1, "prix_median").iloc[0]
        k[1].metric("Département le moins cher", viz.eur(bas["prix_median"]), bas["departement"],
                    delta_color="off")
        k[2].metric("Département le plus cher", viz.eur(haut["prix_median"]), haut["departement"],
                    delta_color="off")
        k[3].metric("Stations prises en compte", ui.nombre(d["id_station"].nunique()))

    st.plotly_chart(viz.carte_departements(par_dep, geojson, "ecart" if mode.startswith("Écart") else "prix",
                                           code), width="stretch",
                    alt="Carte départementale du prix médian affiché ou de l’écart à la médiane nationale.")
    ui.note("Maille : département · Unité : €/L · Période : dernier prix connu de chaque station "
            f"(au plus tard le {df['date_maj'].max():%d/%m/%Y}). Une médiane départementale n'est pas "
            "un prix communal.")

    st.subheader("Tableau des départements")
    st.caption("Cliquez sur un en-tête de colonne pour trier.")
    tableau = par_dep.sort_values("prix_median")[
        ["code_departement", "departement", "prix_median", "ecart_eur", "ecart_pct",
         "nb_stations", "iqr", "prix_min", "prix_max", "fiabilite"]]
    st.dataframe(tableau, hide_index=True, width="stretch", height=420,
                 alt="Tableau triable des prix et effectifs par département.", column_config={
        "code_departement": "Code", "departement": "Département",
        "prix_median": st.column_config.NumberColumn("Médiane (€/L)", format="%.3f"),
        "ecart_eur": st.column_config.NumberColumn("Écart national (€/L)", format="%+.3f"),
        "ecart_pct": st.column_config.NumberColumn("Écart national (%)", format="%+.1f"),
        "nb_stations": "Stations",
        "iqr": st.column_config.NumberColumn("IQR (€/L)", format="%.3f"),
        "prix_min": st.column_config.NumberColumn("Min (€/L)", format="%.3f"),
        "prix_max": st.column_config.NumberColumn("Max (€/L)", format="%.3f"),
        "fiabilite": "Effectif",
    })
    ui.telecharger_csv(tableau, f"departements_{f['carburants']}.csv", cle="dl_carte")

    if code:
        st.subheader(f"Stations — {noms[code]}")
        st.dataframe(d[d["code_departement"] == code].sort_values("prix_eur_litre")[
            ["ville", "adresse", "type_route", "prix_eur_litre", "date_maj", "prix_atypique"]],
            hide_index=True, width="stretch",
            alt="Prix affichés, type de route et date de mise à jour des stations du département sélectionné.",
            column_config={
                "ville": "Commune", "adresse": "Adresse", "type_route": "Type",
                "prix_eur_litre": st.column_config.NumberColumn("Prix (€/L)", format="%.3f"),
                "date_maj": st.column_config.DatetimeColumn("Mise à jour", format="DD/MM/YYYY HH:mm"),
                "prix_atypique": "Atypique"})
