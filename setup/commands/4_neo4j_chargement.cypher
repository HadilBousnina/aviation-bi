// ==================================================
// 4. Neo4j : contraintes et chargement des 4 fichiers
// ==================================================
// À coller dans Neo4j Browser, UNE REQUÊTE À LA FOIS, dans l'ordre.
// Prérequis : les CSV de data/processed copiés dans le dossier import de Neo4j
// (voir 3_mongodb_export_stats.ps1).


// --- a) Contraintes d'unicité (accélèrent aussi les recherches de nœuds) ---

CREATE CONSTRAINT airport_iata IF NOT EXISTS FOR (a:Airport) REQUIRE a.iata IS UNIQUE;

CREATE CONSTRAINT airline_id IF NOT EXISTS FOR (a:Airline) REQUIRE a.airline_id IS UNIQUE;

CREATE CONSTRAINT carrier_code IF NOT EXISTS FOR (c:Carrier) REQUIRE c.code IS UNIQUE;

CREATE CONSTRAINT flight_id IF NOT EXISTS FOR (f:Flight) REQUIRE f.flight_id IS UNIQUE;


// --- b) Aéroports (6074 nœuds Airport) ---

LOAD CSV WITH HEADERS FROM 'file:///airports.csv' AS row
MERGE (a:Airport {iata: row.iata})
SET a.icao = row.icao, a.name = row.name, a.city = row.city, a.country = row.country,
    a.lat = toFloat(row.lat), a.lon = toFloat(row.lon),
    a.altitude = toInteger(row.altitude), a.timezone = row.timezone;


// --- c) Compagnies (6161 nœuds Airline) ---

LOAD CSV WITH HEADERS FROM 'file:///airlines.csv' AS row
MERGE (a:Airline {airline_id: toInteger(row.id)})
SET a.name = row.name, a.iata = row.iata, a.icao = row.icao,
    a.country = row.country, a.active = row.active;


// --- d) Routes (66935 relations ROUTE entre aéroports) ---

LOAD CSV WITH HEADERS FROM 'file:///routes.csv' AS row
MATCH (o:Airport {iata: row.origin})
MATCH (d:Airport {iata: row.dest})
MERGE (o)-[r:ROUTE {airline: row.airline, destination: row.dest}]->(d)
SET r.airline_id = toInteger(row.airline_id), r.stops = toInteger(row.stops),
    r.distance_km = toFloat(row.distance_km);


// --- e) Vols : 3 millions de nœuds Flight, 18 nœuds Carrier, 9 millions de relations ---
// Très long (dizaines de minutes à quelques heures). ":auto" est propre à Neo4j Browser.
// Le numéro flight_id va de 0 à 2999999. Laisse la page ouverte.

:auto
LOAD CSV WITH HEADERS FROM 'file:///flights.csv' AS row
WITH row, linenumber() - 2 AS id
CALL {
  WITH row, id
  MATCH (o:Airport {iata: row.ORIGIN})
  MATCH (d:Airport {iata: row.DEST})
  MERGE (c:Carrier {code: row.AIRLINE_CODE})
    ON CREATE SET c.name = row.AIRLINE
  CREATE (f:Flight {flight_id: id})
  SET f.FL_DATE = row.FL_DATE, f.AIRLINE = row.AIRLINE, f.AIRLINE_DOT = row.AIRLINE_DOT,
      f.AIRLINE_CODE = row.AIRLINE_CODE, f.DOT_CODE = toInteger(row.DOT_CODE),
      f.FL_NUMBER = toInteger(row.FL_NUMBER), f.ORIGIN = row.ORIGIN,
      f.ORIGIN_CITY = row.ORIGIN_CITY, f.DEST = row.DEST, f.DEST_CITY = row.DEST_CITY,
      f.CRS_DEP_TIME = toInteger(row.CRS_DEP_TIME), f.DEP_TIME = toFloat(row.DEP_TIME),
      f.DEP_DELAY = toFloat(row.DEP_DELAY), f.TAXI_OUT = toFloat(row.TAXI_OUT),
      f.WHEELS_OFF = toFloat(row.WHEELS_OFF), f.WHEELS_ON = toFloat(row.WHEELS_ON),
      f.TAXI_IN = toFloat(row.TAXI_IN), f.CRS_ARR_TIME = toInteger(row.CRS_ARR_TIME),
      f.ARR_TIME = toFloat(row.ARR_TIME), f.ARR_DELAY = toFloat(row.ARR_DELAY),
      f.CANCELLED = toInteger(row.CANCELLED), f.CANCELLATION_CODE = row.CANCELLATION_CODE,
      f.DIVERTED = toInteger(row.DIVERTED), f.CRS_ELAPSED_TIME = toFloat(row.CRS_ELAPSED_TIME),
      f.ELAPSED_TIME = toFloat(row.ELAPSED_TIME), f.AIR_TIME = toFloat(row.AIR_TIME),
      f.DISTANCE = toFloat(row.DISTANCE), f.DELAY_DUE_CARRIER = toFloat(row.DELAY_DUE_CARRIER),
      f.DELAY_DUE_WEATHER = toFloat(row.DELAY_DUE_WEATHER), f.DELAY_DUE_NAS = toFloat(row.DELAY_DUE_NAS),
      f.DELAY_DUE_SECURITY = toFloat(row.DELAY_DUE_SECURITY),
      f.DELAY_DUE_LATE_AIRCRAFT = toFloat(row.DELAY_DUE_LATE_AIRCRAFT)
  CREATE (f)-[:DEPARTS_FROM]->(o)
  CREATE (f)-[:ARRIVES_AT]->(d)
  CREATE (c)-[:OPERATES]->(f)
} IN TRANSACTIONS OF 5000 ROWS;


// --- f) Vérification ---

MATCH (f:Flight) RETURN count(f);   // attendu : 3000000
