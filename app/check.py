import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase
from pymongo import MongoClient

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def ligne(nom, valeur, attendu=None):
    note = ""
    if attendu is not None:
        note = "  OK" if valeur == attendu else f"  (attendu : {attendu:,})"
    print(f"  {nom:<24} {valeur:>12,}{note}")


# ==================================================
# MONGODB
# ==================================================
print("\n=== MongoDB ===")
client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
db = client[os.getenv("MONGO_DB", "aviation_bi")]

print("Collections :")
attendu_mongo = {
    "airports": 6074,
    "airlines": 6161,
    "routes": 66935,
    "flights": 3000000,
    "route_stats": 7785,
}
for nom, attendu in attendu_mongo.items():
    ligne(nom, db[nom].estimated_document_count(), attendu)

print("Index :")
for nom in ["airports", "routes", "flights", "route_stats"]:
    index = [k for k in db[nom].index_information() if k != "_id_"]
    print(f"  {nom:<24} {index if index else 'aucun'}")

# ==================================================
# NEO4J
# ==================================================
print("\n=== Neo4j ===")
driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")),
)
driver.verify_connectivity()

with driver.session(database="neo4j") as session:

    def compter(requete):
        return session.run(requete).single()["n"]

    print("Nœuds :")
    attendu_noeuds = {
        "Airport": 6074,
        "Airline": 6161,
        "Carrier": 18,
        "Flight": 3000000,
    }
    for label, attendu in attendu_noeuds.items():
        ligne(label, compter(f"MATCH (x:{label}) RETURN count(x) AS n"), attendu)

    print("Relations :")
    attendu_relations = {
        "ROUTE": 66935,
        "DEPARTS_FROM": 3000000,
        "ARRIVES_AT": 3000000,
        "OPERATES": 3000000,
    }
    for type_rel, attendu in attendu_relations.items():
        ligne(type_rel, compter(f"MATCH ()-[r:{type_rel}]->() RETURN count(r) AS n"), attendu)

    print("Étape 3 :")
    ligne("CONNECTS", compter("MATCH ()-[r:CONNECTS]->() RETURN count(r) AS n"))
    ligne("CONNECTS avec retard", compter("MATCH ()-[r:CONNECTS]->() WHERE r.avg_delay IS NOT NULL RETURN count(r) AS n"))

    print("Contraintes :")
    for c in session.run("SHOW CONSTRAINTS YIELD name, labelsOrTypes, properties").data():
        print(f"  {c['name']:<24} {c['labelsOrTypes']} {c['properties']}")

driver.close()
client.close()
print()