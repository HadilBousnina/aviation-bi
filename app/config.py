"""Connexions partagées aux deux bases : à réutiliser dans toutes les pages."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase
from pymongo import MongoClient

BASE = Path(__file__).resolve().parents[1]
load_dotenv(BASE / ".env")


@lru_cache(maxsize=1)
def get_mongo():
    client = MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017/"),
        serverSelectionTimeoutMS=5000,
    )
    return client[os.getenv("MONGO_DB", "aviation_bi")]


@lru_cache(maxsize=1)
def get_driver():
    return GraphDatabase.driver(
        os.getenv("NEO4J_URI"),
        auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")),
    )


def neo4j_query(cypher, **params):
    """Exécute une requête Cypher et renvoie une liste de dictionnaires."""
    with get_driver().session(database="neo4j") as session:
        return session.run(cypher, **params).data()