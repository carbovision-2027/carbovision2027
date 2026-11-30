"""Graphiques Plotly de l'observatoire (une fonction = une figure).

Règles appliquées :
- magnitude -> une seule teinte (bleu) du clair au foncé ; écart -> bleu/rouge avec
  milieu gris neutre ; identité -> couleurs catégorielles dans un ordre fixe ;
- un seul axe des ordonnées par graphique ; info-bulles sur toutes les marques ;
- l'information portée par la couleur est doublée (motif, symbole, libellé ou tableau).
"""
from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.metrics import INDICATEURS_INDICE, ORDRE_CARBURANTS

# Palette catégorielle validée (ordre fixe, jamais recyclé)
CATEGORIELLE = ["#0369a1", "#d97706", "#0f766e", "#7c3aed", "#475569", "#dc2626", "#0891b2", "#15803d"]
BLEU, ORANGE, AQUA = CATEGORIELLE[0], CATEGORIELLE[1], CATEGORIELLE[2]
ENCRE_SECONDAIRE = "#475569"
GRIS_MUET = "#64748b"
COULEURS_CARBURANTS = dict(zip(ORDRE_CARBURANTS, CATEGORIELLE))

SEQUENTIELLE = ["#dbeafe", "#bfdbfe", "#93c5fd", "#60a5fa", "#3b82f6", "#2563eb", "#1d4ed8", "#1e3a8a"]
DIVERGENTE = [[0.0, "#1d4ed8"], [0.25, "#93c5fd"], [0.5, "#f1f5f9"], [0.75, "#fca5a5"], [1.0, "#b91c1c"]]

CARTE_CENTRE = {"lat": 46.6, "lon": 2.4}
CARTE_ZOOM = 4.6


def eur(x: float, decimales: int = 3, unite: str = " €/L") -> str:
    """Format français : 2,250 €/L."""
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",") + unite


def mise_en_forme(fig: go.Figure, hauteur: int = 380) -> go.Figure:
    fig.update_layout(
        height=hauteur,
        margin=dict(l=8, r=8, t=36, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        hoverlabel=dict(font_size=13),
        separators=", ",
    )
    return fig


# --------------------------------------------------------------------------- #
# Cartes
# --------------------------------------------------------------------------- #
def carte_departements(par_dep: pd.DataFrame, geojson: dict, mode: str = "prix",
                       code_selection: str | None = None, hauteur: int = 620) -> go.Figure:
    """Choroplèthe départementale. mode = 'prix' (médiane) ou 'ecart' (écart à la médiane nationale)."""
    if mode == "ecart":
        borne = float(par_dep["ecart_eur"].abs().max()) or 0.01
        couleur, echelle, plage = "ecart_eur", DIVERGENTE, (-borne, borne)
        titre_legende = "Écart (€/L)"
    else:
        couleur, echelle, plage = "prix_median", SEQUENTIELLE, None
        titre_legende = "Prix médian (€/L)"
    fig = px.choropleth_map(
        par_dep, geojson=geojson, locations="code_departement",
        featureidkey="properties.code", color=couleur,
        color_continuous_scale=echelle, range_color=plage,
        hover_name="departement",
        hover_data={"code_departement": True, "prix_median": ":.3f", "ecart_eur": ":+.3f",
                    "ecart_pct": ":+.1f", "nb_stations": True, "fiabilite": True},
        labels={"code_departement": "Code", "prix_median": "Prix médian (€/L)",
                "ecart_eur": "Écart national (€/L)", "ecart_pct": "Écart national (%)",
                "nb_stations": "Stations", "fiabilite": "Effectif"},
        map_style="carto-positron", zoom=CARTE_ZOOM, center=CARTE_CENTRE, opacity=0.85,
    )
    fig.update_traces(marker_line_width=0.4, marker_line_color="white", selector=dict(type="choroplethmap"))
    if code_selection:
        fig.add_trace(go.Choroplethmap(
            geojson=geojson, locations=[code_selection], featureidkey="properties.code",
            z=[1], colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
            marker_line_width=3.5, marker_line_color="#0b0b0b", hoverinfo="skip",
        ))
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=hauteur,
                      coloraxis_colorbar=dict(title=titre_legende, thickness=12, len=0.6))
    return fig


