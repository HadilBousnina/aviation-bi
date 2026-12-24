// Requêtes de démonstration du module Retards, à coller UNE PAR UNE dans Neo4j Browser.
// Prérequis : python retards/build.py. Les versions paramétrées sont dans graph.py.

// 1. Routes les plus retardées au départ d'un hub (ici Atlanta)
MATCH (:Airport {iata: "ATL"})-[l:CONNECTS]->(d:Airport)
WHERE l.flights >= 100 AND l.avg_delay IS NOT NULL
RETURN d.iata, d.city, l.avg_delay, l.ontime_rate, l.cancel_rate, l.flights
ORDER BY l.avg_delay DESC LIMIT 15;

// 2. Compagnies les plus fiables sur une route (ici LAX -> JFK)
MATCH (:Airport {iata: "LAX"})-[s:DELAY_STATS]->(:Airport {iata: "JFK"})
WHERE s.flights >= 30
RETURN s.airline_name, s.ontime_rate, s.avg_delay, s.cancel_rate, s.flights
ORDER BY s.ontime_rate DESC;

// 3. Les 20 plus grands hubs, du plus retardé au moins retardé
MATCH (a:Airport)-[l:CONNECTS]->()
WHERE a.departures IS NOT NULL AND l.flights IS NOT NULL
WITH a, count(l) AS destinations
ORDER BY a.departures DESC LIMIT 20
RETURN a.iata, a.city, destinations, a.departures, a.avg_dep_delay, a.ontime_rate
ORDER BY a.avg_dep_delay DESC;

// 4. Routes où le choix de la compagnie change le plus la ponctualité
MATCH (o:Airport)-[s:DELAY_STATS]->(d:Airport)
WHERE s.flights >= 200
WITH o, d, s ORDER BY s.ontime_rate DESC
WITH o, d, collect(s) AS c
WHERE size(c) >= 2
RETURN o.iata, d.iata, c[0].airline_name AS meilleure, c[-1].airline_name AS moins_bonne,
       round(c[0].ontime_rate - c[-1].ontime_rate, 4) AS ecart
ORDER BY ecart DESC LIMIT 15;

// 5. Vue graphe : un hub et ses routes les plus retardées
MATCH p = (:Airport {iata: "EWR"})-[l:CONNECTS]->(:Airport)
WHERE l.flights >= 500 AND l.avg_delay > 10
RETURN p LIMIT 25;
