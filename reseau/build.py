"""Prépare les données du module Réseau (membre 3).

Depuis la racine du dépôt, après setup/setup_all.py :
  py reseau/build.py        toutes les étapes
  py reseau/build.py geo    champ location et index 2dsphere dans MongoDB
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402  (connexions partagées, app/config.py)
from reseau import geo  # noqa: E402


def etape_geo():
    db = config.get_mongo()
    print(f"  {geo.prepare(db):,} aéroports avec un champ location (attendu : 6,074)")

    print("\n  Aéroport le plus proche du centre de Tunis (36.8065, 10.1815) :")
    afficher(geo.aeroports_les_plus_proches(db, 36.8065, 10.1815))

    print("\n  Aéroports à moins de 50 km du centre de Paris (48.8566, 2.3522) :")
    afficher(geo.aeroports_dans_rayon(db, 48.8566, 2.3522, 50))


def afficher(aeroports):
    for a in aeroports:
        print(f"    {a['iata']}  {a['distance_km']:>7.1f} km  {a['name']} ({a['country']})")


ETAPES = {
    "geo": etape_geo,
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