def cadrage(geojson: dict) -> tuple[dict, float]:
    """Centre et niveau de zoom couvrant toutes les géométries du GeoJSON."""
    xs, ys = [], []

    def parcourir(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]), ys.append(c[1])
        else:
            for x in c:
                parcourir(x)

    for f in geojson["features"]:
        parcourir(f["geometry"]["coordinates"])
    if not xs:
        return CARTE_CENTRE, CARTE_ZOOM
    etendue = max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.4, 0.05)
    zoom = max(min(math.log2(360 / etendue) - 0.6, 11), 3)
    return {"lon": (min(xs) + max(xs)) / 2, "lat": (min(ys) + max(ys)) / 2}, zoom


def carte_communes(df: pd.DataFrame, geojson: dict, colonne: str, libelle: str,
                   hauteur: int = 620, centrer: bool = False) -> go.Figure:
    centre, zoom = cadrage(geojson) if centrer else (CARTE_CENTRE, CARTE_ZOOM)
    fig = px.choropleth_map(
        df, geojson=geojson, locations="code_insee", featureidkey="properties.code",
        color=colonne, color_continuous_scale=SEQUENTIELLE, hover_name="nom_commune",
        hover_data={"code_insee": True, colonne: ":.1f", "population": ":,.0f"},
        labels={colonne: libelle, "code_insee": "Code INSEE", "population": "Personnes"},
        map_style="carto-positron", zoom=zoom, center=centre, opacity=0.85,
    )
    fig.update_traces(marker_line_width=0)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=hauteur,
                      coloraxis_colorbar=dict(title=libelle, thickness=12, len=0.6))
    return fig


def carte_vulnerabilite_communes(df: pd.DataFrame, geojson: dict, score_col: str,
                                 indicateurs: list[str], hauteur: int = 620,
                                 libelle_couleur: str = "Indice exploratoire (0–100)") -> go.Figure:
    """Show scored communes and gray, explicitly unscored communes in context."""
    codes_score = set(df.loc[df[score_col].notna(), "code_insee"].astype(str))
    features = geojson.get("features", [])
    unscored = [f for f in features
                if str(f.get("properties", {}).get("code", "")) not in codes_score]
    score_geo = {"type": "FeatureCollection", "features": features}
    score_rows = df[df[score_col].notna()].copy()
    fig = px.choropleth_map(
        score_rows, geojson=score_geo, locations="code_insee", featureidkey="properties.code",
        color=score_col, range_color=(0, 100), color_continuous_scale=SEQUENTIELLE,
        hover_name="nom_commune",
        hover_data={"code_insee": True, score_col: ":.1f", "population": ":,.0f"},
        labels={score_col: libelle_couleur, "code_insee": "Code INSEE",
                "population": "Personnes (métadonnée Filosofi)"},
        map_style="carto-positron", opacity=0.9,
    )
    if unscored:
        index = df.set_index("code_insee", drop=False)
        missing_data = []
        locations = []
        names = []
        for feature in unscored:
            props = feature.get("properties", {})
            code = str(props.get("code", ""))
            locations.append(code)
            names.append(str(props.get("nom", code)))
            if code not in index.index:
                missing_data.append("Commune absente des indicateurs")
            else:
                row = index.loc[code]
                missing_data.append(", ".join(
                    INDICATEURS_INDICE[k]["libelle"] for k in indicateurs
                    if k not in row or pd.isna(row[k])) or "Valeur non disponible")
        context = go.Choroplethmap(
            geojson={"type": "FeatureCollection", "features": unscored},
            locations=locations, z=[0] * len(locations), featureidkey="properties.code",
            customdata=list(zip(locations, names, missing_data)),
            colorscale=[[0, "#e8ecf1"], [1, "#e8ecf1"]], zmin=0, zmax=1,
            showscale=False, marker_opacity=0.9, marker_line_color="white",
            marker_line_width=0.35,
            hovertemplate=("<b>%{customdata[1]}</b><br>Code INSEE : %{customdata[0]}<br>"
                           "Indice non calculé<br>Indicateurs manquants : %{customdata[2]}<extra></extra>"),
            name="Communes non scorées",
        )
        fig.add_trace(context)
        fig.data = (fig.data[-1], *fig.data[:-1])
    fig.update_traces(marker_line_width=0.4, marker_line_color="white")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=hauteur,
                      coloraxis=dict(cmin=0, cmax=100,
                                     colorbar=dict(title=libelle_couleur, thickness=12, len=0.6)))
    return fig


