"""Recherche d'itinéraires : Neo4j trouve les trajets, MongoDB donne le détail des retards."""
import config
from datetime import datetime, timezone

# Hypothèses du temps estimé
KMH = 800.0          # vitesse moyenne d'un avion (km/h)
MIN_VOL = 30         # minutes ajoutées à chaque vol (roulage, embarquement)
MIN_ESCALE = 60      # minutes d'attente à chaque escale

COUT_DISTANCE = "reduce(s = 0.0, r IN relationships(p) | s + r.distance_km)"

COUT_TEMPS = """
reduce(s = 0.0, r IN relationships(p) |
    s + r.distance_km / $kmh * 60 + $min_vol
      + CASE WHEN r.avg_delay IS NULL THEN $retard_defaut
             WHEN r.avg_delay > 0 THEN r.avg_delay
             ELSE 0 END)
  + $min_escale * (length(p) - 1)
"""

REQUETE = """
MATCH p = (a:Airport {iata: $origine})-[:CONNECTS*1..__MAX__]->(b:Airport {iata: $destination})
WHERE all(n IN nodes(p) WHERE single(m IN nodes(p) WHERE m = n))
WITH p, __COUT__ AS cout
ORDER BY cout
LIMIT $k
RETURN [n IN nodes(p) | {iata: n.iata, name: n.name, city: n.city, lat: n.lat, lon: n.lon}] AS escales,
       [r IN relationships(p) | {origine: startNode(r).iata, destination: endNode(r).iata,
                                 km: r.distance_km, retard: r.avg_delay,
                                 annulations: r.cancel_rate, vols: r.flights}] AS troncons,
       cout
"""


def retard_moyen_global():
    """Retard moyen à l'arrivée sur toutes les routes (en minutes).
    Sert pour les liaisons sans statistiques (hors États-Unis)."""
    res = list(config.get_mongo().route_stats.aggregate(
        [{"$group": {"_id": None, "d": {"$avg": "$avg_arr_delay"}}}]
    ))
    if res and res[0]["d"] is not None:
        return round(res[0]["d"], 1)
    return 5.0


def trouver_itineraires(origine, destination, max_troncons=2, critere="temps", k=3, retard_defaut=5.0):
    """Renvoie les k meilleurs itinéraires (liste de dictionnaires) depuis Neo4j.
    critere : "temps" (temps estimé avec retards) ou "distance"."""
    max_troncons = max(1, min(int(max_troncons), 3))
    cout = COUT_TEMPS if critere == "temps" else COUT_DISTANCE
    cypher = REQUETE.replace("__MAX__", str(max_troncons)).replace("__COUT__", cout)
    return config.neo4j_query(
        cypher,
        origine=origine,
        destination=destination,
        k=k,
        kmh=KMH,
        min_vol=MIN_VOL,
        min_escale=MIN_ESCALE,
        retard_defaut=retard_defaut,
    )


def temps_troncon(troncon, retard_defaut):
    if troncon["retard"] is None:
        retard = retard_defaut
    else:
        retard = max(troncon["retard"], 0)
    return troncon["km"] / KMH * 60 + MIN_VOL + retard


def resumer(itineraire, retard_defaut):
    """Distance totale, nombre d'escales et temps estimé d'un itinéraire."""
    troncons = itineraire["troncons"]
    minutes = sum(temps_troncon(t, retard_defaut) for t in troncons)
    minutes += MIN_ESCALE * (len(troncons) - 1)
    return {
        "km": sum(t["km"] for t in troncons),
        "escales": len(troncons) - 1,
        "minutes": minutes,
    }


def format_duree(minutes):
    return f"{int(minutes // 60)} h {int(minutes % 60):02d}"


def stats_compagnies(origine, destination, min_vols=20):
    """MongoDB : fiabilité de chaque compagnie sur un tronçon (retard moyen, annulations)."""
    pipeline = [
        {"$match": {"ORIGIN": origine, "DEST": destination}},
        {"$group": {
            "_id": "$AIRLINE",
            "vols": {"$sum": 1},
            "retard_moyen": {"$avg": "$ARR_DELAY"},
            "annulations": {"$avg": "$CANCELLED"},
        }},
        {"$match": {"vols": {"$gte": min_vols}, "retard_moyen": {"$ne": None}}},
        {"$sort": {"retard_moyen": 1}},
    ]
    return list(config.get_mongo().flights.aggregate(pipeline))

def enregistrer_recherche(origine, destination, critere, max_troncons, itineraires, retard_defaut):
    """MongoDB : garde une trace de chaque recherche (historique)."""
    document = {
        "date": datetime.now(timezone.utc),
        "origine": origine,
        "destination": destination,
        "critere": critere,
        "max_troncons": max_troncons,
        "nb_itineraires": len(itineraires),
    }
    if itineraires:
        meilleur = itineraires[0]
        resume = resumer(meilleur, retard_defaut)
        document["meilleur_trajet"] = [e["iata"] for e in meilleur["escales"]]
        document["km"] = round(resume["km"])
        document["minutes_estimees"] = round(resume["minutes"])
    config.get_mongo().search_history.insert_one(document)


def dernieres_recherches(n=10):
    return list(config.get_mongo().search_history.find({}, {"_id": 0}).sort("date", -1).limit(n))


def routes_populaires(n=5):
    pipeline = [
        {"$group": {
            "_id": {"origine": "$origine", "destination": "$destination"},
            "recherches": {"$sum": 1},
        }},
        {"$sort": {"recherches": -1}},
        {"$limit": n},
    ]
    return list(config.get_mongo().search_history.aggregate(pipeline))