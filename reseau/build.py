"""Prépare les données du module Réseau (membre 3).

Depuis la racine du dépôt, après setup/setup_all.py :
  py reseau/build.py           toutes les étapes
  py reseau/build.py geo       champ location et index 2dsphere dans MongoDB
  py reseau/build.py gds       scores du réseau dans Neo4j (plugin Graph Data Science)
  py reseau/build.py metrics   copie des scores dans MongoDB (graph_metrics) et croisement avec les retards
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE / "app")]

import config  # noqa: E402  (connexions partagées, app/config.py)
from reseau import geo, graphe, metriques  # noqa: E402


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


def etape_gds():
    driver = config.get_driver()
    r = graphe.calculer(driver)
    print(f"  Projection : {r['aeroports']:,} aéroports, {r['liaisons']:,} liaisons (attendu : 3,272 et 40,151)")
    print(f"  Louvain    : {r['communautes']} communautés, modularité {r['modularite']:.3f}")
    if not r["pagerank_converge"]:
        print("  ATTENTION : PageRank n'a pas convergé, augmente maxIterations dans graphe.py.")

    for score, titre in [("degree", "Aéroports les plus connectés (degré)"),
                         ("pagerank", "Hubs (PageRank)"),
                         ("betweenness", "Aéroports de transit (Betweenness)")]:
        print(f"\n  {titre} :")
        for a in graphe.classement(driver, score, 5):
            print(f"    {a['iata']}  {a[score]:>12,.1f}  {a['name']} ({a['country']})")

    print("\n  Plus grandes communautés (Louvain) :")
    for c in graphe.communautes(driver)[:8]:
        print(f"    {c['community']}  {c['aeroports']:>4} aéroports  {', '.join(c['hubs'])}  ({', '.join(c['pays'])})")


def etape_metrics():
    db = config.get_mongo()
    print(f"  graph_metrics : {metriques.synchroniser(db, config.get_driver()):,} aéroports (attendu : 3,272)")

    lignes = metriques.croiser(db)
    if not lignes:
        print("  Croisement impossible : lance d'abord « py retards/build.py ».")
        return
    print(f"\n  Croisement avec les retards : {len(lignes)} aéroports américains (au moins 1 000 départs)")
    print("  Corrélation de Spearman (de -1 à 1) :")
    for score in metriques.SCORES:
        retard = metriques.correlation(lignes, score, "avg_dep_delay")
        ponctualite = metriques.correlation(lignes, score, "ontime_rate")
        print(f"    {score:<12} retard au départ {retard:+.2f}   ponctualité {ponctualite:+.2f}")

    print("\n  Du plus petit au plus grand degré :")
    for g in metriques.par_groupes(db, "degree"):
        print(f"    {g['aeroports']} aéroports   retard au départ {g['avg_dep_delay']:.1f} min"
              f"   ponctualité {100 * g['ontime_rate']:.1f} %")


ETAPES = {
    "geo": etape_geo,
    "gds": etape_gds,
    "metrics": etape_metrics,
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
    if {"gds", "metrics"} & set(demandees):
        config.get_driver().close()
