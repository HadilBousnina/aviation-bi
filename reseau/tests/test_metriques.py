"""Vérifie graph_metrics et le croisement avec les retards par un recalcul pandas.

Prérequis : retards/build.py et reseau/build.py exécutés.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402
from reseau import metriques  # noqa: E402

MIN_VOLS = 1000


@pytest.fixture(scope="session")
def db():
    return config.get_mongo()


@pytest.fixture(scope="session")
def reference(db):
    """Jointure refaite dans pandas : scores lus dans Neo4j, retards lus dans stats_airport."""
    scores = pd.DataFrame(config.neo4j_query(metriques.LIRE_SCORES)).set_index("_id")
    retards = pd.DataFrame([{"_id": d["_id"], **d["departures"]}
                            for d in db.stats_airport.find({"departures": {"$exists": True}})]).set_index("_id")
    df = scores.join(retards, how="inner")
    return df[df["flights"] >= MIN_VOLS]


def test_graph_metrics_identique_a_neo4j(db):
    attendu = {x["_id"]: x for x in config.neo4j_query(metriques.LIRE_SCORES)}
    assert len(attendu) == 3272
    assert {d["_id"]: d for d in db.graph_metrics.find()} == attendu


def test_croisement(db, reference):
    lignes = metriques.croiser(db, MIN_VOLS)
    assert {x["_id"] for x in lignes} == set(reference.index)
    for x in lignes:
        for champ in ("flights", *metriques.SCORES, *metriques.INDICATEURS):
            assert x[champ] == reference.loc[x["_id"], champ]


@pytest.mark.parametrize("score", metriques.SCORES)
def test_correlation(db, reference, score):
    lignes = metriques.croiser(db, MIN_VOLS)
    for indicateur in metriques.INDICATEURS:
        assert metriques.correlation(lignes, score, indicateur) == pytest.approx(
            reference[[score, indicateur]].corr(method="spearman").iloc[0, 1])


def test_correlation_cas_connus():
    lignes = [{"x": 1, "y": 10, "z": 9, "fixe": 5}, {"x": 2, "y": 20, "z": 4, "fixe": 5},
              {"x": 3, "y": 900, "z": 1, "fixe": 5}]
    assert metriques.correlation(lignes, "x", "y") == pytest.approx(1)
    assert metriques.correlation(lignes, "x", "z") == pytest.approx(-1)
    assert metriques.correlation(lignes, "x", "fixe") is None
    assert metriques.correlation(lignes[:2], "x", "y") is None


@pytest.mark.parametrize("score", metriques.SCORES)
def test_groupes(db, reference, score):
    groupes = metriques.par_groupes(db, score, MIN_VOLS)
    assert len(groupes) == 4
    assert sum(g["aeroports"] for g in groupes) == len(reference)
    tri = reference.sort_values(score)
    debut = 0
    for g in groupes:  # les groupes se suivent dans l'ordre du score
        morceau = tri.iloc[debut:debut + g["aeroports"]]
        for i in metriques.INDICATEURS:
            assert g[i] == pytest.approx(morceau[i].mean())
        debut += g["aeroports"]


def test_score_inconnu(db):
    with pytest.raises(ValueError):
        metriques.par_groupes(db, "inconnu")
