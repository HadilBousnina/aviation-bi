"""Assistant : transforme une question en outil prédéfini, puis exécute cet outil.
Le modèle de langage (Ollama, en local) ne produit jamais de requête libre :
il choisit un outil parmi une liste fixe et ses paramètres sont vérifiés."""
import json
import os
import re

import pandas as pd
import requests

import config
import routing

CODE_IATA = re.compile(r"\b[A-Z]{3}\b")
OUTILS_VALIDES = {"retards_aeroports", "compagnies", "info_route", "itineraire", "hubs", "aucun"}

SYSTEME = """Tu es l'assistant d'une application sur les vols américains et le réseau aérien.
Choisis l'outil qui répond à la question et réponds UNIQUEMENT par un objet JSON.

Outils :
- retards_aeroports : aéroports classés par retard moyen au départ. Paramètres : n (entier, 5 par défaut), ordre ("plus_retardes" ou "moins_retardes")
- compagnies : compagnies classées par retard moyen à l'arrivée. Paramètres : n, ordre
- info_route : statistiques de retard d'une liaison. Paramètres : origine, destination (codes IATA à 3 lettres)
- itineraire : meilleurs trajets, routes, chemins ou vols entre deux lieux. Paramètres : origine, destination (codes IATA)
- hubs : aéroports avec le plus de destinations directes. Paramètres : n

Règles :
- Convertis les villes en codes IATA, toujours en majuscules (Chicago = ORD, New York = JFK, Los Angeles = LAX, Seattle = SEA).
- Si la question cite un pays, prends l'aéroport principal du pays (Danemark = CPH, France = CDG, Tunisie = TUN, Allemagne = FRA).
- Une demande de route, de trajet, de chemin ou de vol entre deux lieux est toujours l'outil itineraire.
- Utilise "aucun" seulement pour une salutation ou une question sans rapport avec les vols.

Exemples :
Question : trajet de Chicago à Seattle
{"outil": "itineraire", "parametres": {"origine": "ORD", "destination": "SEA"}}
Question : find me a route from jfk to denmark
{"outil": "itineraire", "parametres": {"origine": "JFK", "destination": "CPH"}}
Question : retard moyen entre LAX et JFK
{"outil": "info_route", "parametres": {"origine": "LAX", "destination": "JFK"}}
Question : les 3 aéroports les plus en retard
{"outil": "retards_aeroports", "parametres": {"n": 3, "ordre": "plus_retardes"}}
Question : quelle compagnie est la plus ponctuelle
{"outil": "compagnies", "parametres": {"n": 5, "ordre": "moins_retardes"}}
Question : les aéroports les plus connectés
{"outil": "hubs", "parametres": {"n": 5}}
Question : hello
{"outil": "aucun", "parametres": {}}

Format exact : {"outil": "...", "parametres": {...}}"""

# ==================================================
# 1. COMPRENDRE LA QUESTION
# ==================================================

def comprendre_avec_ollama(question):
    reponse = requests.post(
        os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat",
        json={
            "model": os.getenv("OLLAMA_MODEL"),
            "messages": [
                {"role": "system", "content": SYSTEME},
                {"role": "user", "content": question},
            ],
            "format": "json",
            "stream": False,
            "options": {"temperature": 1},
        },
        timeout=180,
    )
    reponse.raise_for_status()
    return json.loads(reponse.json()["message"]["content"])


def comprendre_avec_regles(question):
    texte = question.lower()
    codes = CODE_IATA.findall(question)
    nombres = re.findall(r"\b(\d{1,2})\b", question)
    n = int(nombres[0]) if nombres else 5
    ordre = "moins_retardes" if any(m in texte for m in ["moins", "ponctuel", "fiable"]) else "plus_retardes"

    if len(codes) >= 2:
        mots_stats = ["retard", "statist", "fiable", "compagnie", "annul"]
        outil = "info_route" if any(m in texte for m in mots_stats) else "itineraire"
        return {"outil": outil, "parametres": {"origine": codes[0], "destination": codes[1]}}
    if any(m in texte for m in ["hub", "connect", "destinations"]):
        return {"outil": "hubs", "parametres": {"n": n}}
    if "compagnie" in texte or "airline" in texte:
        return {"outil": "compagnies", "parametres": {"n": n, "ordre": ordre}}
    if any(m in texte for m in ["retard", "aéroport", "aeroport"]):
        return {"outil": "retards_aeroports", "parametres": {"n": n, "ordre": ordre}}
    return {"outil": "aucun", "parametres": {}}


