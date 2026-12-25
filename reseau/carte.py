"""Cartes et graphiques Plotly de la page Réseau (membre 3)."""
import math

import plotly.graph_objects as go

BLEU, ORANGE, GRIS, VIOLET = "#257de0", "#f47230", "#8a8f98", "#9085e9"
# Les plus grandes communautés ont chacune leur couleur, les autres sont en gris.
COULEURS_COMMUNAUTES = {1: "#257de0", 2: "#f47230", 3: "#00b894"}
KM_PAR_DEGRE = 111.2  # longueur d'un degré à la surface de la Terre

# clé -> (libellé, format, explication)
SCORES = {
    "degree": ("Degré (destinations directes)", ",.0f",
               "Le degré compte les aéroports que l'on peut rejoindre sans escale."),
    "pagerank": ("PageRank (hubs)", ",.2f",
                 "Le PageRank est élevé quand l'aéroport est relié à d'autres aéroports importants."),
    "betweenness": ("Betweenness (transit)", ",.0f",
                    "La Betweenness est élevée quand beaucoup de plus courts chemins passent par l'aéroport."),
}


def _mise_en_page(fig, hauteur, **geo):
    fig.update_layout(
        height=hauteur, margin=dict(l=0, r=0, t=0, b=0), separators=", ",
        geo=dict(showland=True, landcolor="rgba(138,143,152,0.18)", showcountries=True,
                 countrycolor="rgba(138,143,152,0.5)", coastlinecolor="rgba(138,143,152,0.5)", bgcolor="rgba(0,0,0,0)", showframe=False, **geo),
        legend=dict(orientation="h", y=0, yanchor="top", x=0, itemsizing="constant"),
    )
    return fig


def _infobulle(a):
    communaute = f"<br>Communauté {a['community']}" if a["community"] is not None else ""
    return f"<b>{a['iata']}</b> · {a['nom']}<br>{a['ville'] or ''}, {a['pays']}{communaute}"


def reseau(aeroports, score, par_communaute=False, depart=None, liaisons=()):
    """Carte du monde : la surface de chaque point est proportionnelle au score.

    depart et liaisons (liste d'aéroports) ajoutent les liaisons directes d'un aéroport.
    """
    libelle, format_, _ = SCORES[score]
    maximum = max(a[score] for a in aeroports) or 1

    groupes = {}
    for a in aeroports:
        c = a["community"] if par_communaute else None
        groupes.setdefault(c if c in COULEURS_COMMUNAUTES else None, []).append(a)

    fig = go.Figure()
    # Le gris d'abord, pour que les grandes communautés restent visibles au-dessus.
    for c in sorted(groupes, key=lambda c: (c is not None, c or 0)):
        points = sorted(groupes[c], key=lambda a: -a[score])  # les petits points au-dessus des grands
        if c:
            nom = f"Communauté {c} (" + ", ".join(a["iata"] for a in points[:3]) + "…)"
        else:
            nom = "Autres communautés" if par_communaute else "Aéroports"
        fig.add_trace(go.Scattergeo(
            lon=[a["lon"] for a in points], lat=[a["lat"] for a in points], name=nom,
            text=[_infobulle(a) for a in points], customdata=[a[score] for a in points],
            hovertemplate=f"%{{text}}<br>{libelle} : %{{customdata:{format_}}}<extra></extra>",
            marker=dict(size=[a[score] for a in points], sizemode="area", sizemin=2,
                        sizeref=2 * maximum / 26 ** 2,
                        opacity=0.3 if liaisons else 0.75,  # points atténués sous les liaisons
                        color=COULEURS_COMMUNAUTES.get(c, GRIS if par_communaute else BLEU),
                        line=dict(color="white", width=0.5)),
        ))

    if depart and liaisons:
        lon, lat = [], []
        for b in liaisons:  # None coupe le trait entre deux liaisons
            lon += [depart["lon"], b["lon"], None]
            lat += [depart["lat"], b["lat"], None]
        fig.add_trace(go.Scattergeo(
            lon=lon, lat=lat, mode="lines", name=f"Liaisons au départ de {depart['iata']}",
            line=dict(color=VIOLET, width=1), opacity=0.8, hoverinfo="skip",
        ))
    fig.update_layout(showlegend=len(fig.data) > 1)
    return _mise_en_page(fig, 480, projection_type="natural earth", lataxis_range=[-58, 85])


def _cercle(lat, lon, rayon_km, n=120):
    """Points situés à rayon_km du centre, dans toutes les directions."""
    lat = max(-89.9, min(89.9, lat))  # au pôle exact, la longitude n'a pas de sens
    d, la, lo = math.radians(rayon_km / KM_PAR_DEGRE), math.radians(lat), math.radians(lon)
    lats, lons = [], []
    for i in range(n + 1):
        cap = 2 * math.pi * i / n
        la2 = math.asin(math.sin(la) * math.cos(d) + math.cos(la) * math.sin(d) * math.cos(cap))
        lo2 = lo + math.atan2(math.sin(cap) * math.sin(d) * math.cos(la),
                              math.cos(d) - math.sin(la) * math.sin(la2))
        lats.append(math.degrees(la2))
        lons.append((math.degrees(lo2) + 180) % 360 - 180)
    return lats, lons


