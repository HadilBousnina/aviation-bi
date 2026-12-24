"""Calcule les statistiques de retard et les injecte dans Neo4j.

Depuis la racine du dépôt, après setup/setup_all.py :
  python retards/build.py          les deux étapes
  python retards/build.py mongo    seulement les collections stats_* de MongoDB
  python retards/build.py neo4j    seulement l'injection dans Neo4j
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402  (connexions partagées, app/config.py)
from retards import graph, pipelines  # noqa: E402

ETAPES = {
    "mongo": lambda: pipelines.build_all(config.get_mongo()),
    "neo4j": lambda: graph.inject(config.get_mongo(), config.get_driver()),
}

if __name__ == "__main__":
    demandees = sys.argv[1:] or list(ETAPES)
    inconnues = [e for e in demandees if e not in ETAPES]
    if inconnues:
        raise SystemExit(f"Étape inconnue : {inconnues}. Choix : {list(ETAPES)}")
    for etape in ETAPES:
        if etape in demandees:
            print(f"\nÉtape {etape}")
            ETAPES[etape]()
    if "neo4j" in demandees:
        config.get_driver().close()
