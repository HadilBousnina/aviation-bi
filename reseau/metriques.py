"""Scores du réseau dans MongoDB et croisement avec les retards (membre 3).

Les scores sont calculés dans Neo4j (graphe.py). On les copie dans la collection
graph_metrics pour les joindre, dans MongoDB, aux statistiques de retard du membre 2
(stats_airport). Le croisement ne concerne que les aéroports américains : les vols
de 2019-2023 sont tous américains.
"""
import pandas as pd

SCORES = ("degree", "pagerank", "betweenness")
INDICATEURS = ("avg_dep_delay", "ontime_rate", "cancel_rate")

LIRE_SCORES = """
MATCH (a:Airport) WHERE a.pagerank IS NOT NULL AND a.community IS NOT NULL
RETURN a.iata AS _id, a.name AS name, a.city AS city, a.country AS country,
       a.degree AS degree, a.pagerank AS pagerank,
       a.betweenness AS betweenness, a.community AS community
ORDER BY _id
"""


def synchroniser(db, driver):
    """Neo4j -> MongoDB : un document par aéroport relié, _id = code IATA.

    Peut être relancé sans doublons ; à refaire après « build.py gds ».
    """
    with driver.session(database="neo4j") as s:
        docs = s.run(LIRE_SCORES).data()
    if not docs:
        raise SystemExit("Aucun score dans Neo4j : lance d'abord « py reseau/build.py gds ».")
    db.graph_metrics.drop()
    db.graph_metrics.insert_many(docs)
    db.graph_metrics.create_index([("pagerank", -1)])
    return len(docs)


def _jointure(min_vols):
    """graph_metrics + stats_airport, pour les aéroports ayant au moins min_vols départs."""
    return [
        {"$lookup": {"from": "stats_airport", "localField": "_id", "foreignField": "_id", "as": "s"}},
        {"$unwind": "$s"},  # retire les aéroports sans statistiques (hors États-Unis)
        {"$match": {"s.departures.flights": {"$gte": min_vols}}},
        {"$project": {
            "name": 1, "city": 1, **{s: 1 for s in SCORES},
            "flights": "$s.departures.flights",
            **{i: f"$s.departures.{i}" for i in INDICATEURS},
        }},
    ]


def croiser(db, min_vols=1000):
    """Un document par aéroport américain : ses scores et ses retards au départ."""
    return list(db.graph_metrics.aggregate(_jointure(min_vols) + [{"$sort": {"pagerank": -1, "_id": 1}}]))


def par_groupes(db, score, min_vols=1000, n=4):
    """Coupe les aéroports en n groupes de même taille selon le score, du plus petit au plus grand.

    Chaque moyenne donne le même poids à chaque aéroport du groupe.
    """
    if score not in SCORES:
        raise ValueError(f"Score inconnu : {score}")
    return list(db.graph_metrics.aggregate(_jointure(min_vols) + [
        {"$bucketAuto": {"groupBy": f"${score}", "buckets": n, "output": {
            "aeroports": {"$sum": 1},
            **{i: {"$avg": f"${i}"} for i in INDICATEURS},
        }}},
    ]))


def correlation(lignes, score, indicateur):
    """Corrélation de Spearman : compare les classements, pas les valeurs.

    1 = même classement, -1 = classement inverse, 0 = aucun lien. Elle résiste mieux que
    celle de Pearson aux quelques hubs dont le score est énorme. None si elle n'a pas de sens.
    """
    if len(lignes) < 3:
        return None
    # Corrélation de Pearson sur les rangs = corrélation de Spearman.
    rangs = pd.DataFrame(lignes)[[score, indicateur]].rank()
    r = rangs[score].corr(rangs[indicateur])
    return None if pd.isna(r) else float(r)
