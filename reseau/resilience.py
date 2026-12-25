"""Simulation de résilience (membre 3, bonus) : que devient le réseau si un hub ferme ?

Rien n'est supprimé dans Neo4j : on compare deux projections GDS, le réseau complet et
le réseau sans les aéroports fermés.

Réseau principal : le plus grand groupe d'aéroports où l'on peut aller de n'importe lequel
à n'importe quel autre, et en revenir (composante fortement connexe).
"""
from threading import Lock

from reseau.chemins import projection

COMPOSANTES = """
CALL gds.scc.stream($nom) YIELD nodeId, componentId
WITH componentId, collect(nodeId) AS membres
ORDER BY size(membres) DESC, componentId LIMIT 1
UNWIND membres AS id
WITH id, gds.util.asNode(id) AS a
RETURN id, a.iata AS iata, a.name AS nom, a.city AS ville, a.country AS pays
"""

TRANSIT = """
CALL gds.betweenness.stream($nom) YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS a, score
RETURN a.iata AS iata, a.city AS ville, score
"""

# Moyenne des plus courts chemins entre toutes les paires du réseau principal ($tous),
# puis entre les seules paires du pays de l'aéroport fermé ($proches).
MOYENNES = """
CALL gds.allShortestPaths.stream($nom, __OPTIONS__) YIELD sourceNodeId AS a, targetNodeId AS b, distance
WHERE a <> b AND a IN $tous AND b IN $tous
WITH distance, a IN $proches AND b IN $proches AS proche
RETURN avg(distance) AS monde, count(*) AS paires,
       avg(CASE WHEN proche THEN distance END) AS pays
"""
VOLS = MOYENNES.replace("__OPTIONS__", "{}")
KM = MOYENNES.replace("__OPTIONS__", "{relationshipWeightProperty: 'distance_km'}")

PAYS = "MATCH (a:Airport) WHERE a.iata IN $codes RETURN a.iata AS iata, a.country AS pays"


# Deux allShortestPaths.stream lancés en même temps se bloquent l'un l'autre dans GDS :
# le verrou fait passer les simulations une par une.
VERROU = Lock()


def simuler(driver, fermes):
    """Compare le réseau avant et après la fermeture des aéroports (codes IATA).

    Les moyennes avant et après portent sur les mêmes paires : celles qui restent reliées.
    Sinon, perdre un aéroport isolé et lointain ferait baisser la distance moyenne.
    """
    fermes = sorted(set(fermes))
    with VERROU, driver.session(database="neo4j") as s:
        pays = {x["iata"]: x["pays"] for x in s.run(PAYS, codes=fermes)}
        inconnus = [c for c in fermes if c not in pays]
        if inconnus or not fermes:
            raise ValueError(f"Aéroports à fermer invalides : {inconnus or 'liste vide'}")

        with projection(s) as (avant, taille_avant), projection(s, fermes) as (apres, taille_apres):
            principal_avant = s.run(COMPOSANTES, nom=avant).data()
            principal_apres = s.run(COMPOSANTES, nom=apres).data()
            restants = {a["iata"] for a in principal_apres}

            groupes = {
                "tous": [a["id"] for a in principal_apres],
                "proches": [a["id"] for a in principal_apres if a["pays"] in pays.values()],
            }
            # Chaque requête parcourt environ 10 millions de paires : c'est l'étape longue.
            moyennes = {
                (mesure, moment): s.run(requete, nom=nom, **groupes).single()
                for mesure, requete in (("vols", VOLS), ("km", KM))
                for moment, nom in (("avant", avant), ("apres", apres))
            }
            transit_avant = {x["iata"]: x["score"] for x in s.run(TRANSIT, nom=avant)}
            transit_apres = s.run(TRANSIT, nom=apres).data()

    reports = [{**x, "avant": transit_avant[x["iata"]], "gain": x["score"] - transit_avant[x["iata"]]}
               for x in transit_apres]
    return {
        "liaisons_avant": taille_avant["liaisons"],
        "liaisons_perdues": taille_avant["liaisons"] - taille_apres["liaisons"],
        "principal_avant": len(principal_avant),
        "principal_apres": len(principal_apres),
        # Aéroports ouverts, mais sortis du réseau principal à cause de la fermeture.
        "isoles": [{k: a[k] for k in ("iata", "nom", "ville", "pays")}
                   for a in sorted(principal_avant, key=lambda a: a["iata"])
                   if a["iata"] not in restants and a["iata"] not in fermes],
        "pays": sorted(set(pays.values())),
        "paires": moyennes["vols", "apres"]["paires"],
        "moyennes": [
            {"perimetre": perimetre,
             **{f"{mesure}_{moment}": moyennes[mesure, moment][perimetre]
                for mesure in ("vols", "km") for moment in ("avant", "apres")}}
            for perimetre in ("monde", "pays")
        ],
        "reports": sorted((x for x in reports if x["gain"] > 0), key=lambda x: (-x["gain"], x["iata"]))[:10],
    }
