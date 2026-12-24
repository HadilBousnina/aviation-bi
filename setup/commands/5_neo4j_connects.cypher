// ==================================================
// 5. Neo4j : liaisons CONNECTS (une par paire d'aéroports)
// ==================================================
// À coller dans Neo4j Browser, UNE REQUÊTE À LA FOIS.
// Prérequis : route_stats.csv exporté dans le dossier import (3_mongodb_export_stats.ps1).
//
// Pourquoi CONNECTS ? Dans le graphe, ROUTE contient une relation par compagnie
// (plusieurs relations entre deux mêmes aéroports). Pour les itinéraires, on veut une seule
// liaison par paire, avec la distance et les retards moyens.


// --- a) Une liaison par paire d'aéroports, pour tout le réseau OpenFlights ---

MATCH (a:Airport)-[r:ROUTE]->(b:Airport)
WITH a, b, min(r.distance_km) AS d, count(r) AS airlines
MERGE (a)-[l:CONNECTS]->(b)
SET l.distance_km = d, l.airlines = airlines;


// --- b) Retards (issus des vols) et liaisons américaines absentes d'OpenFlights ---
// Les routes d'OpenFlights datent de 2014 : seules 4677 des 7785 liaisons des vols y figurent.
// Les liaisons manquantes sont créées ici, avec leur distance calculée depuis les coordonnées.

LOAD CSV WITH HEADERS FROM 'file:///route_stats.csv' AS row
MATCH (a:Airport {iata: row.origin})
MATCH (b:Airport {iata: row.dest})
MERGE (a)-[l:CONNECTS]->(b)
  ON CREATE SET l.distance_km = round(point.distance(
      point({latitude: a.lat, longitude: a.lon}),
      point({latitude: b.lat, longitude: b.lon})) / 1000, 1)
SET l.avg_delay = toFloat(row.avg_arr_delay),
    l.avg_dep_delay = toFloat(row.avg_dep_delay),
    l.cancel_rate = toFloat(row.cancel_rate),
    l.flights = toInteger(row.flights);


// --- c) Vérification ---
// Résultat obtenu : 40151 liaisons, dont 7765 avec retard
// (20 paires n'ont pas de retard moyen : probablement des paires dont tous les vols sont annulés)

MATCH ()-[l:CONNECTS]->()
RETURN count(l) AS liaisons, count(l.avg_delay) AS avec_retard;


// --- d) Test ---
// Résultat obtenu : 3974.2 km, retard moyen 1.87 min, taux d'annulation 0.0161, 4403 vols

MATCH (a:Airport {iata: "LAX"})-[l:CONNECTS]->(b:Airport {iata: "JFK"})
RETURN a.iata, b.iata, l.distance_km, l.avg_delay, l.cancel_rate, l.flights;
