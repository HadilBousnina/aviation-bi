"""
setup_all.py : met en place les deux bases du projet Aviation BI.

Ce script fait la même chose que les fichiers du dossier setup/commands/ :
  mongo     MongoDB : chargement des 4 fichiers + index
  stats     MongoDB : calcul de la collection route_stats (retards par route)
  neo4j     Neo4j   : contraintes + aéroports, compagnies, routes, vols
  connects  Neo4j   : liaisons CONNECTS (réseau mondial + retards américains)

Usage (depuis la racine du dépôt) :
  py setup/setup_all.py            -> les 4 étapes dans l'ordre
  py setup/setup_all.py mongo      -> une seule étape
  py setup/setup_all.py stats connects  -> plusieurs étapes

Prérequis : fichier .env (voir setup/.env.example) et data/processed/flights.csv
téléchargé avec Git LFS (git lfs install, puis git lfs pull).
"""
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase
from pymongo import MongoClient

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data" / "processed"
load_dotenv(BASE / ".env")

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB = os.getenv("MONGO_DB", "aviation_bi")
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USER = os.getenv("NEO4J_USER")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

MONGO_BATCH = 10000
NEO4J_BATCH = 5000
NB_VOLS = 3_000_000


def to_records(df):
    """Morceau de DataFrame -> liste de dictionnaires.
    Les valeurs vides (NaN) deviennent None, les types numpy deviennent des types Python."""
    df = df.astype(object).where(pd.notna(df), None)
    records = df.to_dict("records")
    for record in records:
        for key, value in record.items():
            if hasattr(value, "item"):
                record[key] = value.item()
    return records


# ==================================================
# ÉTAPE 1 : MONGODB, CHARGEMENT ET INDEX
# ==================================================

INDEX_MONGO = {
    "airports": [([("iata", 1)], {"unique": True})],
    "routes": [([("origin", 1), ("dest", 1)], {})],
    "flights": [
        ([("ORIGIN", 1), ("DEST", 1)], {}),
        ([("AIRLINE_CODE", 1)], {}),
        ([("FL_DATE", 1)], {}),
    ],
}


