"""Page « Réseau » (membre 3) : analyse du réseau (Neo4j GDS), croisement avec les retards et géographie (MongoDB)."""
import sys

import pandas as pd
import streamlit as st

import config

if str(config.BASE) not in sys.path:
    sys.path.insert(0, str(config.BASE))

from reseau import carte, chemins, geo, metriques, resilience  # noqa: E402
from retards import charts  # noqa: E402

st.set_page_config(page_title="Réseau", page_icon="🌍", layout="wide")

# Tous les aéroports qui ont au moins une liaison. properties(a) contient aussi les
# scores (pagerank, betweenness, community) si reseau/build.py gds les a calculés.
AEROPORTS = """
MATCH (a:Airport) WHERE EXISTS { (a)-[:CONNECTS]-() }
RETURN properties(a) AS a, COUNT { (a)-[:CONNECTS]->() } AS degree
"""
DESTINATIONS = """
MATCH (:Airport {iata: $iata})-[l:CONNECTS]->(b:Airport)
RETURN b.iata AS iata, b.name AS nom, b.city AS ville, b.country AS pays,
       b.lat AS lat, b.lon AS lon, l.distance_km AS distance_km
ORDER BY distance_km DESC
"""


@st.cache_data(ttl=600)
def charger_reseau():
    lignes = []
    for x in config.neo4j_query(AEROPORTS):
        a = x["a"]
        lignes.append({
            "iata": a["iata"], "nom": a["name"], "ville": a.get("city"), "pays": a["country"],
            "lat": a["lat"], "lon": a["lon"], "degree": x["degree"],
            "pagerank": a.get("pagerank"), "betweenness": a.get("betweenness"),
            "community": a.get("community"),
        })
    return sorted(lignes, key=lambda a: (-a["degree"], a["iata"]))


@st.cache_data(ttl=600)
def charger_destinations(iata):
    return config.neo4j_query(DESTINATIONS, iata=iata)


@st.cache_data(ttl=600)
def charger_aeroports():
    """Tous les aéroports de MongoDB, y compris ceux qui n'ont aucune liaison."""
    champs = {"_id": 0, "iata": 1, "name": 1, "city": 1, "country": 1}
    return {a["iata"]: f"{a['iata']} - {a['name']} ({a.get('city') or '?'}, {a['country']})"
            for a in config.get_mongo().airports.find({}, champs).sort("iata", 1)}


@st.cache_data(ttl=600)
def calculer_chemin(origine, destination):
    return chemins.plus_court_chemin(config.get_driver(), origine, destination)


@st.cache_data(ttl=600)
def croiser_retards(min_vols):
    return metriques.croiser(config.get_mongo(), min_vols)


@st.cache_data(ttl=600)
def grouper_retards(score, min_vols):
    return metriques.par_groupes(config.get_mongo(), score, min_vols)


# Sans ttl : le résultat ne change que si les bases sont rechargées, et le calcul est long.
@st.cache_data(show_spinner=False)
def simuler_fermeture(codes):
    return resilience.simuler(config.get_driver(), codes)


def nombre(valeur):
    return f"{valeur:,}".replace(",", " ")


def decimal(valeur, n=1):
    return f"{valeur:,.{n}f}".replace(",", " ").replace(".", ",")


def choisir_score(scores, key):
    return st.selectbox("Indicateur", scores, key=key, format_func=lambda c: carte.SCORES[c][0])


def onglet_carte(aeroports, scores, communautes):
    par_code = {a["iata"]: a for a in aeroports}
    f1, f2 = st.columns(2)
    with f1:
        score = choisir_score(scores, "score_carte")
    code = f2.selectbox("Montrer les liaisons au départ de", list(par_code), index=None,
                        placeholder="Choisis un aéroport",
                        format_func=lambda c: f"{c} - {par_code[c]['nom']} ({par_code[c]['ville']})")
    destinations = charger_destinations(code) if code else []

    st.caption(f"Plus le point est grand, plus le score est élevé. {carte.SCORES[score][2]}"
               + (" La couleur indique la communauté (Louvain)." if communautes else ""))
    st.plotly_chart(carte.reseau(aeroports, score, communautes, par_code.get(code), destinations), key="g_reseau")

    if code and destinations:
        st.subheader(f"{len(destinations)} destinations directes depuis {code}")
        st.dataframe(
            pd.DataFrame(destinations)[["iata", "nom", "ville", "pays", "distance_km"]].rename(columns={
                "iata": "Code", "nom": "Aéroport", "ville": "Ville", "pays": "Pays", "distance_km": "Distance"}),
            hide_index=True, column_config={"Distance": st.column_config.NumberColumn(format="%.0f km")})
    elif code:
        st.info("Aucune liaison au départ de cet aéroport dans les données.")


