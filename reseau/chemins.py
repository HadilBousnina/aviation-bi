"""Plus court chemin par distance avec Neo4j GDS (membre 3).

Dijkstra additionne distance_km le long des liaisons CONNECTS et garde le total le plus
petit. Le nombre de vols n'est pas limité, contrairement à app/routing.py (membre 4),
qui énumère les trajets de 3 vols au maximum et tient compte des retards.
"""
from contextlib import contextmanager
from uuid import uuid4

# $fermes : codes IATA à retirer du réseau (liste vide = réseau complet).
PROJETER = """
MATCH (a:Airport)-[l:CONNECTS]->(b:Airport)
WHERE NOT a.iata IN $fermes AND NOT b.iata IN $fermes
WITH gds.graph.project($nom, a, b, {relationshipProperties: {distance_km: l.distance_km}}) AS g
RETURN g.nodeCount AS aeroports, g.relationshipCount AS liaisons
"""

SUPPRIMER = "CALL gds.graph.drop($nom, false) YIELD graphName RETURN graphName"

# nodeIds : aéroports traversés ; costs : distance cumulée depuis le départ.
# Vol d'oiseau : formule de haversine avec 6 371 km de rayon, comme les distances du projet.
# point.distance() utilise 6 378 km et donnerait parfois plus que la distance du trajet.
DIJKSTRA = """
MATCH (a:Airport {iata: $origine}), (b:Airport {iata: $destination})
CALL gds.shortestPath.dijkstra.stream($nom, {
    sourceNode: a, targetNodes: b, relationshipWeightProperty: 'distance_km'})
YIELD totalCost, nodeIds, costs
RETURN totalCost AS km, costs AS cumul,
       2 * 6371 * asin(sqrt(haversin(radians(b.lat - a.lat))
           + cos(radians(a.lat)) * cos(radians(b.lat)) * haversin(radians(b.lon - a.lon)))) AS vol_oiseau_km,
       [n IN [id IN nodeIds | gds.util.asNode(id)] |
        n {.iata, .name, .city, .country, .lat, .lon}] AS escales
"""

RELIES = """
MATCH (a:Airport)-[:CONNECTS]-() WHERE a.iata IN $codes
RETURN collect(DISTINCT a.iata) AS codes
"""


@contextmanager
def projection(session, fermes=()):
    """Copie le réseau en mémoire le temps d'un calcul, puis libère la mémoire.

    S'utilise avec « with ». Le nom est unique, pour que deux visiteurs de la page
    ne se gênent pas. Donne le nom de la projection et sa taille.
    """
    nom = f"reseau_{uuid4().hex}"
    try:
        taille = session.run(PROJETER, nom=nom, fermes=list(fermes)).single()
        yield nom, taille
    finally:
        session.run(SUPPRIMER, nom=nom).consume()


def plus_court_chemin(driver, origine, destination):
    """Trajet le plus court en km, ou None si aucun trajet n'existe."""
    if origine == destination:
        raise ValueError("Le départ et l'arrivée sont identiques.")
    with driver.session(database="neo4j") as s:
        # GDS refuse un aéroport absent de la projection (sans aucune liaison).
        if len(s.run(RELIES, codes=[origine, destination]).single()["codes"]) < 2:
            return None
        with projection(s) as (nom, _):
            r = s.run(DIJKSTRA, nom=nom, origine=origine, destination=destination).single()
    if r is None:
        return None
    escales, cumul = r["escales"], r["cumul"]
    return {
        "km": r["km"],
        "vol_oiseau_km": r["vol_oiseau_km"],
        "escales": escales,
        "troncons": [
            {"origine": escales[i]["iata"], "destination": escales[i + 1]["iata"],
             "km": round(cumul[i + 1] - cumul[i], 1)}
            for i in range(len(escales) - 1)
        ],
    }