def load_mongo():
    client = MongoClient(MONGO_URI)
    db = client[MONGO_DB]

    for name in ["airports", "airlines", "routes", "flights"]:
        print(f"\nMongoDB : chargement de {name}")
        df = pd.read_csv(DATA / f"{name}.csv", low_memory=False)

        db[name].drop()  # permet de relancer sans doublons

        for i in range(0, len(df), MONGO_BATCH):
            db[name].insert_many(to_records(df.iloc[i:i + MONGO_BATCH]))
            if (i // MONGO_BATCH) % 50 == 0:
                print(f"  {min(i + MONGO_BATCH, len(df)):,} / {len(df):,}")

        print(f"  {len(df):,} documents importés.")

    print("\nMongoDB : création des index (environ 1 minute par index sur les vols)")
    for name, liste in INDEX_MONGO.items():
        for keys, options in liste:
            db[name].create_index(keys, **options)

    client.close()
    print("\nMongoDB : chargement terminé.")


# ==================================================
# ÉTAPE 2 : MONGODB, STATISTIQUES PAR ROUTE
# ==================================================

ROUTE_STATS_PIPELINE = [
    {"$group": {
        "_id": {"origin": "$ORIGIN", "dest": "$DEST"},
        "flights": {"$sum": 1},
        "avg_arr_delay": {"$avg": "$ARR_DELAY"},
        "avg_dep_delay": {"$avg": "$DEP_DELAY"},
        "cancel_rate": {"$avg": "$CANCELLED"},
    }},
    {"$project": {
        "_id": 0,
        "origin": "$_id.origin",
        "dest": "$_id.dest",
        "flights": 1,
        "avg_arr_delay": {"$round": ["$avg_arr_delay", 2]},
        "avg_dep_delay": {"$round": ["$avg_dep_delay", 2]},
        "cancel_rate": {"$round": ["$cancel_rate", 4]},
    }},
    {"$out": "route_stats"},
]


def build_route_stats():
    client = MongoClient(MONGO_URI)
    db = client[MONGO_DB]

    print("\nMongoDB : calcul de route_stats (1 à 2 minutes)")
    list(db.flights.aggregate(ROUTE_STATS_PIPELINE, allowDiskUse=True))
    db.route_stats.create_index([("origin", 1), ("dest", 1)])

    print(f"  {db.route_stats.count_documents({}):,} paires origine-destination (attendu : 7 785)")
    client.close()


# ==================================================
# ÉTAPE 3 : NEO4J, CHARGEMENT
# ==================================================

CONTRAINTES = [
    "CREATE CONSTRAINT airport_iata IF NOT EXISTS FOR (a:Airport) REQUIRE a.iata IS UNIQUE",
    "CREATE CONSTRAINT airline_id IF NOT EXISTS FOR (a:Airline) REQUIRE a.airline_id IS UNIQUE",
    "CREATE CONSTRAINT carrier_code IF NOT EXISTS FOR (c:Carrier) REQUIRE c.code IS UNIQUE",
    "CREATE CONSTRAINT flight_id IF NOT EXISTS FOR (f:Flight) REQUIRE f.flight_id IS UNIQUE",
]

QUERY_AIRPORTS = """
UNWIND $rows AS row
MERGE (a:Airport {iata: row.iata})
SET a += row
"""

QUERY_AIRLINES = """
UNWIND $rows AS row
MERGE (a:Airline {airline_id: row.id})
SET a.name = row.name,
    a.iata = row.iata,
    a.icao = row.icao,
    a.country = row.country,
    a.active = row.active
"""

QUERY_ROUTES = """
UNWIND $rows AS row
MATCH (origin:Airport {iata: row.origin})
MATCH (destination:Airport {iata: row.dest})
MERGE (origin)-[r:ROUTE {airline: row.airline, destination: row.dest}]->(destination)
SET r.airline_id = row.airline_id,
    r.stops = row.stops,
    r.distance_km = row.distance_km
"""

QUERY_FLIGHTS = """
UNWIND $rows AS row
MATCH (o:Airport {iata: row.ORIGIN})
MATCH (d:Airport {iata: row.DEST})
MERGE (c:Carrier {code: row.AIRLINE_CODE})
  ON CREATE SET c.name = row.AIRLINE
CREATE (f:Flight {flight_id: row.flight_id})
SET f += row
CREATE (f)-[:DEPARTS_FROM]->(o)
CREATE (f)-[:ARRIVES_AT]->(d)
CREATE (c)-[:OPERATES]->(f)
"""


def get_driver():
    if not all([NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD]):
        raise SystemExit("Vérifie NEO4J_URI, NEO4J_USER et NEO4J_PASSWORD dans le fichier .env")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    driver.verify_connectivity()
    return driver


def run_in_batches(session, query, df, label):
    for i in range(0, len(df), NEO4J_BATCH):
        records = to_records(df.iloc[i:i + NEO4J_BATCH])
        session.run(query, rows=records).consume()
        done = min(i + NEO4J_BATCH, len(df))
        if (i // NEO4J_BATCH) % 20 == 0 or done == len(df):
            print(f"  {label} : {done:,} / {len(df):,}")


def load_neo4j():
    driver = get_driver()

    with driver.session(database="neo4j") as session:
        print("\nNeo4j : contraintes")
        for query in CONTRAINTES:
            session.run(query).consume()

        print("\nNeo4j : aéroports")
        run_in_batches(session, QUERY_AIRPORTS, pd.read_csv(DATA / "airports.csv"), "aéroports")

        print("\nNeo4j : compagnies")
        run_in_batches(session, QUERY_AIRLINES, pd.read_csv(DATA / "airlines.csv"), "compagnies")

        print("\nNeo4j : routes")
        run_in_batches(session, QUERY_ROUTES, pd.read_csv(DATA / "routes.csv"), "routes")

        deja = session.run("MATCH (f:Flight) RETURN count(f) AS n").single()["n"]
        if deja == NB_VOLS:
            print("\nNeo4j : les vols sont déjà chargés, on passe.")
        elif deja > 0:
            raise SystemExit(
                f"Neo4j contient {deja:,} vols au lieu de {NB_VOLS:,} (chargement interrompu ?). "
                "Supprime les vols avant de relancer : "
                "MATCH (f:Flight) CALL { WITH f DETACH DELETE f } IN TRANSACTIONS OF 10000 ROWS"
            )
        else:
            print("\nNeo4j : vols (étape longue, laisse tourner)")
            flights = pd.read_csv(DATA / "flights.csv", low_memory=False)
            flights.insert(0, "flight_id", range(len(flights)))
            run_in_batches(session, QUERY_FLIGHTS, flights, "vols")

    driver.close()
    print("\nNeo4j : chargement terminé.")


# ==================================================
# ÉTAPE 4 : NEO4J, LIAISONS CONNECTS
# ==================================================

# Une liaison par paire d'aéroports pour tout le réseau OpenFlights
QUERY_CONNECTS_ROUTES = """
MATCH (a:Airport)-[r:ROUTE]->(b:Airport)
WITH a, b, min(r.distance_km) AS d, count(r) AS airlines
MERGE (a)-[l:CONNECTS]->(b)
SET l.distance_km = d, l.airlines = airlines
"""

# Retards et liaisons américaines issus des vols (route_stats de MongoDB)
QUERY_CONNECTS_STATS = """
UNWIND $rows AS row
MATCH (a:Airport {iata: row.origin})
MATCH (b:Airport {iata: row.dest})
MERGE (a)-[l:CONNECTS]->(b)
  ON CREATE SET l.distance_km = round(point.distance(
      point({latitude: a.lat, longitude: a.lon}),
      point({latitude: b.lat, longitude: b.lon})) / 1000, 1)
SET l.avg_delay = row.avg_arr_delay,
    l.avg_dep_delay = row.avg_dep_delay,
    l.cancel_rate = row.cancel_rate,
    l.flights = row.flights
"""


def build_connects():
    mongo = MongoClient(MONGO_URI)
    stats = list(mongo[MONGO_DB].route_stats.find({}, {"_id": 0}))
    mongo.close()
    if not stats:
        raise SystemExit("route_stats est vide : lance d'abord l'étape « stats ».")

    driver = get_driver()
    with driver.session(database="neo4j") as session:
        print("\nNeo4j : liaisons CONNECTS depuis les routes OpenFlights")
        session.run(QUERY_CONNECTS_ROUTES).consume()

        print("Neo4j : retards et liaisons américaines depuis route_stats")
        session.run(QUERY_CONNECTS_STATS, rows=stats).consume()

        res = session.run(
            "MATCH ()-[l:CONNECTS]->() "
            "RETURN count(l) AS liaisons, count(l.avg_delay) AS avec_retard"
        ).single()
        print(f"  liaisons : {res['liaisons']:,} | avec retard : {res['avec_retard']:,}")

    driver.close()


# ==================================================
# MAIN
# ==================================================

ETAPES = {
    "mongo": load_mongo,
    "stats": build_route_stats,
    "neo4j": load_neo4j,
    "connects": build_connects,
}

if __name__ == "__main__":
    demandees = sys.argv[1:] or list(ETAPES)
    inconnues = [e for e in demandees if e not in ETAPES]
    if inconnues:
        raise SystemExit(f"Étape inconnue : {inconnues}. Choix : {list(ETAPES)}")

    for etape in ETAPES:  # toujours dans le bon ordre
        if etape in demandees:
            ETAPES[etape]()

    print("\nTerminé. Vérifie avec : py app/check.py")
