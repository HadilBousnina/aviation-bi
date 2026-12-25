"""Vérifie les scores du réseau par un recalcul indépendant avec numpy, sans GDS.

Prérequis : Neo4j chargé et reseau/build.py gds exécuté. Durée : environ une minute.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402
from reseau import graphe  # noqa: E402


@pytest.fixture(scope="session")
def scores():
    lignes = config.neo4j_query(
        "MATCH (a:Airport) WHERE a.degree IS NOT NULL "
        "RETURN a.iata AS iata, a.degree AS degree, a.pagerank AS pagerank, "
        "a.betweenness AS betweenness, a.community AS community ORDER BY iata")
    assert lignes, "Aucun score : lance d'abord « py reseau/build.py gds »."
    return {k: np.array([ligne[k] for ligne in lignes]) for k in lignes[0]}


@pytest.fixture(scope="session")
def matrice(scores):
    """M[i, j] = 1 s'il existe une liaison de l'aéroport i vers l'aéroport j."""
    rang = {iata: i for i, iata in enumerate(scores["iata"])}
    M = np.zeros((len(rang), len(rang)))
    for r in config.neo4j_query(
            "MATCH (a:Airport)-[:CONNECTS]->(b:Airport) RETURN a.iata AS a, b.iata AS b"):
        M[rang[r["a"]], rang[r["b"]]] = 1
    return M


def test_aeroports_sans_liaison_sans_score():
    r = config.neo4j_query(
        "MATCH (a:Airport) WHERE NOT (a)-[:CONNECTS]-() "
        "RETURN count(a) AS n, count(a.degree) + count(a.pagerank) "
        "+ count(a.betweenness) + count(a.community) AS scores")[0]
    assert r == {"n": 2802, "scores": 0}


def test_degree(scores, matrice):
    assert (scores["degree"] == matrice.sum(axis=1)).all()


def test_pagerank(scores, matrice):
    sortants = matrice.sum(axis=1)
    P = np.divide(matrice, sortants[:, None], out=np.zeros_like(matrice), where=sortants[:, None] > 0)
    pr = np.ones(len(P))
    for _ in range(300):
        pr = 0.15 + 0.85 * (pr @ P)
    np.testing.assert_allclose(scores["pagerank"], pr, rtol=1e-3)


def test_betweenness(scores, matrice):
    """Algorithme de Brandes, tous les départs à la fois (une ligne par départ)."""
    n = len(matrice)
    chemins = np.eye(n)              # nombre de plus courts chemins départ -> aéroport
    niveau = np.zeros((n, n), int)   # nombre de vols depuis le départ
    niveau[~np.eye(n, dtype=bool)] = -1
    front, k = np.eye(n), 0
    while front.any():
        k += 1
        front = np.where(niveau < 0, front @ matrice, 0)
        niveau[front > 0] = k
        chemins += front

    part = np.zeros((n, n))
    for k in range(niveau.max(), 0, -1):
        poids = np.divide(1 + part, chemins, out=np.zeros((n, n)), where=niveau == k)
        part += np.where(niveau == k - 1, chemins * (poids @ matrice.T), 0)
    np.fill_diagonal(part, 0)
    np.testing.assert_allclose(scores["betweenness"], part.sum(axis=0), rtol=1e-6, atol=1e-6)


def test_louvain(scores, matrice):
    com = scores["community"]
    tailles = np.bincount(com)[1:]
    assert (tailles > 0).all() and (np.diff(tailles) <= 0).all()  # 1 = la plus grande

    # Modularité : 0 pour des groupes au hasard, au-dessus de 0,3 pour de vraies communautés.
    A = np.maximum(matrice, matrice.T)
    deux_m = A.sum()
    G = np.eye(com.max() + 1)[com]
    modularite = (np.trace(G.T @ A @ G) - ((G.T @ A.sum(axis=1)) ** 2).sum() / deux_m) / deux_m
    assert modularite > 0.6


def test_cas_connus(scores):
    com = dict(zip(scores["iata"], scores["community"]))
    assert com["ATL"] == com["ORD"] == com["DFW"]
    assert com["CDG"] == com["FRA"]
    assert len({com["ATL"], com["CDG"], com["PEK"], com["GRU"], com["SYD"]}) == 5


def test_classement():
    top = graphe.classement(config.get_driver(), "degree", 10)
    assert len(top) == 10
    assert [a["degree"] for a in top] == sorted((a["degree"] for a in top), reverse=True)
    with pytest.raises(ValueError):
        graphe.classement(config.get_driver(), "inconnu")