def onglet_hubs(aeroports, scores):
    f1, f2 = st.columns(2)
    with f1:
        score = choisir_score(scores, "score_hubs")
    limite = f2.slider("Nombre d'aéroports", 5, 30, 15)
    libelle, format_, explication = carte.SCORES[score]
    premiers = sorted(aeroports, key=lambda a: (-a[score], a["iata"]))[:limite]
    st.caption(explication)
    st.plotly_chart(charts.barres([f"{a['iata']} · {a['ville']}" for a in premiers],
                                  [a[score] for a in premiers], format_, titre_axe=libelle), key="g_hubs")


def onglet_chemin(aeroports):
    noms = {a["iata"]: f"{a['iata']} - {a['nom']} ({a['ville']}, {a['pays']})" for a in aeroports}
    codes = sorted(noms)
    f1, f2 = st.columns(2)
    depart = f1.selectbox("Départ", codes, format_func=noms.get, key="chemin_depart",
                          index=codes.index("TUN") if "TUN" in codes else 0)
    arrivee = f2.selectbox("Arrivée", codes, format_func=noms.get, key="chemin_arrivee",
                           index=codes.index("SYD") if "SYD" in codes else 1)
    st.caption("Dijkstra (Neo4j GDS) minimise les kilomètres, sans limiter le nombre de vols ni compter "
               "le temps d'escale. Pour un trajet qui tient compte des retards, voir la page Itinéraires.")
    if depart == arrivee:
        st.warning("Choisis deux aéroports différents.")
        return
    trajet = calculer_chemin(depart, arrivee)
    if trajet is None:
        st.info("Aucun trajet ne relie ces deux aéroports dans les données.")
        return

    a, b, c = st.columns(3)
    a.metric("Distance du trajet", f"{nombre(round(trajet['km']))} km")
    b.metric("À vol d'oiseau", f"{nombre(round(trajet['vol_oiseau_km']))} km")
    c.metric("Escales", len(trajet["escales"]) - 2)
    st.write("**Trajet :** " + " → ".join(e["iata"] for e in trajet["escales"]))
    st.plotly_chart(carte.itineraire(trajet["escales"]), key="g_chemin")

    villes = {e["iata"]: f"{e['iata']} · {e['city'] or e['name']}" for e in trajet["escales"]}
    st.dataframe(
        pd.DataFrame([{"Départ": villes[x["origine"]], "Arrivée": villes[x["destination"]], "Distance": x["km"]}
                      for x in trajet["troncons"]]),
        hide_index=True, column_config={"Distance": st.column_config.NumberColumn(format="%.0f km")})


def lire_correlation(r):
    """Phrase qui traduit le coefficient de Spearman."""
    if abs(r) < 0.2:
        return "pas de lien net"
    force = "faible" if abs(r) < 0.4 else "modéré" if abs(r) < 0.6 else "fort"
    return f"lien {force}, " + ("les deux augmentent ensemble" if r > 0 else "l'un baisse quand l'autre augmente")


def onglet_retards():
    db = config.get_mongo()
    if not db.graph_metrics.estimated_document_count():
        st.warning("Collection graph_metrics absente : lance `py reseau/build.py metrics`.")
        return
    if not db.stats_airport.estimated_document_count():
        st.warning("Statistiques de retard absentes : lance `py retards/build.py`.")
        return

    f1, f2, f3 = st.columns(3)
    with f1:
        score = choisir_score(list(metriques.SCORES), "score_retards")
    indicateur = f2.selectbox("Retards", metriques.INDICATEURS, key="ind_retards",
                              format_func=lambda c: charts.INDICATEURS[c][0])
    minimum = f3.select_slider("Vols au départ (minimum)", [100, 500, 1000, 5000, 10000], 1000, key="min_retards")
    libelle, format_, suffixe, facteur = charts.INDICATEURS[indicateur]

    lignes = [{**x, "y": x[indicateur] * facteur} for x in croiser_retards(minimum)]
    r = metriques.correlation(lignes, score, indicateur)
    a, b = st.columns(2)
    a.metric("Aéroports américains comparés", nombre(len(lignes)))
    if r is not None:
        b.metric("Corrélation de Spearman", decimal(r, 2))
        st.write(f"**Lecture :** {lire_correlation(r)}.")
    premiers = {x["_id"] for x in sorted(lignes, key=lambda x: -x[score])[:8]}
    st.plotly_chart(carte.nuage(lignes, score, libelle, format_, suffixe, premiers), key="g_retards")

    st.subheader("Du plus petit au plus grand score")
    groupes = grouper_retards(score, minimum)
    st.plotly_chart(charts.barres(
        [f"Groupe {i} · {g['aeroports']} aéroports" for i, g in enumerate(groupes, start=1)],
        [g[indicateur] * facteur for g in groupes], format_, suffixe, libelle), key="g_groupes")
    st.caption(
        "Les aéroports sont classés par score puis coupés en 4 groupes de même taille : le groupe 4 contient "
        "les plus grands hubs. États-Unis seulement, vols de 2019 à 2023. Un lien ne prouve pas une cause : "
        "un hub a aussi plus de trafic et une autre météo.")