def comparaison_regions_vulnerabilite(regions: pd.DataFrame) -> go.Figure:
    """Compare median commune scores without treating commune counts as rates."""
    d = regions.sort_values("score_median", ascending=True)
    fig = px.bar(d, x="score_median", y="nom_region", orientation="h",
                 color="score_median", color_continuous_scale=SEQUENTIELLE,
                 range_color=(0, 100),
                 hover_data={"code_region": True, "communes_scorees": True,
                             "score_median": ":.1f", "score_q1": ":.1f", "score_q3": ":.1f"},
                 labels={"nom_region": "Région", "score_median": "Médiane des scores communaux",
                         "code_region": "Code région", "communes_scorees": "Communes avec score",
                         "score_q1": "Q1", "score_q3": "Q3"})
    fig.update_xaxes(range=[0, 100], title="Médiane du score communal (0–100)")
    fig.update_yaxes(title=None)
    fig.update_layout(coloraxis_showscale=False)
    fig.update_traces(text=d["score_median"].map(lambda x: f"{x:.1f}"),
                      textposition="outside", cliponaxis=False)
    return mise_en_forme(fig, max(360, 30 * len(d) + 100))


def contributions_vulnerabilite(contributions: pd.DataFrame) -> go.Figure:
    d = contributions.sort_values("contribution_points", ascending=True)
    fig = px.bar(d, x="contribution_points", y="indicateur", orientation="h",
                 color_discrete_sequence=[BLEU],
                 hover_data={"valeur": True, "poids_pct": ":.1f",
                             "contribution_points": ":.2f"},
                 labels={"indicateur": "Indicateur", "contribution_points": "Points sur 100",
                         "valeur": "Valeur observée", "poids_pct": "Poids normalisé (%)"})
    fig.update_xaxes(rangemode="tozero", title="Contribution pondérée au score (points)")
    fig.update_yaxes(title=None)
    fig.update_traces(text=d["contribution_points"].map(lambda x: f"{x:.1f}"),
                      textposition="outside", cliponaxis=False)
    return mise_en_forme(fig, max(280, 52 * len(d) + 120))


