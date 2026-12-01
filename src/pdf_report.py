"""Create a local, reproducible CARBOVISION decision report as a PDF."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
import math
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, HRFlowable

from src import copilot, simulation

NAVY = colors.HexColor("#123B5D")
BLUE = colors.HexColor("#1C5CAB")
TEAL = colors.HexColor("#149B83")
INK = colors.HexColor("#253746")
MUTED = colors.HexColor("#667785")
PALE = colors.HexColor("#EEF4F7")
LINE = colors.HexColor("#D7E1E7")
WHITE = colors.white


def _safe(value: object, max_length: int = 500) -> str:
    text = str(value).strip()
    if len(text) > max_length:
        text = text[:max_length - 1] + "…"
    return escape(text)


def _eur(value: object) -> str:
    number = _finite(value)
    return f"{number:,.2f} €".replace(",", " ").replace(".", ",")


def _nombre(value: object, decimals: int = 0) -> str:
    number = _finite(value)
    return f"{number:,.{decimals}f}".replace(",", " ").replace(".", ",")


def _finite(value: object) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Le rapport contient une valeur numérique non finie.")
    return number


def _pct(value: object, multiplier: float = 1.0) -> str:
    return f"{_finite(value) * multiplier:.1f} %".replace(".", ",")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("CVTitle", parent=base["Title"], fontName="Helvetica-Bold",
                                fontSize=23, leading=27, textColor=NAVY, alignment=TA_LEFT,
                                spaceAfter=5 * mm),
        "subtitle": ParagraphStyle("CVSubtitle", parent=base["Normal"], fontSize=10.5,
                                   leading=15, textColor=MUTED, spaceAfter=6 * mm),
        "heading": ParagraphStyle("CVHeading", parent=base["Heading2"], fontName="Helvetica-Bold",
                                  fontSize=13, leading=16, textColor=NAVY, spaceBefore=3.5 * mm,
                                  spaceAfter=1.5 * mm, keepWithNext=True),
        "body": ParagraphStyle("CVBody", parent=base["BodyText"], fontSize=9.2, leading=13,
                                textColor=INK, spaceAfter=2.2 * mm),
        "small": ParagraphStyle("CVSmall", parent=base["BodyText"], fontSize=7.6, leading=9.5,
                                textColor=MUTED, spaceAfter=1.2 * mm),
        "table": ParagraphStyle("CVTable", parent=base["BodyText"], fontSize=8, leading=10,
                                textColor=INK),
        "table_header": ParagraphStyle("CVTableHeader", parent=base["BodyText"], fontName="Helvetica-Bold",
                                       fontSize=8, leading=10, textColor=WHITE),
        "source": ParagraphStyle("CVSource", parent=base["BodyText"], fontSize=7.1, leading=8.3,
                                  textColor=MUTED),
        "callout": ParagraphStyle("CVCallout", parent=base["BodyText"], fontName="Helvetica-Bold",
                                  fontSize=9, leading=13, textColor=NAVY, borderColor=LINE,
                                  borderWidth=0.6, borderPadding=8, backColor=PALE,
                                  spaceBefore=2 * mm, spaceAfter=3 * mm),
    }


def _paragraph(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_safe(text), style)


def _table(rows: list[list[object]], widths: list[float], *, header: bool = True,
           right_columns: tuple[int, ...] = ()) -> Table:
    styles = _styles()
    converted: list[list[object]] = []
    for row_index, row in enumerate(rows):
        style = styles["table_header"] if header and row_index == 0 else styles["table"]
        converted.append([_paragraph(value, style) for value in row])
    table = Table(converted, colWidths=widths, repeatRows=1 if header else 0,
                  hAlign="LEFT", splitByRow=1)
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), NAVY),
                     ("LINEBELOW", (0, 0), (-1, 0), 0.8, NAVY)]
    first_body_row = 1 if header else 0
    commands += [("ROWBACKGROUNDS", (0, first_body_row), (-1, -1), [WHITE, PALE])]
    for column in right_columns:
        commands.append(("ALIGN", (column, first_body_row), (column, -1), "RIGHT"))
    table.setStyle(TableStyle(commands))
    return table


def _draw_page(canvas, document) -> None:
    canvas.saveState()
    page_width, page_height = A4
    canvas.setFillColor(NAVY)
    canvas.rect(0, page_height - 13 * mm, page_width, 13 * mm, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 8.5)
    canvas.drawString(document.leftMargin, page_height - 8.5 * mm, "CARBOVISION 2027")
    canvas.setFillColor(MUTED)
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(document.leftMargin, 14 * mm, page_width - document.rightMargin, 14 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(document.leftMargin, 9.5 * mm,
                      "Rapport de scénarios territoriaux · Données publiques versionnées")
    canvas.drawRightString(page_width - document.rightMargin, 9.5 * mm,
                           f"{document.page}")
    canvas.restoreState()


def generer_rapport_decision(context: dict[str, object]) -> bytes:
    """Return a PDF based only on the current validated session record."""
    if not isinstance(context, dict):
        raise ValueError("Les données du rapport doivent être un objet validé.")
    raw_scenario = context.get("active_scenario")
    scenario = simulation.fuel_scenario_from_dict(raw_scenario) if isinstance(raw_scenario, dict) else None
    scenario_result = simulation.simuler_scenario(scenario) if scenario else None
    profile = context.get("selected_commune")
    allocation = copilot.executer_outil("allocation_summary", {}, context)
    has_profile = (isinstance(profile, dict) and bool(profile.get("code_insee"))
                   and bool(profile.get("nom_commune")))
    if not scenario_result and not allocation.get("available") and not has_profile:
        raise ValueError("Transmettez un scénario, un profil communal ou un résultat d'allocation valide avant le rapport.")
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=22 * mm, bottomMargin=20 * mm,
        title="CARBOVISION 2027 — Rapport de décision territoriale",
        author="CARBOVISION 2027",
        subject="Scénarios conditionnels sur données publiques",
    )
    styles = _styles()
    story: list[object] = [Spacer(1, 4 * mm)]
    story.append(Paragraph("Rapport de décision<br/>territoriale", styles["title"]))
    generated_at = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M (Europe/Paris)")
    story.append(Paragraph(f"Généré le {generated_at} · Analyse locale reproductible", styles["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.3, color=TEAL, spaceAfter=4 * mm))
    story.append(Paragraph(
        "Ce document rassemble les entrées du scénario actif et, si disponibles dans cette session, "
        "le profil communal et les résultats de répartition. Les calculs sont déterministes; les "
        "résultats décrivent des hypothèses et des enveloppes territoriales.", styles["body"]))
    story.append(Paragraph("Résumé exécutif", styles["heading"]))
    executive = []
    if scenario_result:
        executive.append(
            f"Scénario {scenario.name} · {scenario.fuel} · {scenario.change_value:g} "
            f"{'%' if scenario.change_mode == 'percent' else '€/L'} · "
            f"{scenario.duration_months} mois · surcoût net modélisé {_eur(scenario_result['net_period_eur'])}."
        )
    if allocation.get("available"):
        executive.append(
            f"Allocation territoriale · budget {_eur(allocation['budget_eur'])} · "
            f"enveloppes {_eur(allocation['alloue_eur'])} · reliquat {_eur(allocation['reste_eur'])}."
        )
    if isinstance(profile, dict) and profile.get("nom_commune"):
        score = profile.get("score_vulnerabilite")
        score_text = "score non calculable" if score is None else f"score exploratoire {float(score):.1f}/100"
        executive.append(f"Profil sélectionné · {profile['nom_commune']} ({profile.get('code_insee', '')}) · {score_text}.")
    story.append(Paragraph("<br/>".join(_safe(item) for item in executive), styles["callout"]))

    if scenario and scenario_result:
        story.append(Paragraph("1. Hypothèses et calcul du choc", styles["heading"]))
        change_label = (f"+{scenario.change_value:g} % du prix de référence"
                        if scenario.change_mode == "percent"
                        else f"+{scenario.change_value:g} €/L")
        scope = scenario.geographic_scope
        if scenario.geographic_code:
            scope += f" · code {scenario.geographic_code}"
        assumption_rows = [
            ["Entrée", "Valeur"],
            ["Carburant et prix de référence", f"{scenario.fuel} · {_finite(scenario.baseline_price_eur_litre):.3f} €/L"],
            ["Hausse hypothétique", change_label],
            ["Usage supposé", f"{_nombre(scenario.annual_distance_km)} km/an · {_nombre(scenario.consumption_l_100km, 2)} L/100 km"],
            ["Durée et aide hypothétique", f"{scenario.duration_months} mois · {_eur(scenario.annual_aid_eur)} par an"],
            ["Périmètre et budget public déclaré", f"{scope} · {_eur(scenario.public_budget_eur)}"],
        ]
        story.append(_table(assumption_rows, [62 * mm, 112 * mm]))
        calculation_rows = [
            ["Résultat", "Sur la période", "Annualisé"],
            ["Surcoût brut du carburant", _eur(scenario_result["gross_period_eur"]), _eur(scenario_result["gross_annualized_eur"])],
            ["Aide hypothétique", _eur(scenario_result["aid_period_eur"]), _eur(scenario_result["annual_aid_eur"])],
            ["Surcoût net modélisé", _eur(scenario_result["net_period_eur"]), _eur(scenario_result["net_annualized_eur"])],
        ]
        story.append(Spacer(1, 3 * mm))
        story.append(_table(calculation_rows, [65 * mm, 54 * mm, 55 * mm], right_columns=(1, 2)))
        story.append(Paragraph(
            "Formule : litres = distance annuelle × consommation / 100; surcoût brut = litres × hausse en €/L × durée/12. "
            "Le surcoût net est borné à zéro par le modèle si l'aide excède le surcoût brut. "
            "Distance, consommation, aide et choc sont des paramètres saisis; aucun coût de ménage n'est observé.",
            styles["small"]))

    if isinstance(profile, dict) and profile.get("nom_commune"):
        story.append(Paragraph("2. Profil communal sélectionné", styles["heading"]))
        score = profile.get("score_vulnerabilite")
        score_line = ("Score non calculable; au moins un indicateur sélectionné est manquant."
                      if score is None else
                      f"Indice exploratoire : {_nombre(score, 1)}/100 · {_safe(profile.get('classement', ''))} · "
                      f"rang descriptif {profile.get('rang', '—')} sur {profile.get('communes_reference', '—')} communes scorées.")
        story.append(Paragraph(score_line, styles["body"]))
        indicator_rows = [["Indicateur", "Valeur", "Poids", "Contribution"]]
        indicators = profile.get("indicateurs", {})
        if isinstance(indicators, dict):
            for key, item in indicators.items():
                if not isinstance(item, dict):
                    continue
                indicator_value = item.get("valeur")
                if indicator_value is None:
                    value_label = "Manquante"
                elif key == "revenu_median_uc":
                    value_label = f"{_nombre(indicator_value)} €/an/UC"
                else:
                    value_label = f"{_nombre(indicator_value, 1)} %"
                indicator_rows.append([
                    _indicator_label(key),
                    value_label,
                    "—" if item.get("poids_pct") is None else _pct(item["poids_pct"]),
                    "—" if item.get("contribution_points") is None else f"{_finite(item['contribution_points']):.2f} pts",
                ])
        if len(indicator_rows) > 1:
            story.append(_table(indicator_rows, [76 * mm, 33 * mm, 29 * mm, 36 * mm]))
        story.append(Paragraph(
            "Les données sont communales et agrégées. Elles ne décrivent pas les ménages d'une commune, "
            "n'établissent aucune causalité et ne déterminent pas l'éligibilité individuelle.", styles["small"]))

    if allocation.get("available"):
        story.append(Paragraph("3. Enveloppes territoriales et équité", styles["heading"]))
        allocation_rows = [
            ["Mesure", "Résultat"],
            ["Budget hypothétique", _eur(allocation["budget_eur"])],
            ["Enveloppes attribuées", _eur(allocation["alloue_eur"])],
            ["Reliquat non alloué", _eur(allocation["reste_eur"])],
            ["Communes candidates", str(allocation["communes_candidates"])],
            ["Communes avec enveloppe / candidates", f"{allocation['communes_financees']} / {allocation['communes_candidates']}"],
            ["Gini des enveloppes communales", f"{_finite(allocation['gini']):.3f}"],
            ["Part maximale constatée", _pct(allocation["part_max_observee"], 100)],
            ["Capacité totale sous les plafonds", _eur(allocation["capacite_totale_eur"])],
        ]
        if allocation.get("plafond_budget_region") is not None:
            allocation_rows.extend([
                ["Plafond choisi par region", _pct(allocation["plafond_budget_region"], 100)],
                ["Part regionale maximale observee", _pct(allocation.get("part_region_max_observee", 0), 100)],
            ])
        if allocation.get("exposition_brute_modelee_eur_total") is not None:
            allocation_rows.append([
                "Exposition brute proxy des communes candidates",
                _eur(allocation["exposition_brute_modelee_eur_total"]),
            ])
        story.append(_table(allocation_rows, [94 * mm, 80 * mm]))
        story.append(Spacer(1, 3 * mm))
        strategy_rows = [["Stratégie", "Alloué", "Reliquat", "Part objectif"]]
        for row in allocation["strategies"]:
            if not isinstance(row, dict):
                continue
            label = row.get("strategie_fr", row.get("strategie", ""))
            strategy_rows.append([
                label,
                _eur(row.get("allocation_eur", 0)),
                _eur(row.get("reste_budget_eur", 0)),
                _pct(row.get("part_objectif_pct", 0)),
            ])
        if len(strategy_rows) > 1:
            story.append(_table(strategy_rows, [63 * mm, 40 * mm, 40 * mm, 31 * mm]))
        story.append(Paragraph(
            f"Objectif modélisé : {_safe(allocation['formulation'])} "
            "Le Gini mesure la concentration entre les communes candidates; il ne mesure pas l'équité entre personnes. "
            "L'enveloppe n'est ni un nombre de bénéficiaires ni une estimation de réduction de dépenses.",
            styles["small"]))

        sensitivity_rows = [["Variation du poids", "Budget redistribué", "Communes modifiées", "Top 10 conservé"]]
        for row in allocation["sensitivity"]:
            if not isinstance(row, dict):
                continue
            sensitivity_rows.append([
                f"{row.get('indicateur', '')} · {row.get('variation_poids', '')}",
                _pct(row.get("part_budget_redistribuee_pct", 0)),
                _pct(row.get("communes_allocation_modifiee_pct", 0)),
                _pct(row.get("part_top10_conservee", 0), 100),
            ])
        if len(sensitivity_rows) > 1:
            story.append(Paragraph("Sensibilité des pondérations (±20 %)", styles["heading"]))
            story.append(_table(sensitivity_rows, [75 * mm, 34 * mm, 35 * mm, 30 * mm]))

    story.append(Paragraph("Sources et limites", styles["heading"]))
    source_rows: list[list[object]] = [[
        Paragraph("Source et provenance", styles["table_header"]),
        Paragraph("Fichier local et lien officiel", styles["table_header"]),
    ]]
    for source in copilot.SOURCES:
        source_rows.append([
            Paragraph(f"<b>{_safe(source['label'])}</b><br/>{_safe(source['provenance'])}", styles["source"]),
            Paragraph(
                f"{_safe(source['file'])}<br/>"
                f"<link href='{_safe(source['url'])}' color='#1C5CAB'>Source officielle</link>",
                styles["source"]),
        ])
    source_table = Table(source_rows, colWidths=[94 * mm, 80 * mm], hAlign="LEFT", repeatRows=1)
    source_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
    ]))
    story.append(source_table)
    story.append(Paragraph(
        "Instantanés locaux et transformations : docs/SOURCES_IMPORT.md et docs/data_card.md. "
        "Les millésimes des indicateurs communaux diffèrent; les prix historiques proviennent d'un panel non représentatif. "
        "Le rapport ne constitue pas un conseil juridique, une prévision de prix ou une décision d'attribution.", styles["small"]))

    doc.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    pdf = buffer.getvalue()
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise RuntimeError("La génération du rapport PDF n'a pas produit un document complet.")
    return pdf


def _indicator_label(key: str) -> str:
    return {
        "revenu_median_uc": "Niveau de vie médian par UC (€/an/UC)",
        "part_voiture_travail": "Voiture domicile-travail (%)",
        "taux_motorisation": "Résidences principales motorisées (%)",
        "taux_pauvrete": "Taux de pauvreté (%)",
    }.get(key, key)
