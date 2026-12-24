"""Graphiques Plotly de la page Retards."""
import plotly.graph_objects as go

BLEU = "#257de0"
# Ordre fixe : une cause garde toujours la même couleur.
COULEURS_CAUSES = {
    "late_aircraft": "#257de0", "carrier": "#f47230", "nas": "#00b894",
    "weather": "#f2a600", "security": "#ee7fac",
}
NOMS_CAUSES = {
    "late_aircraft": "Avion arrivé en retard", "carrier": "Compagnie",
    "nas": "Trafic aérien (NAS)", "weather": "Météo", "security": "Sécurité",
}
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

# clé -> (libellé, format des étiquettes, suffixe, facteur)
INDICATEURS = {
    "avg_arr_delay": ("Retard moyen à l'arrivée (min)", ".1f", " min", 1),
    "avg_dep_delay": ("Retard moyen au départ (min)", ".1f", " min", 1),
    "ontime_rate": ("Ponctualité (%)", ".1f", " %", 100),
    "cancel_rate": ("Taux d'annulation (%)", ".1f", " %", 100),
}


def _mise_en_page(fig, hauteur, haut=10, **options):
    fig.update_layout(height=hauteur, margin=dict(l=10, r=30, t=haut, b=10),
                      separators=", ", bargap=0.25, **options)
    return fig


def barres(noms, valeurs, format_=".1f", suffixe="", titre_axe=""):
    """Barres horizontales, dans l'ordre reçu de haut en bas."""
    fig = go.Figure(go.Bar(
        x=valeurs, y=noms, orientation="h", marker=dict(color=BLEU, cornerradius=4),
        texttemplate=f"%{{x:{format_}}}", textposition="outside", cliponaxis=False,
        hovertemplate=f"<b>%{{y}}</b><br>%{{x:{format_}}}{suffixe}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", type="category", automargin=True)
    fig.update_xaxes(title=titre_axe)
    return _mise_en_page(fig, 90 + 26 * len(noms))


def barres_indicateur(docs, noms, cle):
    libelle, format_, suffixe, facteur = INDICATEURS[cle]
    return barres(noms, [d[cle] * facteur for d in docs], format_, suffixe, libelle)


def jours(docs, cle):
    libelle, format_, suffixe, facteur = INDICATEURS[cle]
    docs = sorted(docs, key=lambda d: d["_id"])
    fig = go.Figure(go.Bar(
        x=[JOURS[d["_id"] - 1] for d in docs], y=[d[cle] * facteur for d in docs],
        marker=dict(color=BLEU, cornerradius=4),
        texttemplate=f"%{{y:{format_}}}", textposition="outside", cliponaxis=False,
        hovertemplate=f"<b>%{{x}}</b><br>%{{y:{format_}}}{suffixe}<extra></extra>",
    ))
    fig.update_yaxes(title=libelle)
    return _mise_en_page(fig, 340)


def mois(docs, cle):
    libelle, format_, suffixe, facteur = INDICATEURS[cle]
    docs = sorted(docs, key=lambda d: d["_id"])
    fig = go.Figure(go.Scatter(
        x=[d["_id"] + "-01" for d in docs], y=[d[cle] * facteur for d in docs],
        mode="lines", line=dict(color=BLEU, width=2),
        hovertemplate=f"%{{y:{format_}}}{suffixe}<extra></extra>",
    ))
    fig.update_xaxes(tickformat="%m/%Y", hoverformat="%m/%Y", dtick="M6")
    fig.update_yaxes(title=libelle)
    return _mise_en_page(fig, 340, hovermode="x unified")


def causes_par_compagnie(docs):
    """Part de chaque cause dans les minutes de retard de chaque compagnie."""
    fig = go.Figure()
    noms = [d["name"] for d in docs]
    totaux = [sum(d["delay_causes"].values()) or 1 for d in docs]
    for cause, couleur in COULEURS_CAUSES.items():
        fig.add_bar(
            x=[100 * d["delay_causes"][cause] / t for d, t in zip(docs, totaux)],
            y=noms, orientation="h", name=NOMS_CAUSES[cause],
            marker=dict(color=couleur, line=dict(color="rgba(255,255,255,0.9)", width=1)),
            hovertemplate=f"<b>%{{y}}</b><br>{NOMS_CAUSES[cause]} : %{{x:.1f}} %<extra></extra>",
        )
    fig.update_yaxes(autorange="reversed", automargin=True)
    fig.update_xaxes(title="Part des minutes de retard (%)", range=[0, 100])
    return _mise_en_page(fig, 150 + 26 * len(docs), haut=60, barmode="stack",
                         legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, traceorder="normal"))
