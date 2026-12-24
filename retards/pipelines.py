"""Pipelines d'agrégation MongoDB sur la collection flights (membre 2).

Définitions utilisées partout dans le module :
  avg_arr_delay / avg_dep_delay  retard moyen en minutes, négatif = avance.
                                 Les vols sans valeur (annulés, déroutés) sont ignorés.
  ontime_rate   part des vols PROGRAMMÉS arrivés avec moins de 15 min de retard.
                Un vol annulé ou dérouté compte comme non ponctuel.
  cancel_rate   part des vols programmés annulés.
  delay_causes  minutes de retard par cause (renseignées pour les retards >= 15 min).
  cancel_causes nombre de vols annulés par motif.
"""

SEUIL_RETARD = 15  # minutes

CAUSES_RETARD = {
    "carrier": "DELAY_DUE_CARRIER",
    "weather": "DELAY_DUE_WEATHER",
    "nas": "DELAY_DUE_NAS",
    "security": "DELAY_DUE_SECURITY",
    "late_aircraft": "DELAY_DUE_LATE_AIRCRAFT",
}
CODES_ANNULATION = {"carrier": "A", "weather": "B", "nas": "C", "security": "D"}

# ARR_DELAY > null est faux si le champ vaut null ou est absent. Ce test est
# nécessaire : pour MongoDB, null < 15 est vrai.
PONCTUEL = {"$cond": [
    {"$and": [{"$gt": ["$ARR_DELAY", None]}, {"$lt": ["$ARR_DELAY", SEUIL_RETARD]}]}, 1, 0]}


def _group(cle, **extra):
    """Étape $group commune : mêmes indicateurs quel que soit le regroupement."""
    return {"$group": {
        "_id": cle,
        "flights": {"$sum": 1},
        "cancelled": {"$sum": "$CANCELLED"},
        "avg_arr_delay": {"$avg": "$ARR_DELAY"},
        "avg_dep_delay": {"$avg": "$DEP_DELAY"},
        "ontime_rate": {"$avg": PONCTUEL},
        "cancel_rate": {"$avg": "$CANCELLED"},
        **{f"d_{nom}": {"$sum": f"${champ}"} for nom, champ in CAUSES_RETARD.items()},
        **{f"c_{nom}": {"$sum": {"$cond": [{"$eq": ["$CANCELLATION_CODE", code]}, 1, 0]}}
           for nom, code in CODES_ANNULATION.items()},
        **extra,
    }}


def _indicateurs():
    """Champs arrondis, à placer dans un $project."""
    return {
        "flights": 1,
        "cancelled": 1,
        "avg_arr_delay": {"$round": ["$avg_arr_delay", 2]},
        "avg_dep_delay": {"$round": ["$avg_dep_delay", 2]},
        "ontime_rate": {"$round": ["$ontime_rate", 4]},
        "cancel_rate": {"$round": ["$cancel_rate", 4]},
    }


def _causes():
    return {
        "delay_causes": {nom: f"$d_{nom}" for nom in CAUSES_RETARD},
        "cancel_causes": {nom: f"$c_{nom}" for nom in CODES_ANNULATION},
    }


def stats_global():
    return [_group("all"), {"$project": {**_indicateurs(), **_causes()}}, {"$out": "stats_global"}]


def stats_airline():
    return [
        _group("$AIRLINE_CODE", name={"$first": "$AIRLINE"}),
        {"$project": {"name": 1, **_indicateurs(), **_causes()}},
        {"$out": "stats_airline"},
    ]


def stats_month():
    """Un document par mois réel ("2019-01"), pour voir la tendance et la saison."""
    return [
        _group({"$dateToString": {"date": {"$toDate": "$FL_DATE"}, "format": "%Y-%m"}}),
        {"$project": {**_indicateurs(), **_causes()}},
        {"$out": "stats_month"},
    ]


def stats_weekday():
    """_id de 1 (lundi) à 7 (dimanche)."""
    return [
        _group({"$isoDayOfWeek": {"$toDate": "$FL_DATE"}}),
        {"$project": {**_indicateurs(), **_causes()}},
        {"$out": "stats_weekday"},
    ]


