"""Page « Retards » (membre 2) : statistiques MongoDB et requêtes Cypher sur les retards."""
import sys

import pandas as pd
import streamlit as st

import config

if str(config.BASE) not in sys.path:
    sys.path.insert(0, str(config.BASE))

from retards import charts, graph  # noqa: E402

st.set_page_config(page_title="Retards", page_icon="⏱️", layout="wide")


@st.cache_data(ttl=600)
def lire(collection):
    return list(config.get_mongo()[collection].find())


@st.cache_data(ttl=600)
def cypher(requete, **params):
    return config.neo4j_query(requete, **params)


def nombre(valeur):
    return f"{valeur:,}".replace(",", " ")


def decimal(valeur, n=1):
    return f"{valeur:.{n}f}".replace(".", ",")


def choisir_indicateur(cles, key):
    return st.selectbox("Indicateur", cles, key=key, format_func=lambda c: charts.INDICATEURS[c][0])


def tableau(lignes, **colonnes):
    """Affiche des lignes de dictionnaires, taux convertis en pourcentage."""
    df = pd.DataFrame(lignes)
    taux = [c for c in df if c.startswith(("ponctualite", "annulation", "ecart"))]
    df[taux] = df[taux] * 100
    formats = {c: st.column_config.NumberColumn(format="%.1f %%") for c in taux}
    formats |= {c: st.column_config.NumberColumn(format="%.1f min") for c in df if c.startswith("retard")}
    st.dataframe(df.rename(columns=colonnes), hide_index=True,
                 column_config={colonnes.get(c, c): f for c, f in formats.items()})


st.title("Retards et annulations")

try:
    total = lire("stats_global")
    compagnies, aeroports = lire("stats_airline"), lire("stats_airport")
except Exception as erreur:
    st.error(f"MongoDB indisponible : {erreur}")
    st.stop()
if not total:
    st.warning("Statistiques absentes : lance `python retards/build.py`.")
    st.stop()
total = total[0]

st.caption(
    "Vols intérieurs américains, janvier 2019 à août 2023 (échantillon de 3 millions). "
    "Un vol est ponctuel s'il arrive avec moins de 15 minutes de retard ; un vol annulé ou "
    "dérouté compte comme non ponctuel. Un retard négatif est une avance."
)
a, b, c, d = st.columns(4)
a.metric("Vols", nombre(total["flights"]))
b.metric("Retard moyen à l'arrivée", f"{decimal(total['avg_arr_delay'])} min")
c.metric("Ponctualité", f"{decimal(100 * total['ontime_rate'])} %")
d.metric("Vols annulés", f"{decimal(100 * total['cancel_rate'])} %")

onglets = st.tabs(["Compagnies", "Aéroports", "Calendrier", "Causes", "Routes (Neo4j)"])

# ---------- Compagnies ----------
with onglets[0]:
    cle = choisir_indicateur(["avg_arr_delay", "avg_dep_delay", "ontime_rate", "cancel_rate"], "ind_cie")
    docs = sorted(compagnies, key=lambda x: x[cle], reverse=True)
    st.plotly_chart(charts.barres_indicateur(docs, [x["name"] for x in docs], cle), key="g_cie")
    with st.expander("Données"):
        tableau([{"compagnie": x["name"], "vols": x["flights"], "retard_arr": x["avg_arr_delay"],
                  "retard_dep": x["avg_dep_delay"], "ponctualite": x["ontime_rate"],
                  "annulation": x["cancel_rate"]} for x in docs],
                compagnie="Compagnie", vols="Vols", retard_arr="Retard arrivée",
                retard_dep="Retard départ", ponctualite="Ponctualité", annulation="Annulation")

# ---------- Aéroports ----------
with onglets[1]:
    f1, f2, f3 = st.columns(3)
    with f1:
        cle = choisir_indicateur(["avg_dep_delay", "ontime_rate", "cancel_rate"], "ind_apt")
    minimum = f2.select_slider("Vols au départ (minimum)", [100, 500, 1000, 5000, 10000, 50000], 10000)
    limite = f3.slider("Nombre d'aéroports", 5, 30, 15)
    # On montre les moins bons : ponctualité la plus basse, sinon valeur la plus haute.
    docs = sorted((x for x in aeroports if x.get("departures", {}).get("flights", 0) >= minimum),
                  key=lambda x: x["departures"][cle], reverse=cle != "ontime_rate")[:limite]
    st.caption("Vols au départ de chaque aéroport, du moins bon au meilleur.")
    st.plotly_chart(charts.barres_indicateur(
        [x["departures"] for x in docs], [f"{x['_id']} · {x['city']}" for x in docs], cle), key="g_apt")