def carte_allocations_communes(df: pd.DataFrame, geojson: dict,
                               departements_geojson: dict | None = None,
                               hauteur: int = 520) -> go.Figure:
    """Carte locale des enveloppes territoriales hypothétiques (sans fond externe)."""
    centre, zoom = cadrage(geojson)
    fig = px.choropleth_map(
        df, geojson=geojson, locations="code_insee", featureidkey="properties.code",
        color="allocation_optimisee_eur", color_continuous_scale=SEQUENTIELLE,
        hover_name="nom_commune",
        hover_data={
            "code_insee": True,
            "allocation_optimisee_eur": ":,.0f",
            "population": ":,.0f",
            "priorite_personnalisee": ":.2f",
            "allocation_par_resident_eur": ":.2f",
        },
        labels={
            "code_insee": "Code INSEE",
            "allocation_optimisee_eur": "Enveloppe territoriale annuelle (€)",
            "population": "Population de référence (personnes)",
            "priorite_personnalisee": "Score de priorité (0–1)",
            "allocation_par_resident_eur": "Enveloppe par résident (€)",
        },
        map_style="white-bg", zoom=zoom, center=centre, opacity=0.9,
    )
    if departements_geojson and departements_geojson.get("features"):
        codes = [str(feature.get("properties", {}).get("code", ""))
                 for feature in departements_geojson["features"]]
        context = go.Choroplethmap(
            geojson=departements_geojson,
            locations=codes,
            z=[0] * len(codes),
            featureidkey="properties.code",
            colorscale=[[0, "#e2e8f0"], [1, "#e2e8f0"]],
            zmin=0,
            zmax=1,
            showscale=False,
            marker_opacity=0.65,
            marker_line_color="#94a3b8",
            marker_line_width=1.0,
            hoverinfo="skip",
            name="Limites départementales",
        )
        fig.add_trace(context)
        fig.data = (fig.data[-1], *fig.data[:-1])
    fig.update_traces(marker_line_width=0.45, marker_line_color="white")
    fig.update_layout(
        margin=dict(l=0, r=0, t=8, b=0), height=hauteur,
        coloraxis_colorbar=dict(title="Enveloppe<br>annuelle (€)", thickness=12, len=0.7),
    )
    return fig