def stats_airport_departures():
    """Aéroport vu comme origine : c'est ici que l'on mesure le retard au départ."""
    return [
        _group("$ORIGIN"),
        {"$lookup": {"from": "airports", "localField": "_id", "foreignField": "iata", "as": "a"}},
        {"$set": {"a": {"$first": "$a"}}},
        {"$project": {
            "name": "$a.name", "city": "$a.city", "lat": "$a.lat", "lon": "$a.lon",
            "departures": _indicateurs() | {"flights": "$flights", "cancelled": "$cancelled"},
            **_causes(),
        }},
        {"$out": "stats_airport"},
    ]


def stats_airport_arrivals():
    """Aéroport vu comme destination, fusionné dans les documents créés ci-dessus."""
    return [
        _group("$DEST"),
        {"$project": {"arrivals": _indicateurs() | {"flights": "$flights", "cancelled": "$cancelled"}}},
        {"$merge": {"into": "stats_airport", "on": "_id",
                    "whenMatched": "merge", "whenNotMatched": "insert"}},
    ]


def stats_route():
    """Un document par paire, avec le détail par compagnie imbriqué dans `airlines`.

    _id vaut "LAX-JFK". Les moyennes de la paire sont calculées sur ses vols
    (via les sommes), et non comme une moyenne des moyennes par compagnie.
    """
    return [
        _group(
            {"origin": "$ORIGIN", "dest": "$DEST", "airline": "$AIRLINE_CODE"},
            name={"$first": "$AIRLINE"},
            distance={"$first": "$DISTANCE"},
            ontime={"$sum": PONCTUEL},
            arr_sum={"$sum": "$ARR_DELAY"},
            arr_n={"$sum": {"$cond": [{"$gt": ["$ARR_DELAY", None]}, 1, 0]}},
            dep_sum={"$sum": "$DEP_DELAY"},
            dep_n={"$sum": {"$cond": [{"$gt": ["$DEP_DELAY", None]}, 1, 0]}},
        ),
        {"$sort": {"flights": -1, "_id.airline": 1}},
        {"$group": {
            "_id": {"origin": "$_id.origin", "dest": "$_id.dest"},
            "distance_miles": {"$first": "$distance"},
            "flights": {"$sum": "$flights"},
            "cancelled": {"$sum": "$cancelled"},
            "ontime": {"$sum": "$ontime"},
            "arr_sum": {"$sum": "$arr_sum"}, "arr_n": {"$sum": "$arr_n"},
            "dep_sum": {"$sum": "$dep_sum"}, "dep_n": {"$sum": "$dep_n"},
            "airlines": {"$push": {
                "code": "$_id.airline", "name": "$name", **_indicateurs(),
                "flights": "$flights", "cancelled": "$cancelled"}},
        }},
        {"$project": {
            "_id": {"$concat": ["$_id.origin", "-", "$_id.dest"]},
            "origin": "$_id.origin", "dest": "$_id.dest",
            "distance_miles": 1, "flights": 1, "cancelled": 1,
            "avg_arr_delay": _moyenne("$arr_sum", "$arr_n", 2),
            "avg_dep_delay": _moyenne("$dep_sum", "$dep_n", 2),
            "ontime_rate": _moyenne("$ontime", "$flights", 4),
            "cancel_rate": _moyenne("$cancelled", "$flights", 4),
            "airlines": 1,
        }},
        {"$out": "stats_route"},
    ]


def _moyenne(somme, nombre, decimales):
    """null si aucun vol n'a de valeur (paire entièrement annulée)."""
    return {"$cond": [{"$eq": [nombre, 0]}, None,
                      {"$round": [{"$divide": [somme, nombre]}, decimales]}]}


# Ordre important : les arrivées fusionnent dans stats_airport créé par les départs.
PIPELINES = [
    ("stats_global", stats_global),
    ("stats_airline", stats_airline),
    ("stats_month", stats_month),
    ("stats_weekday", stats_weekday),
    ("stats_airport (départs)", stats_airport_departures),
    ("stats_airport (arrivées)", stats_airport_arrivals),
    ("stats_route", stats_route),
]


def build_all(db, log=print):
    for nom, pipeline in PIPELINES:
        db.flights.aggregate(pipeline(), allowDiskUse=True).close()
        log(f"  {nom} : OK")
    db.stats_route.create_index([("origin", 1), ("dest", 1)], unique=True)
    db.stats_airport.create_index([("departures.flights", -1)])
