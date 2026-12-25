"""Vérifie les requêtes géographiques par un recalcul indépendant (formule de haversine).

Prérequis : MongoDB chargé et reseau/build.py exécuté.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402
from reseau import geo  # noqa: E402

RAYON_TERRE_KM = 6378.1  # valeur utilisée par MongoDB
POINTS = {
    "Tunis": (36.8065, 10.1815),
    "Paris": (48.8566, 2.3522),
    "New York": (40.7128, -74.0060),
    "Fidji, près du méridien 180": (-17.0, 179.9),
    "Pôle Nord": (90.0, 0.0),
}


@pytest.fixture(scope="session")
def db():
    return config.get_mongo()


@pytest.fixture(scope="session")
def aeroports():
    return pd.read_csv(BASE / "data/processed/airports.csv").set_index("iata")


def distances(aeroports, lat, lon):
    la1, lo1 = np.radians(lat), np.radians(lon)
    la2, lo2 = np.radians(aeroports["lat"]), np.radians(aeroports["lon"])
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * RAYON_TERRE_KM * np.arcsin(np.sqrt(h))


def test_location_et_index(db, aeroports):
    docs = {d["iata"]: d["location"] for d in db.airports.find()}
    assert set(docs) == set(aeroports.index)
    for a in aeroports.itertuples():
        assert docs[a.Index] == {"type": "Point", "coordinates": [a.lon, a.lat]}
    assert "location_2dsphere" in db.airports.index_information()


@pytest.mark.parametrize("point", POINTS.values(), ids=POINTS.keys())
@pytest.mark.parametrize("rayon", [50, 500, 3000])
def test_rayon(db, aeroports, point, rayon):
    ref = distances(aeroports, *point)
    trouves = geo.aeroports_dans_rayon(db, *point, rayon)
    assert {a["iata"] for a in trouves} == set(ref[ref <= rayon].index)
    for a in trouves:
        assert a["distance_km"] == pytest.approx(ref[a["iata"]], abs=0.06)
    km = [a["distance_km"] for a in trouves]
    assert km == sorted(km)


@pytest.mark.parametrize("point", POINTS.values(), ids=POINTS.keys())
def test_plus_proches(db, aeroports, point):
    ref = distances(aeroports, *point).nsmallest(5)
    trouves = geo.aeroports_les_plus_proches(db, *point, n=5)
    assert [a["iata"] for a in trouves] == list(ref.index)


def test_cas_connus(db):
    assert geo.aeroports_les_plus_proches(db, *POINTS["Tunis"])[0]["iata"] == "TUN"
    paris = {a["iata"] for a in geo.aeroports_dans_rayon(db, *POINTS["Paris"], 50)}
    assert {"CDG", "ORY", "LBG"} <= paris


def test_autour_d_un_aeroport(db):
    lat, lon = geo.position(db, "JFK")
    assert geo.aeroports_les_plus_proches(db, lat, lon)[0]["iata"] == "JFK"
    assert geo.aeroports_les_plus_proches(db, lat, lon, exclure="JFK")[0]["iata"] == "LGA"
    assert geo.position(db, "???") is None


def test_valeurs_invalides(db):
    with pytest.raises(ValueError):
        geo.aeroports_les_plus_proches(db, 100, 10)
    with pytest.raises(ValueError):
        geo.aeroports_dans_rayon(db, 36.8, 10.2, -5)
