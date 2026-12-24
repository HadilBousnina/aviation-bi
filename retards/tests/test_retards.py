"""Vérifie les collections stats_* et l'injection Neo4j par un recalcul pandas indépendant.

Prérequis : bases chargées, retards/build.py exécuté, data/processed/flights.csv (Git LFS).
FLIGHTS_CSV permet d'indiquer un autre chemin pour ce fichier.
"""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402
from retards import graph  # noqa: E402
from retards.pipelines import CAUSES_RETARD, CODES_ANNULATION  # noqa: E402

CSV = Path(os.getenv("FLIGHTS_CSV", BASE / "data/processed/flights.csv"))
TAUX = ("ontime_rate", "cancel_rate")
RETARDS = ("avg_arr_delay", "avg_dep_delay")


@pytest.fixture(scope="session")
def vols():
    if not CSV.exists() or CSV.stat().st_size < 1_000_000:
        pytest.skip("flights.csv absent : git lfs pull")
    df = pd.read_csv(CSV, usecols=[
        "FL_DATE", "AIRLINE_CODE", "ORIGIN", "DEST", "DEP_DELAY", "ARR_DELAY", "CANCELLED",
        "CANCELLATION_CODE", *CAUSES_RETARD.values()], parse_dates=["FL_DATE"])
    df["PONCTUEL"] = df["ARR_DELAY"] < 15  # NaN < 15 est faux en pandas
    return df


@pytest.fixture(scope="session")
def db():
    return config.get_mongo()


def attendu(vols, cle):
    return vols.groupby(cle).agg(
        flights=("CANCELLED", "size"), cancelled=("CANCELLED", "sum"),
        avg_arr_delay=("ARR_DELAY", "mean"), avg_dep_delay=("DEP_DELAY", "mean"),
        ontime_rate=("PONCTUEL", "mean"), cancel_rate=("CANCELLED", "mean"))


def comparer(ref, docs):
    """docs : {clé: document}. Tolérance = arrondi au dernier chiffre stocké."""
    assert set(docs) == set(ref.index)
    for ligne in ref.itertuples():
        doc = docs[ligne.Index]
        assert (doc["flights"], doc["cancelled"]) == (ligne.flights, ligne.cancelled), ligne.Index
        for champs, tol in ((RETARDS, 0.00501), (TAUX, 0.0000501)):
            for champ in champs:
                valeur = getattr(ligne, champ)
                if pd.isna(valeur):
                    assert doc[champ] is None, (ligne.Index, champ)
                else:
                    assert doc[champ] == pytest.approx(valeur, abs=tol), (ligne.Index, champ)


@pytest.mark.parametrize("collection, cle", [
    ("stats_airline", lambda v: v["AIRLINE_CODE"]),
    ("stats_month", lambda v: v["FL_DATE"].dt.strftime("%Y-%m")),
    ("stats_weekday", lambda v: v["FL_DATE"].dt.day_of_week + 1),
    ("stats_global", lambda v: pd.Series("all", index=v.index)),
])
def test_regroupements_simples(db, vols, collection, cle):
    comparer(attendu(vols, cle(vols)), {d["_id"]: d for d in db[collection].find()})


@pytest.mark.parametrize("sens, colonne", [("departures", "ORIGIN"), ("arrivals", "DEST")])
def test_aeroports(db, vols, sens, colonne):
    comparer(attendu(vols, vols[colonne]),
             {d["_id"]: d[sens] for d in db.stats_airport.find({sens: {"$exists": True}})})


def test_routes_et_detail_par_compagnie(db, vols):
    docs = list(db.stats_route.find())
    comparer(attendu(vols, ["ORIGIN", "DEST"]), {(d["origin"], d["dest"]): d for d in docs})
    comparer(attendu(vols, ["ORIGIN", "DEST", "AIRLINE_CODE"]),
             {(d["origin"], d["dest"], c["code"]): c for d in docs for c in d["airlines"]})


def test_causes(db, vols):
    doc = db.stats_global.find_one()
    for nom, champ in CAUSES_RETARD.items():
        assert doc["delay_causes"][nom] == vols[champ].sum()
    for nom, code in CODES_ANNULATION.items():
        assert doc["cancel_causes"][nom] == (vols["CANCELLATION_CODE"] == code).sum()
    assert sum(doc["cancel_causes"].values()) == doc["cancelled"]


def test_neo4j_identique_a_mongodb(db):
    triplets = {(d["origin"], d["dest"], c["code"]): (c["flights"], c["avg_arr_delay"], c["ontime_rate"])
                for d in db.stats_route.find() for c in d["airlines"]}
    lignes = config.neo4j_query(
        "MATCH (o:Airport)-[s:DELAY_STATS]->(d:Airport) RETURN o.iata AS o, d.iata AS d, "
        "s.airline AS c, s.flights AS f, s.avg_delay AS r, s.ontime_rate AS p")
    assert len(lignes) == len(triplets)
    assert {(x["o"], x["d"], x["c"]): (x["f"], x["r"], x["p"]) for x in lignes} == triplets


def test_compagnies_fiables_lax_jfk():
    lignes = config.neo4j_query(graph.COMPAGNIES_FIABLES, origin="LAX", dest="JFK", min_flights=30)
    assert sum(x["vols"] for x in lignes) == 4403
    assert [x["ponctualite"] for x in lignes] == sorted((x["ponctualite"] for x in lignes), reverse=True)


def test_routes_retardees_respecte_le_minimum():
    lignes = config.neo4j_query(graph.ROUTES_RETARDEES, hub="ATL", min_flights=100, limite=15)
    assert len(lignes) == 15
    assert all(x["vols"] >= 100 for x in lignes)
    assert lignes[0]["retard_moyen"] == max(x["retard_moyen"] for x in lignes)