def demande_valide(demande):
    return (
        isinstance(demande, dict)
        and demande.get("outil") in OUTILS_VALIDES
        and isinstance(demande.get("parametres", {}), dict)
    )


def description_mode():
    modele = os.getenv("OLLAMA_MODEL")
    return f"modèle local Ollama ({modele})" if modele else "règles simples"


def comprendre(question):
    """Renvoie (demande, mode). Essaie Ollama, puis retombe sur les règles."""
    if os.getenv("OLLAMA_MODEL"):
        try:
            demande = comprendre_avec_ollama(question)
            if demande_valide(demande):
                return demande, "modèle local (Ollama)"
        except Exception:
            pass  # Ollama éteint, trop lent ou réponse illisible : on passe aux règles
    return comprendre_avec_regles(question), "règles"


# ==================================================
# 2. VÉRIFIER LES PARAMÈTRES
# ==================================================

def nettoyer(params):
    """Les paramètres (surtout s'ils viennent d'un modèle) sont toujours revérifiés."""
    if not isinstance(params, dict):
        params = {}
    try:
        n = int(params.get("n", 5))
    except (TypeError, ValueError):
        n = 5
    ordre = params.get("ordre")
    if ordre not in ("plus_retardes", "moins_retardes"):
        ordre = "plus_retardes"

    def code(valeur):
        valeur = str(valeur or "").strip().upper()
        return valeur if re.fullmatch(r"[A-Z]{3}", valeur) else None

    return {
        "n": max(1, min(n, 20)),
        "ordre": ordre,
        "origine": code(params.get("origine")),
        "destination": code(params.get("destination")),
    }


# ==================================================
# 3. LES OUTILS (requêtes fixes, en lecture seule)
# ==================================================

MESSAGE_STATS = {
    "titre": "Statistiques absentes",
    "texte": "Lance `py retards/build.py` pour calculer les statistiques de retard (module du membre 2).",
}


def stats_disponibles(db):
    return (db.stats_airline.estimated_document_count() > 0
            and db.stats_airport.estimated_document_count() > 0)


def outil_retards_aeroports(n, ordre):
    # Lit stats_airport, calcul?e par le module retards (membre 2)
    db = config.get_mongo()
    if not stats_disponibles(db):
        return MESSAGE_STATS
    sens = -1 if ordre == "plus_retardes" else 1
    pipeline = [
        {"$match": {"departures.flights": {"$gte": 5000}, "departures.avg_dep_delay": {"$ne": None}}},
        {"$project": {
            "_id": 0,
            "aeroport": "$_id",
            "nom": "$name",
            "vols": "$departures.flights",
            "retard_moyen_depart_min": "$departures.avg_dep_delay",
        }},
        {"$sort": {"retard_moyen_depart_min": sens}},
        {"$limit": n},
    ]
    lignes = list(db.stats_airport.aggregate(pipeline))
    qualite = "les plus en retard" if sens == -1 else "les plus ponctuels"
    return {
        "titre": f"Les {n} a?roports {qualite} au d?part (a?roports avec au moins 5 000 vols)",
        "tableau": pd.DataFrame(lignes),
    }


def outil_compagnies(n, ordre):
    # Lit stats_airline, calcul?e par le module retards (membre 2)
    db = config.get_mongo()
    if not stats_disponibles(db):
        return MESSAGE_STATS
    sens = -1 if ordre == "plus_retardes" else 1
    pipeline = [
        {"$match": {"avg_arr_delay": {"$ne": None}}},
        {"$project": {
            "_id": 0,
            "compagnie": "$name",
            "vols": "$flights",
            "retard_moyen_arrivee_min": "$avg_arr_delay",
            "ponctualite_pct": {"$round": [{"$multiply": ["$ontime_rate", 100]}, 1]},
            "annulations_pct": {"$round": [{"$multiply": ["$cancel_rate", 100]}, 1]},
        }},
        {"$sort": {"retard_moyen_arrivee_min": sens}},
        {"$limit": n},
    ]
    lignes = list(db.stats_airline.aggregate(pipeline))
    qualite = "les plus en retard" if sens == -1 else "les plus ponctuelles"
    return {
        "titre": f"Les {n} compagnies {qualite} ? l'arriv?e",
        "tableau": pd.DataFrame(lignes),
    }


