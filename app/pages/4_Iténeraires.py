import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import routing

st.set_page_config(page_title="Itinéraires", page_icon="🧭", layout="wide")

st.title("Recommandeur d'itinéraires")
st.write("Neo4j trouve les trajets possibles, MongoDB donne le détail des retards de chaque tronçon.")


@st.cache_data
def charger_aeroports():
    lignes = config.neo4j_query(
        "MATCH (a:Airport) WHERE EXISTS { (a)-[:CONNECTS]-() } "
        "RETURN a.iata AS iata, a.name AS nom, a.city AS ville, a.country AS pays "
        "ORDER BY a.iata"
    )
    return {f"{l['iata']} - {l['nom']} ({l['ville']}, {l['pays']})": l["iata"] for l in lignes}


@st.cache_data
def compagnies(origine, destination):
    return routing.stats_compagnies(origine, destination)


def indice(libelles, code, defaut):
    for i, nom in enumerate(libelles):
        if nom.startswith(code + " "):
            return i
    return defaut


aeroports = charger_aeroports()
libelles = list(aeroports)

col1, col2, col3 = st.columns(3)
depart = col1.selectbox("Départ", libelles, index=indice(libelles, "LAX", 0))
arrivee = col2.selectbox("Arrivée", libelles, index=indice(libelles, "JFK", 1))
critere_choisi = col3.radio("Critère", ["Temps estimé (avec retards)", "Distance"])

col4, col5 = st.columns(2)
max_troncons = col4.slider(
    "Nombre maximum de vols", 1, 3, 2,
    help="3 vols = 2 escales. La recherche peut être plus lente entre de très grands aéroports.",
)
k = col5.slider("Nombre d'itinéraires proposés", 1, 5, 3)

st.caption(
    "Temps estimé = distance à 800 km/h + 30 min par vol + retard moyen du tronçon "
    "(retard moyen général si le tronçon n'a pas de statistiques) + 60 min par escale."
)

if st.button("Chercher", type="primary"):
    origine = aeroports[depart]
    destination = aeroports[arrivee]
    if origine == destination:
        st.warning("Choisis deux aéroports différents.")
    else:
        with st.spinner("Recherche dans Neo4j..."):
            retard_defaut = routing.retard_moyen_global()
            critere = "temps" if critere_choisi.startswith("Temps") else "distance"
            itineraires = routing.trouver_itineraires(
                origine, destination, max_troncons, critere, k, retard_defaut
            )
        routing.enregistrer_recherche(
            origine, destination, critere, max_troncons, itineraires, retard_defaut
        )
        st.session_state["resultat"] = (itineraires, retard_defaut)

resultat = st.session_state.get("resultat")

if resultat:
    itineraires, retard_defaut = resultat

    if not itineraires:
        st.warning("Aucun itinéraire trouvé. Augmente le nombre maximum de vols ou change d'aéroport.")
    else:
        # ----- Carte -----
        figure = go.Figure()
        for i, it in enumerate(itineraires, start=1):
            figure.add_trace(go.Scattergeo(
                lon=[e["lon"] for e in it["escales"]],
                lat=[e["lat"] for e in it["escales"]],
                text=[e["iata"] for e in it["escales"]],
                mode="lines+markers",
                name=f"Option {i}",
                hoverinfo="text",
            ))
        figure.update_layout(
            geo=dict(projection_type="natural earth", showland=True, fitbounds="locations"),
            margin=dict(l=0, r=0, t=0, b=0),
            height=450,
        )
        st.plotly_chart(figure)

        # ----- Détail de chaque option -----
        onglets = st.tabs([f"Option {i}" for i in range(1, len(itineraires) + 1)])
        for onglet, it in zip(onglets, itineraires):
            with onglet:
                resume = routing.resumer(it, retard_defaut)
                m1, m2, m3 = st.columns(3)
                m1.metric("Distance", f"{resume['km']:,.0f} km")
                m2.metric("Escales", resume["escales"])
                m3.metric("Temps estimé", routing.format_duree(resume["minutes"]))

                st.write("**Trajet :** " + " → ".join(e["iata"] for e in it["escales"]))

                lignes = []
                for t in it["troncons"]:
                    lignes.append({
                        "Tronçon": f"{t['origine']} → {t['destination']}",
                        "Distance (km)": t["km"],
                        "Retard moyen (min)": t["retard"],
                        "Annulations (%)": None if t["annulations"] is None else round(t["annulations"] * 100, 1),
                        "Vols dans les données": t["vols"],
                    })
                st.dataframe(pd.DataFrame(lignes), hide_index=True)

                for t in it["troncons"]:
                    with st.expander(f"Compagnies sur {t['origine']} → {t['destination']} (MongoDB)"):
                        lignes_cie = compagnies(t["origine"], t["destination"])
                        if lignes_cie:
                            tableau = pd.DataFrame(lignes_cie).rename(columns={
                                "_id": "Compagnie",
                                "vols": "Vols",
                                "retard_moyen": "Retard moyen (min)",
                                "annulations": "Annulations (%)",
                            })
                            tableau["Retard moyen (min)"] = tableau["Retard moyen (min)"].round(1)
                            tableau["Annulations (%)"] = (tableau["Annulations (%)"] * 100).round(1)
                            st.dataframe(tableau, hide_index=True)
                        else:
                            st.info("Pas assez de vols dans les données (liaison hors États-Unis ou très rare).")

# ----- Historique (MongoDB) -----
st.divider()
st.subheader("Historique des recherches (MongoDB)")

populaires = routing.routes_populaires(5)
if populaires:
    st.write(
        "**Routes les plus recherchées :** "
        + ", ".join(
            f"{p['_id']['origine']} → {p['_id']['destination']} ({p['recherches']})"
            for p in populaires
        )
    )

historique = routing.dernieres_recherches(10)
if historique:
    lignes = []
    for h in historique:
        lignes.append({
            "Date (UTC)": h["date"].strftime("%d/%m/%Y %H:%M"),
            "Départ": h["origine"],
            "Arrivée": h["destination"],
            "Critère": h["critere"],
            "Meilleur trajet": " → ".join(h.get("meilleur_trajet", [])) or "aucun",
            "Temps estimé": routing.format_duree(h["minutes_estimees"]) if "minutes_estimees" in h else "",
        })
    st.dataframe(pd.DataFrame(lignes), hide_index=True)
else:
    st.info("Aucune recherche enregistrée pour le moment.")