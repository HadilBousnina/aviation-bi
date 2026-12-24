"""Neo4j : injection des statistiques de retard et requêtes Cypher (membre 2).

Le graphe existant n'est pas modifié dans sa structure : on ajoute des propriétés
sur Airport, ROUTE et CONNECTS, et un seul nouveau type de relation, DELAY_STATS,
(Airport)-[:DELAY_STATS {airline, ...}]->(Airport), une par triplet
origine / destination / compagnie. Elle est nécessaire car les ROUTE d'OpenFlights
(2014) ne couvrent qu'une partie des vols de 2019-2023.
"""

LOT = 5000

SET_AIRPORTS = """
UNWIND $rows AS row
MATCH (a:Airport {iata: row.iata})
SET a.departures = row.departures, a.arrivals = row.arrivals,
    a.avg_dep_delay = row.avg_dep_delay, a.avg_arr_delay = row.avg_arr_delay,
    a.ontime_rate = row.ontime_rate, a.cancel_rate = row.cancel_rate
RETURN count(a) AS n
"""

# avg_delay, avg_dep_delay, cancel_rate et flights sont déjà posés par setup_all.py.
SET_CONNECTS = """
UNWIND $rows AS row
MATCH (:Airport {iata: row.origin})-[l:CONNECTS]->(:Airport {iata: row.dest})
SET l.ontime_rate = row.ontime_rate
RETURN count(l) AS n
"""

MERGE_DELAY_STATS = """
UNWIND $rows AS row
MATCH (o:Airport {iata: row.origin})
MATCH (d:Airport {iata: row.dest})
MERGE (o)-[s:DELAY_STATS {airline: row.airline}]->(d)
SET s.airline_name = row.airline_name, s.flights = row.flights,
    s.avg_delay = row.avg_arr_delay, s.avg_dep_delay = row.avg_dep_delay,
    s.ontime_rate = row.ontime_rate, s.cancel_rate = row.cancel_rate
RETURN count(s) AS n
"""

SET_ROUTES = """
MATCH (o:Airport)-[s:DELAY_STATS]->(d:Airport)
MATCH (o)-[r:ROUTE {airline: s.airline}]->(d)
SET r.avg_delay = s.avg_delay, r.flights = s.flights,
    r.ontime_rate = s.ontime_rate, r.cancel_rate = s.cancel_rate
RETURN count(r) AS n
"""


def _lots(session, requete, rows):
    return sum(session.run(requete, rows=rows[i:i + LOT]).single()["n"]
               for i in range(0, len(rows), LOT))


def inject(db, driver, log=print):
    """MongoDB -> Neo4j. Peut être relancé sans créer de doublons."""
    airports = []
    for a in db.stats_airport.find():
        dep, arr = a.get("departures", {}), a.get("arrivals", {})
        airports.append({
            "iata": a["_id"],
            "departures": dep.get("flights", 0), "arrivals": arr.get("flights", 0),
            "avg_dep_delay": dep.get("avg_dep_delay"), "avg_arr_delay": arr.get("avg_arr_delay"),
            "ontime_rate": dep.get("ontime_rate"), "cancel_rate": dep.get("cancel_rate"),
        })
    paires = list(db.stats_route.find({}, {"_id": 0}))
    if not airports or not paires:
        raise SystemExit("Collections stats_* vides : lance d'abord l'étape « mongo ».")
    triplets = [
        {"origin": p["origin"], "dest": p["dest"], "airline": c["code"], "airline_name": c["name"],
         **{k: c[k] for k in ("flights", "avg_arr_delay", "avg_dep_delay", "ontime_rate", "cancel_rate")}}
        for p in paires for c in p["airlines"]
    ]
    pour_connects = [{k: p[k] for k in ("origin", "dest", "ontime_rate")} for p in paires]

    with driver.session(database="neo4j") as s:
        resultat = {
            "airports": (_lots(s, SET_AIRPORTS, airports), len(airports)),
            "connects": (_lots(s, SET_CONNECTS, pour_connects), len(paires)),
            "delay_stats": (_lots(s, MERGE_DELAY_STATS, triplets), len(triplets)),
            "routes": (s.run(SET_ROUTES).single()["n"], len(triplets)),
        }
    log(f"  Airport enrichis      : {resultat['airports'][0]:,} / {len(airports):,}")
    log(f"  CONNECTS enrichis     : {resultat['connects'][0]:,} / {len(paires):,}")
    log(f"  DELAY_STATS           : {resultat['delay_stats'][0]:,} / {len(triplets):,}")
    log(f"  ROUTE enrichies       : {resultat['routes'][0]:,} (les autres triplets sont absents d'OpenFlights)")
    if resultat["connects"][0] < len(paires):
        log("  ATTENTION : des CONNECTS manquent, lance « python setup/setup_all.py connects ».")
    return resultat


# ==================================================
# REQUÊTES CYPHER (utilisées par la page Retards)
# ==================================================

# Routes les plus retardées au départ d'un hub
ROUTES_RETARDEES = """
MATCH (:Airport {iata: $hub})-[l:CONNECTS]->(d:Airport)
WHERE l.flights >= $min_flights AND l.avg_delay IS NOT NULL
RETURN d.iata AS dest, d.city AS ville, l.avg_delay AS retard_moyen,
       l.ontime_rate AS ponctualite, l.cancel_rate AS annulation, l.flights AS vols
ORDER BY retard_moyen DESC, dest
LIMIT $limite
"""

# Compagnies les plus fiables sur une route
COMPAGNIES_FIABLES = """
MATCH (:Airport {iata: $origin})-[s:DELAY_STATS]->(:Airport {iata: $dest})
WHERE s.flights >= $min_flights
RETURN s.airline_name AS compagnie, s.airline AS code, s.ontime_rate AS ponctualite,
       s.avg_delay AS retard_moyen, s.cancel_rate AS annulation, s.flights AS vols
ORDER BY ponctualite DESC, vols DESC
"""

# Grands hubs : taille du réseau (graphe) face aux retards (MongoDB)
HUBS = """
MATCH (a:Airport)-[l:CONNECTS]->()
WHERE a.departures IS NOT NULL AND l.flights IS NOT NULL
WITH a, count(l) AS destinations
ORDER BY a.departures DESC LIMIT $limite
RETURN a.iata AS iata, a.city AS ville, destinations, a.departures AS vols,
       a.avg_dep_delay AS retard_depart, a.ontime_rate AS ponctualite, a.cancel_rate AS annulation
ORDER BY retard_depart DESC
"""

# Routes où le choix de la compagnie change le plus la ponctualité
ECART_COMPAGNIES = """
MATCH (o:Airport)-[s:DELAY_STATS]->(d:Airport)
WHERE s.flights >= $min_flights
WITH o, d, s ORDER BY s.ontime_rate DESC
WITH o, d, collect(s) AS c
WHERE size(c) >= 2
RETURN o.iata AS origine, d.iata AS dest,
       c[0].airline_name AS meilleure, c[0].ontime_rate AS ponctualite_max,
       c[-1].airline_name AS moins_bonne, c[-1].ontime_rate AS ponctualite_min,
       round(c[0].ontime_rate - c[-1].ontime_rate, 4) AS ecart
ORDER BY ecart DESC, origine, dest
LIMIT $limite
"""