# --------------------------------------------------------------------------- #
# Prix
# --------------------------------------------------------------------------- #
def barres_prix_carburants(stats: pd.DataFrame) -> go.Figure:
    s = stats.copy()
    fig = go.Figure(go.Bar(
        x=s["prix_median"], y=s["carburant"], orientation="h", marker_color=BLEU,
        error_x=dict(type="data", symmetric=False, array=s["q3"] - s["prix_median"],
                     arrayminus=s["prix_median"] - s["q1"], color=GRIS_MUET, thickness=1.5, width=4),
        text=[eur(v) for v in s["prix_median"]], textposition="inside", insidetextanchor="end",
        textfont_color="white",
        customdata=s[["q1", "q3", "nb_stations"]],
        hovertemplate="<b>%{y}</b><br>Prix médian : %{x:.3f} €/L<br>"
                      "Q1–Q3 : %{customdata[0]:.3f} – %{customdata[1]:.3f} €/L<br>"
                      "Stations : %{customdata[2]}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title="Prix médian (€/L) — barre d'erreur : écart interquartile")
    return mise_en_forme(fig)


def barres_stations_carburant(stats: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=stats["nb_stations"], y=stats["carburant"], orientation="h", marker_color=BLEU,
        text=[f"{n:,}".replace(",", " ") for n in stats["nb_stations"]], textposition="outside",
        hovertemplate="<b>%{y}</b><br>%{x} stations proposent ce carburant<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title="Nombre de stations")
    return mise_en_forme(fig)


def histogramme_prix(d: pd.DataFrame, mediane: float, titre_x: str = "Prix affiché (€/L)") -> go.Figure:
    fig = px.histogram(d, x="prix_eur_litre", nbins=60, color_discrete_sequence=[BLEU],
                       labels={"prix_eur_litre": titre_x})
    fig.update_traces(marker_line_width=1, marker_line_color="white",
                      hovertemplate="Prix : %{x} €/L<br>Stations : %{y}<extra></extra>")
    if pd.notna(mediane):
        fig.add_vline(x=mediane, line_width=2, line_dash="dash", line_color=ORANGE,
                      annotation_text=f"Médiane {eur(mediane)}", annotation_position="top right")
    fig.update_yaxes(title="Nombre de prix")
    return mise_en_forme(fig)


def boite_prix(d: pd.DataFrame, x: str, titre_x: str, ordre: list[str] | None = None) -> go.Figure:
    fig = px.box(d, x=x, y="prix_eur_litre", points="outliers", color_discrete_sequence=[BLEU],
                 category_orders={x: ordre} if ordre else None,
                 labels={x: titre_x, "prix_eur_litre": "Prix affiché (€/L)"})
    fig.update_traces(marker_size=3, marker_opacity=0.5)
    return mise_en_forme(fig, 420)


def barres_extremes(par_dep: pd.DataFrame, n: int = 10) -> go.Figure:
    hauts = par_dep.nlargest(n, "prix_median").assign(groupe=f"{n} plus chers")
    bas = par_dep.nsmallest(n, "prix_median").assign(groupe=f"{n} moins chers")
    d = pd.concat([bas, hauts]).drop_duplicates("code_departement")
    d["libelle"] = d["departement"] + " (" + d["code_departement"] + ")"
    fig = px.bar(d.sort_values("prix_median"), x="prix_median", y="libelle", orientation="h",
                 color="groupe", pattern_shape="fiabilite",
                 color_discrete_map={f"{n} moins chers": BLEU, f"{n} plus chers": ORANGE},
                 pattern_shape_map={"Suffisant": "",
                                    **{v: "/" for v in d["fiabilite"].unique() if v != "Suffisant"}},
                 hover_data={"nb_stations": True, "libelle": False, "prix_median": ":.3f"},
                 labels={"prix_median": "Prix médian (€/L)", "libelle": "", "groupe": "",
                         "fiabilite": "Effectif", "nb_stations": "Stations"})
    lo = d["prix_median"].min()
    fig.update_xaxes(range=[lo - 0.03, d["prix_median"].max() + 0.01])
    return mise_en_forme(fig, 34 * len(d) + 120)


def nuage_stations_prix(par_dep: pd.DataFrame, rho: float) -> go.Figure:
    fig = px.scatter(par_dep, x="nb_stations", y="prix_median", symbol="fiabilite",
                     color_discrete_sequence=[BLEU], log_x=True, hover_name="departement",
                     symbol_sequence=["circle", "x"],
                     hover_data={"code_departement": True, "prix_median": ":.3f", "fiabilite": False},
                     labels={"nb_stations": "Nombre de stations (échelle log)",
                             "prix_median": "Prix médian (€/L)", "fiabilite": "Effectif",
                             "code_departement": "Code"})
    fig.update_traces(marker_size=9, marker_line_width=1, marker_line_color="white")
    fig.add_annotation(xref="paper", yref="paper", x=1, y=1.0, showarrow=False, xanchor="right",
                       text=f"ρ de Spearman = {rho:.2f}".replace(".", ","),
                       font=dict(color=ENCRE_SECONDAIRE))
    return mise_en_forme(fig, 420)


def dispersion_departements(par_dep: pd.DataFrame, n: int = 25) -> go.Figure:
    d = par_dep.nlargest(n, "iqr").sort_values("iqr")
    d = d.assign(libelle=d["departement"] + " (" + d["code_departement"] + ")")
    fig = go.Figure(go.Scatter(
        x=d["prix_median"], y=d["libelle"], mode="markers", marker=dict(size=9, color=BLEU),
        error_x=dict(type="data", symmetric=False, array=d["q3"] - d["prix_median"],
                     arrayminus=d["prix_median"] - d["q1"], color=BLEU, thickness=2, width=0),
        customdata=d[["q1", "q3", "iqr", "nb_stations"]],
        hovertemplate="<b>%{y}</b><br>Médiane : %{x:.3f} €/L<br>Q1 : %{customdata[0]:.3f} · "
                      "Q3 : %{customdata[1]:.3f}<br>IQR : %{customdata[2]:.3f} €/L<br>"
                      "Stations : %{customdata[3]}<extra></extra>",
    ))
    fig.update_xaxes(title="Prix (€/L) — point : médiane, trait : Q1 → Q3")
    return mise_en_forme(fig, 26 * len(d) + 100)


def carte_regions_vulnerabilite(regions: pd.DataFrame, geojson: dict) -> go.Figure:
    """Compact national map of regional median commune scores; gray means unavailable."""
    all_features = geojson.get("features", [])
    scored_codes = set(regions["code_region"].astype(str))
    unscored = [feature for feature in all_features
                if str(feature.get("properties", {}).get("code", "")).zfill(2) not in scored_codes]
    data = regions.copy()
    data["code_region"] = data["code_region"].astype(str).str.zfill(2)
    full_geojson = {"type": "FeatureCollection", "features": all_features}
    fig = px.choropleth_map(
        data, geojson=full_geojson, locations="code_region", featureidkey="properties.code",
        color="score_median", range_color=(0, 100), color_continuous_scale=SEQUENTIELLE,
        hover_name="nom_region",
        hover_data={"code_region": True, "score_median": ":.1f", "communes_scorees": True,
                    "score_q1": ":.1f", "score_q3": ":.1f"},
        labels={"code_region": "Code région", "score_median": "Médiane communale (0–100)",
                "communes_scorees": "Communes scorées", "score_q1": "Q1", "score_q3": "Q3"},
        map_style="carto-positron", opacity=0.9,
    )
    if unscored:
        codes = [str(feature.get("properties", {}).get("code", "")).zfill(2)
                 for feature in unscored]
        names = [str(feature.get("properties", {}).get("nom", code))
                 for feature, code in zip(unscored, codes)]
        fig.add_trace(go.Choroplethmap(
            geojson={"type": "FeatureCollection", "features": unscored}, locations=codes,
            featureidkey="properties.code", z=[0] * len(codes),
            colorscale=[[0, "#cbd5e1"], [1, "#cbd5e1"]], zmin=0, zmax=1,
            showscale=False, marker_opacity=0.9, marker_line_color="white", marker_line_width=0.5,
            customdata=list(zip(names, codes)),
            hovertemplate="<b>%{customdata[0]}</b><br>Code région : %{customdata[1]}<br>Score non calculé<extra></extra>",
            name="Données insuffisantes",
        ))
        fig.data = (fig.data[-1], *fig.data[:-1])
    fig.update_layout(
        margin=dict(l=0, r=0, t=0, b=0), height=510,
        coloraxis=dict(cmin=0, cmax=100,
                       colorbar=dict(title="Score médian<br>0–100", thickness=12, len=0.6)),
    )
    return fig


def distribution_vulnerabilite(scores: pd.Series, seuil: float = 80) -> go.Figure:
    values = scores.dropna()
    distribution = pd.DataFrame({"score_vulnerabilite": values})
    fig = px.histogram(distribution, x="score_vulnerabilite", nbins=24,
                       color_discrete_sequence=[BLEU],
                       labels={"score_vulnerabilite": "Indice exploratoire (0–100)", "count": "Communes"})
    fig.add_vline(x=seuil, line_dash="dash", line_color=ORANGE, line_width=2,
                  annotation_text=f"Seuil descriptif : {seuil:.0f}")
    fig.update_xaxes(title="Indice exploratoire (0–100)", range=[0, 100])
    fig.update_yaxes(title="Nombre de communes")
    return mise_en_forme(fig, 360)


# --------------------------------------------------------------------------- #
# Historique
# --------------------------------------------------------------------------- #
def courbes_historique(serie: pd.DataFrame, avec_moyenne_mobile: bool) -> go.Figure:
    fig = go.Figure()
    for carb, g in serie.groupby("carburant", sort=False):
        c = COULEURS_CARBURANTS.get(carb, GRIS_MUET)
        fig.add_trace(go.Scatter(x=g["date"], y=g["prix_median"], name=carb, mode="lines",
                                 line=dict(color=c, width=2),
                                 hovertemplate=f"<b>{carb}</b> %{{x|%d/%m/%Y}}<br>"
                                               "Médiane : %{y:.3f} €/L<extra></extra>"))
        if avec_moyenne_mobile and "moyenne_mobile" in g:
            fig.add_trace(go.Scatter(x=g["date"], y=g["moyenne_mobile"], name=f"{carb} — moy. mobile 7 j",
                                     mode="lines", line=dict(color=c, width=1.5, dash="dot"),
                                     hovertemplate="Moy. mobile : %{y:.3f} €/L<extra></extra>"))
    fig.update_layout(hovermode="x unified")
    fig.update_yaxes(title="Prix médian national (€/L)")
    return mise_en_forme(fig, 440)


# --------------------------------------------------------------------------- #
# Simulation
# --------------------------------------------------------------------------- #
def courbes_scenarios(grille: pd.DataFrame, hausse: float, aide: float) -> go.Figure:
    fig = go.Figure()
    styles = iter([(BLEU, 2, "solid"), (ORANGE, 2, "solid"), (AQUA, 2, "solid")])
    for nom, g in grille.groupby("scenario", sort=False):
        # l'hypothèse de l'utilisateur se distingue par la forme (trait épais pointillé), pas seulement la couleur
        c, w, dash = ("#0b0b0b", 3.5, "dash") if nom == "Votre hypothèse" else next(styles, (GRIS_MUET, 2, "solid"))
        fig.add_trace(go.Scatter(x=g["hausse_eur_litre"], y=g["surcout_annuel"], name=nom,
                                 mode="lines", line=dict(color=c, width=w, dash=dash),
                                 hovertemplate=f"<b>{nom}</b><br>Hausse : %{{x:.2f}} €/L<br>"
                                               "Surcoût : %{y:.0f} €/an<extra></extra>"))
    if aide > 0:
        fig.add_hline(y=aide, line_dash="dash", line_color=ENCRE_SECONDAIRE,
                      annotation_text=f"Aide annuelle : {aide:.0f} €", annotation_position="top left")
    fig.add_vline(x=hausse, line_dash="dot", line_color=GRIS_MUET,
                  annotation_text="Hausse choisie", annotation_position="bottom right")
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(title="Hausse hypothétique du prix (€/L)")
    fig.update_yaxes(title="Surcoût annuel brut (€)")
    return mise_en_forme(fig, 420)


def barres_avant_apres(sim: dict) -> go.Figure:
    lib = ["Surcoût avant aide", "Reste à charge après aide"]
    val = [sim["surcout_annuel"], max(sim["surcout_net_annuel"], 0)]
    fig = go.Figure(go.Bar(x=lib, y=val, marker_color=[ORANGE, BLEU],
                           text=[eur(v, 0, " €") for v in val], textposition="outside",
                           hovertemplate="%{x} : %{y:.0f} €/an<extra></extra>"))
    fig.update_yaxes(title="€ par an", rangemode="tozero")
    return mise_en_forme(fig, 360)


def courbe_choc_scenario(grid: pd.DataFrame, mode: str) -> go.Figure:
    fig = go.Figure()
    label = "Hausse du prix (%)" if mode == "percent" else "Hausse du prix (€/L)"
    for column, name, color in (("gross_period_eur", "Surcoût brut sur la période", ORANGE),
                                ("net_period_eur", "Reste à charge après aide", BLEU)):
        fig.add_trace(go.Scatter(
            x=grid["change_value"], y=grid[column], name=name, mode="lines",
            line=dict(color=color, width=2.5),
            hovertemplate=f"<b>{name}</b><br>%{{x:.1f}}<br>%{{y:,.0f}} €<extra></extra>",
        ))
    fig.update_xaxes(title=label)
    fig.update_yaxes(title="Montant cumulé sur la durée choisie (€)", rangemode="tozero")
    return mise_en_forme(fig, 390)


def graphique_comparaison_scenarios(comparison: pd.DataFrame) -> go.Figure:
    melted = comparison.melt(
        id_vars="scenario_name", value_vars=["gross_period_eur", "net_period_eur"],
        var_name="type_cout", value_name="montant_eur")
    melted["type_cout"] = melted["type_cout"].map({
        "gross_period_eur": "Surcoût brut", "net_period_eur": "Reste à charge"})
    fig = px.bar(melted, x="scenario_name", y="montant_eur", color="type_cout", barmode="group",
                 color_discrete_map={"Surcoût brut": ORANGE, "Reste à charge": BLEU},
                 labels={"scenario_name": "Scénario", "montant_eur": "Coût sur la période (€)",
                         "type_cout": "Mesure"},
                 hover_data={"montant_eur": ":,.2f"})
    fig.update_xaxes(title=None)
    fig.update_yaxes(title="Coût sur la période (€)", rangemode="tozero")
    return mise_en_forme(fig, 390)


def carte_exposition_departements(departments: pd.DataFrame, geojson: dict) -> go.Figure:
    fig = px.choropleth_map(
        departments, geojson=geojson, locations="code_departement", featureidkey="properties.code",
        color="exposition_pct", color_continuous_scale=SEQUENTIELLE,
        hover_name="nom_departement",
        hover_data={"code_departement": True, "exposition_pct": ":.2f", "communes": True},
        labels={"code_departement": "Code département",
                "exposition_pct": "Reste à charge annuel / niveau de vie médian (%)",
                "communes": "Communes avec valeur"},
        map_style="white-bg", zoom=CARTE_ZOOM, center=CARTE_CENTRE, opacity=0.88,
    )
    fig.update_traces(marker_line_width=0.4, marker_line_color="white")
    fig.update_layout(
        margin=dict(l=0, r=0, t=0, b=0), height=560,
        coloraxis_colorbar=dict(title="Reste à charge<br>/ niveau de vie (%)", thickness=12, len=0.6),
    )
    return fig


# --------------------------------------------------------------------------- #
# Communes (activées si données INSEE)
# --------------------------------------------------------------------------- #
def histogramme_variable(df: pd.DataFrame, colonne: str, libelle: str) -> go.Figure:
    fig = px.histogram(df, x=colonne, nbins=50, color_discrete_sequence=[BLEU], labels={colonne: libelle})
    fig.update_traces(marker_line_width=1, marker_line_color="white")
    med = df[colonne].median()
    if pd.notna(med):
        fig.add_vline(x=med, line_dash="dash", line_color=ORANGE, line_width=2,
                      annotation_text=f"Médiane {med:,.1f}".replace(",", " ").replace(".", ","))
    fig.update_yaxes(title="Nombre de communes")
    return mise_en_forme(fig)


def nuage_communes(df: pd.DataFrame, x: str, y: str, lx: str, ly: str,
                   selection: list[str] | None = None, rho: float | None = None) -> go.Figure:
    fig = px.scatter(df, x=x, y=y, hover_name="nom_commune", opacity=0.35,
                     color_discrete_sequence=[BLEU], render_mode="webgl",
                     hover_data={"code_insee": True, "population": ":,.0f"},
                     labels={x: lx, y: ly, "code_insee": "Code INSEE", "population": "Personnes"})
    fig.update_traces(marker_size=5)
    if selection:
        s = df[df["code_insee"].isin(selection)]
        fig.add_trace(go.Scatter(x=s[x], y=s[y], mode="markers+text", text=s["nom_commune"],
                                 textposition="top center", name="Communes sélectionnées",
                                 marker=dict(size=12, color=ORANGE, symbol="diamond",
                                             line=dict(width=1.5, color="white"))))
    if rho is not None and pd.notna(rho):
        fig.add_annotation(xref="paper", yref="paper", x=1, y=1.0, showarrow=False, xanchor="right",
                           text=f"ρ de Spearman = {rho:.2f}".replace(".", ","),
                           font=dict(color=ENCRE_SECONDAIRE))
    return mise_en_forme(fig, 460)


def boite_par_departement(df: pd.DataFrame, colonne: str, libelle: str) -> go.Figure:
    fig = px.box(df, x="code_departement", y=colonne, color_discrete_sequence=[BLEU],
                 labels={"code_departement": "Département", colonne: libelle}, points=False)
    fig.update_xaxes(categoryorder="category ascending")
    return mise_en_forme(fig, 420)
