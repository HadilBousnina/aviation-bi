"""Analyse du réseau d'aéroports avec Neo4j GDS (membre 3).

GDS ne travaille pas directement sur la base : on copie d'abord en mémoire les nœuds
et les relations utiles (une « projection »), puis on lance les algorithmes dessus.

Deux projections, construites à partir de CONNECTS :
  reseau_oriente       A -> B : degré, PageRank, Betweenness
  reseau_non_oriente   A - B  : Louvain, qui est défini pour un graphe non orienté

Les scores sont écrits dans de nouvelles propriétés d'Airport : degree, pagerank,
betweenness, community. Les 2 802 aéroports sans liaison n'en reçoivent pas.
"""

ORIENTE = "reseau_oriente"
NON_ORIENTE = "reseau_non_oriente"
PROPRIETES = ("degree", "pagerank", "betweenness", "community")

# Partir du motif (a)-[:CONNECTS]->(b) écarte de lui-même les aéroports sans liaison.
# Le tri donne toujours le même ordre de nœuds, donc les mêmes communautés.
PROJETER_ORIENTE = """
MATCH (a:Airport)-[:CONNECTS]->(b:Airport)
WITH a, b ORDER BY a.iata, b.iata
WITH gds.graph.project($nom, a, b) AS g
RETURN g.nodeCount AS aeroports, g.relationshipCount AS liaisons
"""

# DISTINCT garde une seule liaison par paire. Sinon, un aller-retour compterait
# deux fois plus qu'une liaison à sens unique.
PROJETER_NON_ORIENTE = """
MATCH (a:Airport)-[:CONNECTS]-(b:Airport)
WHERE a.iata < b.iata
WITH DISTINCT a, b ORDER BY a.iata, b.iata
WITH gds.graph.project($nom, a, b, {}, {undirectedRelationshipTypes: ['*']}) AS g
RETURN g.nodeCount AS aeroports, g.relationshipCount / 2 AS liaisons
"""

SUPPRIMER = "CALL gds.graph.drop($nom, false) YIELD graphName RETURN graphName"

# Degré : nombre de destinations directes.
DEGRE = """
CALL gds.degree.write($nom, {writeProperty: 'degree'})
YIELD nodePropertiesWritten RETURN nodePropertiesWritten AS n
"""

# PageRank : un aéroport est important s'il est desservi par des aéroports importants.
PAGERANK = """
CALL gds.pageRank.write($nom, {dampingFactor: 0.85, maxIterations: 200, writeProperty: 'pagerank'})
YIELD nodePropertiesWritten, didConverge
RETURN nodePropertiesWritten AS n, didConverge AS converge
"""

# Betweenness : nombre de plus courts chemins (en nombre de vols) qui passent par l'aéroport.
# Si une paire a plusieurs chemins aussi courts, chacun compte pour une fraction.
BETWEENNESS = """
CALL gds.betweenness.write($nom, {writeProperty: 'betweenness'})
YIELD nodePropertiesWritten RETURN nodePropertiesWritten AS n
"""

# Louvain : groupes d'aéroports plus reliés entre eux qu'avec le reste.
# concurrency: 1 rend le résultat reproductible.
LOUVAIN = """
CALL gds.louvain.write($nom, {concurrency: 1, writeProperty: 'community'})
YIELD communityCount, modularity
RETURN communityCount AS communautes, modularity AS modularite
"""

# Les numéros donnés par GDS sont arbitraires : on renumérote par taille (1 = la plus grande).
RENUMEROTER = """
MATCH (a:Airport) WHERE a.community IS NOT NULL
WITH a.community AS ancien, collect(a) AS membres, min(a.iata) AS premier
ORDER BY size(membres) DESC, premier
WITH collect(membres) AS groupes
UNWIND range(0, size(groupes) - 1) AS i
FOREACH (a IN groupes[i] | SET a.community = i + 1)
"""

EFFACER = "MATCH (a:Airport) REMOVE " + ", ".join(f"a.{p}" for p in PROPRIETES)

CLASSEMENT = """
MATCH (a:Airport) WHERE a[$score] IS NOT NULL
RETURN a.iata AS iata, a.name AS name, a.city AS city, a.country AS country,
       a.lat AS lat, a.lon AS lon, a.degree AS degree, a.pagerank AS pagerank,
       a.betweenness AS betweenness, a.community AS community
ORDER BY a[$score] DESC, iata
LIMIT $n
"""

COMMUNAUTES = """
MATCH (a:Airport) WHERE a.community IS NOT NULL
WITH a ORDER BY a.pagerank DESC, a.iata
WITH a.community AS community, count(a) AS aeroports, collect(a.iata)[..5] AS hubs,
     collect(a.country) AS pays
UNWIND pays AS p
WITH community, aeroports, hubs, p, count(*) AS nb
ORDER BY community, nb DESC, p
RETURN community, aeroports, hubs, collect(p)[..4] AS pays
ORDER BY community
"""


def calculer(driver):
    """Projette le réseau, calcule les 4 scores et les écrit dans Neo4j.

    Peut être relancé sans risque ; à refaire si CONNECTS change.
    """
    with driver.session(database="neo4j") as s:
        def une(requete, **params):
            return s.run(requete, **params).single()

        def supprimer_projections():
            for nom in (ORIENTE, NON_ORIENTE):
                s.run(SUPPRIMER, nom=nom).consume()

        supprimer_projections()  # restes éventuels d'un lancement interrompu
        try:
            oriente = une(PROJETER_ORIENTE, nom=ORIENTE)
            if not oriente["aeroports"]:
                raise SystemExit("Aucune liaison CONNECTS : lance « py setup/setup_all.py connects ».")
            non_oriente = une(PROJETER_NON_ORIENTE, nom=NON_ORIENTE)

            s.run(EFFACER).consume()
            une(DEGRE, nom=ORIENTE)
            pagerank = une(PAGERANK, nom=ORIENTE)
            une(BETWEENNESS, nom=ORIENTE)
            louvain = une(LOUVAIN, nom=NON_ORIENTE)
            s.run(RENUMEROTER).consume()
        finally:
            supprimer_projections()  # libère la mémoire

    return {
        "aeroports": oriente["aeroports"],
        "liaisons": oriente["liaisons"],
        "paires": non_oriente["liaisons"],
        "pagerank_converge": pagerank["converge"],
        "communautes": louvain["communautes"],
        "modularite": louvain["modularite"],
    }


def classement(driver, score, n=10):
    """Les n premiers aéroports selon degree, pagerank ou betweenness."""
    if score not in ("degree", "pagerank", "betweenness"):
        raise ValueError(f"Score inconnu : {score}")
    with driver.session(database="neo4j") as s:
        return s.run(CLASSEMENT, score=score, n=n).data()


def communautes(driver):
    """Une ligne par communauté : taille, 5 premiers hubs (PageRank), pays principaux."""
    with driver.session(database="neo4j") as s:
        return s.run(COMMUNAUTES).data()
