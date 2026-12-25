"""Vérifie les plus courts chemins et la simulation de résilience par un recalcul numpy, sans GDS.

Prérequis : Neo4j chargé (CONNECTS). Durée : environ une minute.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402
from reseau import chemins, resilience  # noqa: E402

FERME = "ATL"


class Reseau:
    """Le réseau sous forme de tableaux : une ligne par liaison."""

    def __init__(self, liaisons):
        self.codes = sorted({x["a"] for x in liaisons} | {x["b"] for x in liaisons})
        self.rang = {c: i for i, c in enumerate(self.codes)}
        liaisons = sorted(liaisons, key=lambda x: self.rang[x["b"]])  # groupées par arrivée
        self.a = np.array([self.rang[x["a"]] for x in liaisons])
        self.b = np.array([self.rang[x["b"]] for x in liaisons])
        self.km = np.array([x["km"] for x in liaisons])
        self.arrivees, self.debuts = np.unique(self.b, return_index=True)

    def distances(self, departs, poids=None):
        """Bellman-Ford : distance de chaque départ (ligne) à chaque aéroport (colonne)."""
        poids = self.km if poids is None else poids
        d = np.full((len(departs), len(self.codes)), np.inf)
        d[np.arange(len(departs)), [self.rang[c] for c in departs]] = 0
        while True:
            mieux = d.copy()
            candidats = np.minimum.reduceat(d[:, self.a] + poids, self.debuts, axis=1)
            mieux[:, self.arrivees] = np.minimum(d[:, self.arrivees], candidats)
            if (mieux == d).all():
                return d
            d = mieux

    def principal(self, depuis):
        """Aéroports que l'on peut rejoindre depuis un hub ET d'où l'on peut y revenir."""
        def atteints(a, b):
            vus = np.zeros(len(self.codes), bool)
            vus[self.rang[depuis]] = True
            while True:
                n = vus.sum()
                vus[b[vus[a]]] = True
                if vus.sum() == n:
                    return vus
        ok = atteints(self.a, self.b) & atteints(self.b, self.a)
        return {c for c, x in zip(self.codes, ok) if x}


@pytest.fixture(scope="session")
def liaisons():
    return config.neo4j_query(
        "MATCH (a:Airport)-[l:CONNECTS]->(b:Airport) "
        "RETURN a.iata AS a, b.iata AS b, l.distance_km AS km")


@pytest.fixture(scope="session")
def avant(liaisons):
    return Reseau(liaisons)


@pytest.fixture(scope="session")
def apres(liaisons):
    return Reseau([x for x in liaisons if FERME not in (x["a"], x["b"])])


@pytest.fixture(scope="session")
def simulation():
    return resilience.simuler(config.get_driver(), [FERME])


# ---------- Plus court chemin ----------

def test_distances(avant, liaisons):
    """200 trajets tirés au hasard : même distance, et chaque tronçon est une vraie liaison."""
    km = {(x["a"], x["b"]): x["km"] for x in liaisons}
    hasard = np.random.default_rng(0)
    departs = list(hasard.choice(avant.codes, 20, replace=False))
    ref = avant.distances(departs)
    for i, depart in enumerate(departs):
        for arrivee in hasard.choice(avant.codes, 10, replace=False):
            if arrivee == depart:
                continue
            trajet = chemins.plus_court_chemin(config.get_driver(), depart, arrivee)
            attendu = ref[i, avant.rang[arrivee]]
            if trajet is None:
                assert np.isinf(attendu), (depart, arrivee)
                continue
            assert trajet["km"] == pytest.approx(attendu, abs=0.1)
            assert trajet["vol_oiseau_km"] <= trajet["km"] + 0.1 * len(trajet["troncons"])
            codes = [e["iata"] for e in trajet["escales"]]
            assert (codes[0], codes[-1]) == (depart, arrivee)
            assert [x["km"] for x in trajet["troncons"]] == pytest.approx(
                [km[p] for p in zip(codes, codes[1:])], abs=0.06)


def test_chemins_cas_connus():
    d = config.get_driver()
    direct = chemins.plus_court_chemin(d, "LAX", "JFK")
    assert [e["iata"] for e in direct["escales"]] == ["LAX", "JFK"]
    assert direct["km"] == pytest.approx(3974, abs=10)
    assert len(chemins.plus_court_chemin(d, "TUN", "LAX")["escales"]) > 2  # pas de vol direct

    sans_liaison = config.neo4j_query(
        "MATCH (a:Airport) WHERE NOT (a)-[:CONNECTS]-() RETURN a.iata AS iata LIMIT 1")[0]["iata"]
    assert chemins.plus_court_chemin(d, "TUN", sans_liaison) is None
    with pytest.raises(ValueError):
        chemins.plus_court_chemin(d, "TUN", "TUN")


# ---------- Résilience ----------

def test_aeroports_coupes(simulation, avant, apres):
    p_avant, p_apres = avant.principal("ORD"), apres.principal("ORD")
    assert (simulation["principal_avant"], simulation["principal_apres"]) == (len(p_avant), len(p_apres))
    assert {a["iata"] for a in simulation["isoles"]} == p_avant - p_apres - {FERME}
    assert simulation["liaisons_perdues"] == len(avant.a) - len(apres.a)


def test_moyennes_pays(simulation, avant, apres):
    """Trajets entre aéroports américains du réseau principal, en km et en nombre de vols."""
    pays = {x["iata"] for x in config.neo4j_query(
        "MATCH (a:Airport {country: 'United States'}) RETURN a.iata AS iata")}
    codes = sorted(apres.principal("ORD") & pays)
    ligne = next(m for m in simulation["moyennes"] if m["perimetre"] == "pays")
    paires = len(codes) * (len(codes) - 1)
    for reseau, moment in ((avant, "avant"), (apres, "apres")):
        colonnes = [reseau.rang[c] for c in codes]
        for mesure, poids in (("km", None), ("vols", np.ones(len(reseau.km)))):
            total = reseau.distances(codes, poids)[:, colonnes].sum()  # la diagonale vaut 0
            assert ligne[f"{mesure}_{moment}"] == pytest.approx(total / paires, rel=1e-6)


def test_simulation_coherente(simulation):
    n = simulation["principal_apres"]
    assert simulation["paires"] == n * (n - 1)
    for m in simulation["moyennes"]:  # fermer un aéroport ne raccourcit jamais un trajet
        assert m["km_apres"] >= m["km_avant"] and m["vols_apres"] >= m["vols_avant"]
    assert FERME not in {x["iata"] for x in simulation["reports"]}
    assert config.neo4j_query("MATCH (a:Airport {iata: $c})-[l:CONNECTS]->() RETURN count(l) AS n",
                              c=FERME)[0]["n"] > 200  # la base n'a pas changé


def test_simulation_invalide():
    for codes in ([], ["???"]):
        with pytest.raises(ValueError):
            resilience.simuler(config.get_driver(), codes)