def outil_info_route(origine, destination):
    stats = config.get_mongo().route_stats.find_one(
        {"origin": origine, "dest": destination}, {"_id": 0}
    )
    if not stats:
        return {
            "titre": f"{origine} → {destination}",
            "texte": "Aucune statistique de vol pour cette liaison (absente des vols américains).",
        }
    annulations = round((stats.get("cancel_rate") or 0) * 100, 1)
    texte = (
        f"{origine} → {destination} : {stats['flights']:,} vols, "
        f"retard moyen à l'arrivée {stats.get('avg_arr_delay')} min, "
        f"au départ {stats.get('avg_dep_delay')} min, annulations {annulations} %."
    )
    compagnies = routing.stats_compagnies(origine, destination)
    tableau = None
    if compagnies:
        tableau = pd.DataFrame(compagnies).rename(columns={
            "_id": "Compagnie", "vols": "Vols",
            "retard_moyen": "Retard moyen (min)", "annulations": "Annulations (%)",
        })
        tableau["Retard moyen (min)"] = tableau["Retard moyen (min)"].round(1)
        tableau["Annulations (%)"] = (tableau["Annulations (%)"] * 100).round(1)
    return {"titre": f"Statistiques de {origine} → {destination}", "texte": texte, "tableau": tableau}


def outil_itineraire(origine, destination):
    retard = routing.retard_moyen_global()
    itineraires = routing.trouver_itineraires(origine, destination, 2, "temps", 3, retard)
    if not itineraires:
        return {
            "titre": f"{origine} → {destination}",
            "texte": "Aucun itinéraire trouvé avec 2 vols maximum (vérifie les codes des aéroports).",
        }
    routing.enregistrer_recherche(origine, destination, "temps", 2, itineraires, retard)
    lignes = []
    for i, it in enumerate(itineraires, start=1):
        resume = routing.resumer(it, retard)
        lignes.append({
            "Option": i,
            "Trajet": " → ".join(e["iata"] for e in it["escales"]),
            "Distance (km)": round(resume["km"]),
            "Escales": resume["escales"],
            "Temps estimé": routing.format_duree(resume["minutes"]),
        })
    return {"titre": f"Meilleurs trajets de {origine} vers {destination}", "tableau": pd.DataFrame(lignes)}


def outil_hubs(n):
    lignes = config.neo4j_query(
        "MATCH (a:Airport)-[l:CONNECTS]->() "
        "RETURN a.iata AS aeroport, a.name AS nom, count(l) AS destinations_directes "
        "ORDER BY destinations_directes DESC LIMIT $n",
        n=n,
    )
    return {"titre": f"Les {n} aéroports les plus connectés (Neo4j)", "tableau": pd.DataFrame(lignes)}


# ==================================================
# 4. EXÉCUTER
# ==================================================

AIDE = (
    "Je sais répondre à des questions sur : les aéroports les plus (ou moins) en retard, "
    "les compagnies les plus (ou moins) ponctuelles, les statistiques d'une liaison (ex : LAX JFK), "
    "les meilleurs trajets entre deux aéroports, et les aéroports les plus connectés."
)


def executer(outil, params):
    p = nettoyer(params)

    if outil == "retards_aeroports":
        return outil_retards_aeroports(p["n"], p["ordre"])
    if outil == "compagnies":
        return outil_compagnies(p["n"], p["ordre"])
    if outil == "hubs":
        return outil_hubs(p["n"])
    if outil in ("info_route", "itineraire"):
        if not p["origine"] or not p["destination"]:
            return {
                "titre": "Question incomplète",
                "texte": "J'ai besoin de deux aéroports (par exemple LAX et JFK).",
            }
        if outil == "info_route":
            return outil_info_route(p["origine"], p["destination"])
        return outil_itineraire(p["origine"], p["destination"])

    return {"titre": "Je n'ai pas compris", "texte": AIDE}