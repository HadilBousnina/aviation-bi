import streamlit as st

import config

st.set_page_config(page_title="Aviation BI", page_icon="✈️", layout="wide")

st.title("Aviation BI : réseau aérien et retards de vols")
st.write(
    "Plateforme d'analyse du transport aérien. "
    "MongoDB stocke les vols et leurs statistiques, Neo4j stocke le réseau d'aéroports. "
    "Choisis une page dans le menu de gauche."
)

col_mongo, col_neo = st.columns(2)

# ---------- MongoDB ----------
with col_mongo:
    st.subheader("MongoDB")
    try:
        db = config.get_mongo()
        a, b = st.columns(2)
        a.metric("Vols", f"{db.flights.estimated_document_count():,}")
        b.metric("Paires avec statistiques", f"{db.route_stats.estimated_document_count():,}")
        c, d = st.columns(2)
        c.metric("Aéroports", f"{db.airports.estimated_document_count():,}")
        d.metric("Routes OpenFlights", f"{db.routes.estimated_document_count():,}")
        st.success("MongoDB connecté")
    except Exception as erreur:
        st.error(f"MongoDB indisponible : {erreur}")

# ---------- Neo4j ----------
def compter(requete):
    return config.neo4j_query(requete)[0]["n"]


with col_neo:
    st.subheader("Neo4j")
    try:
        a, b = st.columns(2)
        a.metric("Aéroports", f"{compter('MATCH (a:Airport) RETURN count(a) AS n'):,}")
        b.metric("Liaisons CONNECTS", f"{compter('MATCH ()-[l:CONNECTS]->() RETURN count(l) AS n'):,}")
        c, d = st.columns(2)
        c.metric(
            "Liaisons avec retard",
            f"{compter('MATCH ()-[l:CONNECTS]->() WHERE l.avg_delay IS NOT NULL RETURN count(l) AS n'):,}",
        )
        d.metric("Nœuds Flight", f"{compter('MATCH (f:Flight) RETURN count(f) AS n'):,}")
        st.success("Neo4j connecté")
    except Exception as erreur:
        st.error(f"Neo4j indisponible : {erreur}")