def onglet_resilience(aeroports):
    par_code = {a["iata"]: a for a in aeroports}
    fermes = st.multiselect(
        "Aéroports à fermer", list(par_code), default=["ATL"] if "ATL" in par_code else [], max_selections=5,
        format_func=lambda c: f"{c} - {par_code[c]['nom']} ({par_code[c]['ville']})")
    st.caption("Simulation dans une copie en mémoire (Neo4j GDS) : rien n'est supprimé dans la base. "
               "Le calcul compare environ 10 millions de paires d'aéroports et dure de 30 secondes à une minute.")
    if st.button("Simuler la fermeture", type="primary", disabled=not fermes):
        with st.spinner("Calcul des plus courts chemins dans Neo4j..."):
            st.session_state["resilience"] = (sorted(fermes), simuler_fermeture(tuple(sorted(fermes))))
    if "resilience" not in st.session_state:
        return

    codes, r = st.session_state["resilience"]
    st.subheader("Fermeture de " + ", ".join(codes))
    a, b, c = st.columns(3)
    a.metric("Liaisons perdues", nombre(r["liaisons_perdues"]),
             f"-{decimal(100 * r['liaisons_perdues'] / r['liaisons_avant'])} %")
    b.metric("Aéroports coupés du réseau", nombre(len(r["isoles"])))
    c.metric("Réseau principal", f"{nombre(r['principal_apres'])} aéroports",
             nombre(r["principal_apres"] - r["principal_avant"]))
    st.caption("Réseau principal : les aéroports entre lesquels on peut toujours faire l'aller et le retour. "
               "Un aéroport coupé est resté ouvert, mais il en est sorti.")

    if r["isoles"]:
        st.plotly_chart(carte.coupes([par_code[x] for x in codes], [par_code[x["iata"]] for x in r["isoles"]]),
                        key="g_coupes")
        with st.expander("Liste des aéroports coupés"):
            st.dataframe(pd.DataFrame(r["isoles"]).rename(columns={
                "iata": "Code", "nom": "Aéroport", "ville": "Ville", "pays": "Pays"}), hide_index=True)

    st.subheader("Effet sur les plus courts chemins")
    noms = {"monde": "Monde", "pays": " et ".join(r["pays"])}
    st.dataframe(
        pd.DataFrame([{
            "Trajets": noms[m["perimetre"]],
            "Vols (avant)": m["vols_avant"], "Vols (après)": m["vols_apres"],
            "Distance (avant)": m["km_avant"], "Distance (après)": m["km_apres"],
            "Distance en plus": m["km_apres"] - m["km_avant"],
        } for m in r["moyennes"] if m["km_avant"] is not None]),
        hide_index=True, column_config={
            **{c: st.column_config.NumberColumn(format="%.3f") for c in ("Vols (avant)", "Vols (après)")},
            **{c: st.column_config.NumberColumn(format="%.1f km")
               for c in ("Distance (avant)", "Distance (après)", "Distance en plus")}})
    st.caption("Moyennes par trajet, sur les mêmes paires d'aéroports avant et après : celles qui restent reliées.")

    if r["reports"]:
        st.subheader("Aéroports qui prennent le relais")
        st.plotly_chart(charts.barres([f"{x['iata']} · {x['ville']}" for x in r["reports"]],
                                      [x["gain"] for x in r["reports"]], ",.0f",
                                      titre_axe="Betweenness gagnée"), key="g_reports")
        st.caption("Plus courts chemins (en nombre de vols) qui passent en plus par ces aéroports.")