def recherche(lat, lon, nom_centre, trouves, rayon_km=None):
    """Carte centrée sur le point cherché, avec le cercle de recherche si rayon_km est donné."""
    fig = go.Figure()
    if rayon_km:
        lats, lons = _cercle(lat, lon, rayon_km)
        fig.add_trace(go.Scattergeo(lon=lons, lat=lats, mode="lines", name=f"Rayon de {rayon_km} km",
                                    line=dict(color=ORANGE, width=1.5), hoverinfo="skip"))
    fig.add_trace(go.Scattergeo(
        lon=[a["lon"] for a in trouves], lat=[a["lat"] for a in trouves], name="Aéroports trouvés",
        mode="markers+text" if len(trouves) <= 25 else "markers",
        text=[a["iata"] for a in trouves], textposition="top center",
        customdata=[[a["name"], a["distance_km"]] for a in trouves],
        hovertemplate="<b>%{text}</b> · %{customdata[0]}<br>%{customdata[1]:,.1f} km<extra></extra>",
        marker=dict(size=9, color=BLEU, line=dict(color="white", width=1)),
    ))
    fig.add_trace(go.Scattergeo(
        lon=[lon], lat=[lat], name=nom_centre, mode="markers",
        hovertemplate=f"<b>{nom_centre}</b><extra></extra>",
        marker=dict(size=13, color=ORANGE, symbol="star", line=dict(color="white", width=1)),
    ))
    # Projection centrée sur le point : les distances au centre sont exactes, le cercle reste rond.
    portee = rayon_km or max([a["distance_km"] for a in trouves], default=0)
    echelle = 180 / (max(portee, 20) / KM_PAR_DEGRE) * 0.72  # marge pour voir tout le cercle
    return _mise_en_page(fig, 520, resolution=50,
                         lonaxis_range=[lon - 180, lon + 180], lataxis_range=[-90, 90],
                         center=dict(lon=lon, lat=lat),
                         projection=dict(type="azimuthal equidistant", scale=max(echelle, 1),
                                         rotation=dict(lon=lon, lat=lat)))


def itineraire(escales):
    """Trajet passant par les escales, dans l'ordre. Plotly trace la route la plus courte sur le globe."""
    n = len(escales)
    fig = go.Figure(go.Scattergeo(
        lon=[e["lon"] for e in escales], lat=[e["lat"] for e in escales],
        mode="lines+markers+text", text=[e["iata"] for e in escales], textposition="top center",
        customdata=[[e["name"], e["city"] or ""] for e in escales],
        hovertemplate="<b>%{text}</b> · %{customdata[0]}<br>%{customdata[1]}<extra></extra>",
        line=dict(color=VIOLET, width=2.5),
        marker=dict(size=[12] + [9] * (n - 2) + [12], color=[ORANGE] + [BLEU] * (n - 2) + [ORANGE],
                    line=dict(color="white", width=1)),
    ))
    return _mise_en_page(fig, 420, projection_type="natural earth", lataxis_range=[-58, 85])


def nuage(lignes, score, titre_y, format_y, suffixe="", noms=()):
    """Un point par aéroport : score en abscisse, y (déjà converti dans la bonne unité) en ordonnée.

    noms : codes IATA à écrire à côté de leur point.
    """
    libelle, format_x, _ = SCORES[score]
    fig = go.Figure(go.Scatter(
        x=[a[score] for a in lignes], y=[a["y"] for a in lignes], mode="markers+text",
        text=[a["_id"] if a["_id"] in noms else "" for a in lignes], textposition="top center",
        customdata=[[a["_id"], a["city"] or "", a["flights"]] for a in lignes],
        hovertemplate=f"<b>%{{customdata[0]}}</b> · %{{customdata[1]}}<br>{libelle} : %{{x:{format_x}}}<br>"
                      f"{titre_y} : %{{y:{format_y}}}{suffixe}<br>%{{customdata[2]:,}} vols au départ<extra></extra>",
        marker=dict(size=9, color=BLEU, opacity=0.65, line=dict(color="white", width=0.5)),
    ))
    fig.update_xaxes(title=libelle)
    fig.update_yaxes(title=titre_y)
    fig.update_layout(height=420, margin=dict(l=10, r=30, t=20, b=10), separators=", ")
    return fig


def coupes(fermes, isoles):
    """Aéroports fermés et aéroports qui sortent du réseau principal à cause de la fermeture."""
    fig = go.Figure()
    for points, nom, couleur, taille, symbole in [
            (isoles, "Aéroports coupés du réseau", BLEU, 8, "circle"),
            (fermes, "Aéroports fermés", ORANGE, 14, "x")]:
        fig.add_trace(go.Scattergeo(
            lon=[a["lon"] for a in points], lat=[a["lat"] for a in points], name=nom, mode="markers",
            text=[f"<b>{a['iata']}</b> · {a['nom']}<br>{a['ville'] or ''}, {a['pays']}" for a in points],
            hovertemplate="%{text}<extra></extra>",
            marker=dict(size=taille, color=couleur, symbol=symbole, line=dict(color="white", width=1)),
        ))
    # fitbounds cadre la carte sur les points : autour d'Atlanta, ils se touchent à l'échelle du monde.
    return _mise_en_page(fig, 420, projection_type="mercator", fitbounds="locations", resolution=50)
