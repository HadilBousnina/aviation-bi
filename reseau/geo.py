"""Requêtes géographiques MongoDB sur la collection airports (membre 3).

Un index 2dsphere ne lit que le format GeoJSON. On ajoute donc à chaque aéroport
un champ location construit à partir de lat et lon :
  {"type": "Point", "coordinates": [longitude, latitude]}
Attention à l'ordre : GeoJSON met la LONGITUDE en premier.

MongoDB compte en mètres ; les fonctions de ce fichier reçoivent et renvoient des km.
"""

CHAMPS = {"_id": 0, "iata": 1, "name": 1, "city": 1, "country": 1,
          "lat": 1, "lon": 1, "distance_km": {"$round": ["$distance_km", 1]}}


def prepare(db):
    """Ajoute le champ location et l'index 2dsphere. Peut être relancé sans risque.

    À relancer après « setup_all.py mongo », qui supprime et recrée la collection.
    """
    # Les crochets autour du $set en font un pipeline : c'est ce qui permet de lire
    # les champs du document ("$lon", "$lat") pendant la mise à jour.
    db.airports.update_many(
        {"lat": {"$type": "number"}, "lon": {"$type": "number"}},
        [{"$set": {"location": {"type": "Point", "coordinates": ["$lon", "$lat"]}}}],
    )
    db.airports.create_index([("location", "2dsphere")])
    return db.airports.count_documents({"location": {"$exists": True}})


def _geo_near(lat, lon, exclure=None, rayon_km=None):
    """Étape $geoNear : calcule la distance au point et trie du plus proche au plus loin.

    Elle utilise l'index 2dsphere et doit être la première étape du pipeline.
    """
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"Coordonnées invalides : lat={lat}, lon={lon}")
    etape = {
        "near": {"type": "Point", "coordinates": [lon, lat]},
        "key": "location",
        "spherical": True,
        "distanceField": "distance_km",
        "distanceMultiplier": 0.001,  # mètres -> km dans le résultat
    }
    if rayon_km is not None:
        if rayon_km < 0:
            raise ValueError(f"Rayon invalide : {rayon_km}")
        etape["maxDistance"] = rayon_km * 1000  # km -> mètres
    if exclure:
        etape["query"] = {"iata": {"$ne": exclure}}
    return {"$geoNear": etape}


def aeroports_dans_rayon(db, lat, lon, rayon_km, exclure=None):
    """Tous les aéroports à moins de rayon_km du point, du plus proche au plus loin."""
    return list(db.airports.aggregate([
        _geo_near(lat, lon, exclure, rayon_km),
        {"$project": CHAMPS},
    ]))


def aeroports_les_plus_proches(db, lat, lon, n=1, exclure=None):
    """Les n aéroports les plus proches du point (n=1 : le plus proche)."""
    return list(db.airports.aggregate([
        _geo_near(lat, lon, exclure),
        {"$limit": n},
        {"$project": CHAMPS},
    ]))


def position(db, iata):
    """(lat, lon) d'un aéroport, ou None si le code est inconnu.

    Sert à chercher autour d'un aéroport ; passer alors exclure=iata, sinon
    l'aéroport le plus proche de TUN est TUN lui-même.
    """
    doc = db.airports.find_one({"iata": iata}, {"lat": 1, "lon": 1})
    return (doc["lat"], doc["lon"]) if doc else None
