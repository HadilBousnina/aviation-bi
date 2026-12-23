
from pathlib import Path
import pandas as pd
from pymongo import MongoClient

# Chemins
BASE = Path(__file__).resolve().parents[2]
DATA = BASE / "data" / "processed"

# Connexion MongoDB local
client = MongoClient("mongodb://localhost:27017/")

db = client["aviation_bi"]

# Fichiers à importer
collections = {
    "airports": "airports.csv",
    "airlines": "airlines.csv",
    "routes": "routes.csv",
    "flights": "flights.csv"
}

for collection_name, filename in collections.items():

    print(f"\nImportation : {collection_name}")

    df = pd.read_csv(DATA / filename)

    # Remplacer NaN par None pour MongoDB
    df = df.astype(object).where(pd.notna(df), None)

    records = df.to_dict("records")

    collection = db[collection_name]

    # Éviter les doublons lors d'une réimportation
    collection.drop()

    # Importation par lots
    batch_size = 10000

    for i in range(0, len(records), batch_size):
        collection.insert_many(records[i:i + batch_size])

    print(f"{len(records)} documents importés.")

print("\nImportation MongoDB terminée.")

client.close()