# ---------- Calendrier ----------
with onglets[2]:
    cle = choisir_indicateur(["avg_arr_delay", "ontime_rate", "cancel_rate"], "ind_cal")
    st.subheader("Par mois")
    st.plotly_chart(charts.mois(lire("stats_month"), cle), key="g_mois")
    st.subheader("Par jour de la semaine")
    st.plotly_chart(charts.jours(lire("stats_weekday"), cle), key="g_jour")

# ---------- Causes ----------
with onglets[3]:
    g, h = st.columns(2)
    with g:
        st.subheader("Minutes de retard")
        causes = sorted(total["delay_causes"].items(), key=lambda x: -x[1])
        somme = sum(total["delay_causes"].values())
        st.plotly_chart(charts.barres([charts.NOMS_CAUSES[k] for k, _ in causes],
                                      [100 * v / somme for _, v in causes], suffixe=" %",
                                      titre_axe="Part des minutes de retard (%)"), key="g_causes")
        st.caption("Causes renseignées seulement pour les retards d'au moins 15 minutes.")
    with h:
        st.subheader("Vols annulés")
        motifs = sorted(total["cancel_causes"].items(), key=lambda x: -x[1])
        st.plotly_chart(charts.barres([charts.NOMS_CAUSES[k] for k, _ in motifs],
                                      [100 * v / total["cancelled"] for _, v in motifs], suffixe=" %",
                                      titre_axe="Part des annulations (%)"), key="g_annul")
        covid = sum(m["cancel_causes"]["security"] for m in lire("stats_month") if m["_id"].startswith("2020"))
        st.caption(f"{decimal(100 * covid / total['cancel_causes']['security'])} % des annulations "
                   "« Sécurité » datent de 2020, l'année du Covid.")
    st.subheader("Répartition par compagnie")
    st.plotly_chart(charts.causes_par_compagnie(sorted(compagnies, key=lambda x: x["name"])), key="g_cc")

# ---------- Routes (Neo4j) ----------
with onglets[4]:
    villes = {x["_id"]: x.get("city") or "" for x in aeroports}
    par_taille = [x["_id"] for x in sorted(
        aeroports, key=lambda x: -x.get("departures", {}).get("flights", 0))]

    def nom_aeroport(code):
        return f"{code} · {villes[code]}"

    try:
        st.subheader("Routes les plus retardées au départ d'un hub")
        f1, f2 = st.columns(2)
        hub = f1.selectbox("Hub", par_taille, format_func=nom_aeroport)
        minimum = f2.select_slider("Vols sur la route (minimum)", [10, 50, 100, 200, 500], 100)
        lignes = cypher(graph.ROUTES_RETARDEES, hub=hub, min_flights=minimum, limite=15)
        if lignes:
            st.plotly_chart(charts.barres(
                [f"{hub} → {x['dest']} · {x['ville']}" for x in lignes],
                [x["retard_moyen"] for x in lignes], suffixe=" min",
                titre_axe="Retard moyen à l'arrivée (min)"), key="g_hub")
        else:
            st.info("Aucune route avec assez de vols.")

        st.subheader("Compagnies les plus fiables sur une route")
        f1, f2 = st.columns(2)
        origine = f1.selectbox("Départ", par_taille, index=par_taille.index("LAX") if "LAX" in par_taille else 0,
                               format_func=nom_aeroport)
        autres = [x for x in par_taille if x != origine]
        arrivee = f2.selectbox("Arrivée", autres, index=autres.index("JFK") if "JFK" in autres else 0,
                               format_func=nom_aeroport)
        lignes = cypher(graph.COMPAGNIES_FIABLES, origin=origine, dest=arrivee, min_flights=30)
        if lignes:
            tableau(lignes, compagnie="Compagnie", code="Code", ponctualite="Ponctualité",
                    retard_moyen="Retard moyen", annulation="Annulation", vols="Vols")
        else:
            st.info("Aucune compagnie avec au moins 30 vols directs sur cette route.")

        st.subheader("Les 20 plus grands hubs")
        tableau(cypher(graph.HUBS, limite=20), iata="Code", ville="Ville", destinations="Destinations",
                vols="Vols au départ", retard_depart="Retard au départ", ponctualite="Ponctualité",
                annulation="Annulation")

        st.subheader("Routes où le choix de la compagnie compte le plus")
        st.caption("Au moins 200 vols par compagnie comparée. Les compagnies n'ont pas forcément volé "
                   "aux mêmes périodes, ce qui peut expliquer une partie de l'écart.")
        tableau(cypher(graph.ECART_COMPAGNIES, min_flights=200, limite=15),
                origine="Départ", dest="Arrivée", meilleure="Meilleure compagnie",
                ponctualite_max="Ponctualité (max)", moins_bonne="Moins bonne compagnie",
                ponctualite_min="Ponctualité (min)", ecart="Écart")
    except Exception as erreur:
        st.error(f"Requête Neo4j impossible : {erreur}")
