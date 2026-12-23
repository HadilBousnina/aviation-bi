
from pathlib import Path
import os

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase


# ==================================================
# CONFIGURATION
# ==================================================

BASE = Path(__file__).resolve().parents[2]
DATA = BASE / "data" / "processed"

load_dotenv(BASE / ".env")

URI = os.getenv("NEO4J_URI")
USER = os.getenv("NEO4J_USER")
PASSWORD = os.getenv("NEO4J_PASSWORD")

BATCH_SIZE = 5000


# ==================================================
# UTILITAIRE
# ==================================================

def clean_records(df):
    """Convertit les valeurs pandas NaN en None."""
    df = df.astype(object).where(pd.notna(df), None)
    records = df.to_dict("records")

    for record in records:
        for key, value in record.items():
            if hasattr(value, "item"):
                record[key] = value.item()

    return records


# ==================================================
# IMPORTATION DES AEROPORTS
# ==================================================

def import_airports(session):
    print("\nImportation des aéroports...")

    df = pd.read_csv(DATA / "airports.csv")
    records = clean_records(df)

    query = """
    UNWIND $rows AS row
    MERGE (a:Airport {iata: row.iata})
    SET a += row
    """

    session.run(query, rows=records).consume()

    print(f"{len(records)} aéroports importés.")


# ==================================================
# IMPORTATION DES COMPAGNIES
# ==================================================

def import_airlines(session):
    print("\nImportation des compagnies...")

    df = pd.read_csv(DATA / "airlines.csv")
    records = clean_records(df)

    query = """
    UNWIND $rows AS row

    MERGE (a:Airline {airline_id: row.id})

    SET a.name = row.name,
        a.iata = row.iata,
        a.icao = row.icao,
        a.country = row.country,
        a.active = row.active
    """

    session.run(query, rows=records).consume()

    print(f"{len(records)} compagnies importées.")


# ==================================================
# IMPORTATION DES ROUTES
# ==================================================

def import_routes(session):
    print("\nImportation des routes...")

    df = pd.read_csv(DATA / "routes.csv")
    records = clean_records(df)

    query = """
    UNWIND $rows AS row

    MATCH (origin:Airport {iata: row.origin})
    MATCH (destination:Airport {iata: row.dest})

    MERGE (origin)-[r:ROUTE {
        airline: row.airline,
        destination: row.dest
    }]->(destination)

    SET r.airline_id = row.airline_id,
        r.stops = row.stops,
        r.distance_km = row.distance_km
    """

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i:i + BATCH_SIZE]

        session.run(query, rows=batch).consume()

    print(f"{len(records)} routes traitées.")


# ==================================================
# IMPORTATION DES VOLS
# ==================================================

def import_flights(session):
    print("\nImportation des 3 millions de vols...")

    csv_path = DATA / "flights.csv"
    offset = 0

    query = """
    UNWIND $rows AS row

    MERGE (f:Flight {flight_id: row.flight_id})
    SET f += row

    MERGE (c:Carrier {code: row.AIRLINE_CODE})
    SET c.name = row.AIRLINE

    WITH f, row, c

    MATCH (origin:Airport {iata: row.ORIGIN})
    MATCH (destination:Airport {iata: row.DEST})

    MERGE (f)-[:DEPARTS_FROM]->(origin)
    MERGE (f)-[:ARRIVES_AT]->(destination)
    MERGE (c)-[:OPERATES]->(f)
    """

    for chunk in pd.read_csv(
        csv_path,
        chunksize=BATCH_SIZE,
        low_memory=False
    ):

        chunk.insert(
            0,
            "flight_id",
            range(offset, offset + len(chunk))
        )

        records = clean_records(chunk)

        session.run(query, rows=records).consume()

        offset += len(chunk)

        print(f"{offset:,} vols traités.")

    print(f"{offset:,} vols importés.")


# ==================================================
# MAIN
# ==================================================

def main():

    if not all([URI, USER, PASSWORD]):
        raise ValueError(
            "Vérifie les variables Neo4j dans le fichier .env"
        )

    driver = GraphDatabase.driver(
        URI,
        auth=(USER, PASSWORD)
    )

    try:

        driver.verify_connectivity()

        with driver.session(database="neo4j") as session:

            # Contraintes
            session.run("""
            CREATE CONSTRAINT carrier_code IF NOT EXISTS
            FOR (c:Carrier)
            REQUIRE c.code IS UNIQUE
            """).consume()

            session.run("""
            CREATE CONSTRAINT flight_id IF NOT EXISTS
            FOR (f:Flight)
            REQUIRE f.flight_id IS UNIQUE
            """).consume()

            # Chargement des données
            import_airports(session)
            import_airlines(session)
            import_routes(session)
            import_flights(session)

        print("\nImportation Neo4j terminée avec succès !")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