def onglet_recherche():
    db = config.get_mongo()
    if "location_2dsphere" not in db.airports.index_information():
        st.warning("Index géographique absent : lance `py reseau/build.py geo`.")
        return
    noms = charger_aeroports()

    f1, f2 = st.columns(2)
    centre = f1.radio("Chercher autour", ["D'un aéroport", "D'un point"], horizontal=True)
    methode = f2.radio("Trouver", ["Dans un rayon", "Les plus proches"], horizontal=True)

    if centre == "D'un aéroport":
        g1, g2 = st.columns(2)
        exclure = g1.selectbox("Aéroport", list(noms), format_func=noms.get,
                               index=list(noms).index("TUN") if "TUN" in noms else 0)
        lat, lon = geo.position(db, exclure)
        nom_centre = exclure
    else:
        g0, g1, g2 = st.columns([1, 1, 2])
        lat = g0.number_input("Latitude", -90.0, 90.0, 36.8065, format="%.4f")
        lon = g1.number_input("Longitude", -180.0, 180.0, 10.1815, format="%.4f")
        exclure, nom_centre = None, "Point choisi"

    if methode == "Dans un rayon":
        rayon = g2.slider("Rayon (km)", 50, 2000, 300, step=50)
        trouves = geo.aeroports_dans_rayon(db, lat, lon, rayon, exclure)
    else:
        rayon = None
        n = g2.slider("Nombre d'aéroports", 1, 20, 5)
        trouves = geo.aeroports_les_plus_proches(db, lat, lon, n, exclure)

    if trouves:
        a, b = st.columns(2)
        a.metric("Aéroports trouvés", nombre(len(trouves)))
        b.metric("Le plus proche", f"{trouves[0]['iata']} à {trouves[0]['distance_km']:.1f} km".replace(".", ","))
    else:
        st.info("Aucun aéroport dans ce rayon. Augmente le rayon.")
    st.plotly_chart(carte.recherche(lat, lon, nom_centre, trouves, rayon), key="g_recherche")
    if trouves:
        st.dataframe(
            pd.DataFrame(trouves)[["iata", "name", "city", "country", "distance_km"]].rename(columns={
                "iata": "Code", "name": "Aéroport", "city": "Ville", "country": "Pays", "distance_km": "Distance"}),
            hide_index=True, column_config={"Distance": st.column_config.NumberColumn(format="%.1f km")})
    st.caption("Distances à vol d'oiseau, calculées par MongoDB avec l'index 2dsphere.")


st.title("Réseau aérien et géographie")
st.caption(
    "Réseau mondial : routes OpenFlights de 2014, complétées par les liaisons des vols américains "
    "de 2019 à 2023. Neo4j donne la structure du réseau, MongoDB fait les recherches géographiques."
)

aeroports, scores, communautes = [], [], False
try:
    aeroports = charger_reseau()
except Exception as erreur:
    st.error(f"Neo4j indisponible : {erreur}")
else:
    if not aeroports:
        st.warning("Liaisons absentes : lance `py setup/setup_all.py connects`.")

if aeroports:
    # On ne propose que les scores déjà calculés (le degré l'est toujours).
    scores = [s for s in carte.SCORES if all(a[s] is not None for a in aeroports)]
    communautes = all(a["community"] is not None for a in aeroports)
    a, b, c, d = st.columns(4)
    a.metric("Aéroports reliés", nombre(len(aeroports)))
    b.metric("Liaisons directes", nombre(sum(x["degree"] for x in aeroports)))
    c.metric("Pays et territoires", nombre(len({x["pays"] for x in aeroports})))
    if communautes:
        d.metric("Communautés", nombre(len({x["community"] for x in aeroports})))
    else:
        d.metric("Plus connecté", f"{aeroports[0]['iata']} ({aeroports[0]['degree']})")


def afficher(fonction, base, *arguments):
    """Affiche un onglet ; une panne reste limitée à cet onglet."""
    try:
        fonction(*arguments)
    except Exception as erreur:
        st.error(f"{base} indisponible ou requête impossible : {erreur}")


onglets = st.tabs(["Carte du réseau", "Hubs", "Plus court chemin", "Hubs et retards", "Résilience",
                   "Recherche géographique"])
contenus = [
    (onglet_carte, "Neo4j", aeroports, scores, communautes),
    (onglet_hubs, "Neo4j", aeroports, scores),
    (onglet_chemin, "Neo4j", aeroports),
    (onglet_retards, "MongoDB"),
    (onglet_resilience, "Neo4j", aeroports),
    (onglet_recherche, "MongoDB"),
]
for onglet, (fonction, base, *arguments) in zip(onglets, contenus):
    with onglet:
        if base == "Neo4j" and not aeroports:
            st.info("Cet onglet a besoin des données de Neo4j.")
        else:
            afficher(fonction, base, *arguments)
