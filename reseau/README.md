# Module Réseau et géographie (membre 3)

Requêtes géographiques dans MongoDB et analyse du réseau d'aéroports dans Neo4j avec Graph Data Science (GDS).

## Lancer le module

Prérequis : les deux bases sont chargées (`setup/README.md`), le plugin Graph Data Science est installé dans Neo4j et le fichier `.env` est rempli.

```bash
py reseau/build.py
```

`build.py geo`, `build.py gds` et `build.py metrics` lancent une seule étape. `metrics` a aussi besoin de `py retards/build.py` (membre 2). `gds` puis `metrics` sont à relancer si les `CONNECTS` changent.

`geo` est à relancer après chaque `py setup/setup_all.py mongo` : cette commande supprime et recrée `airports`, donc efface le champ `location` et l'index.

## Fichiers

| Fichier | Contenu |
|---|---|
| `geo.py` | champ GeoJSON, index 2dsphere et requêtes |
| `graphe.py` | projections GDS, degré, PageRank, Betweenness, Louvain |
| `chemins.py` | plus court chemin par distance (Dijkstra, GDS) |
| `metriques.py` | collection `graph_metrics` et croisement avec les retards |
| `resilience.py` | simulation de la fermeture d'aéroports |
| `carte.py` | cartes et graphiques de la page |
| `../app/pages/3_Reseau.py` | page du dashboard |
| `build.py` | lance les étapes et affiche les principaux résultats |
| `tests/` | comparaison avec des recalculs indépendants |

## Ajouts dans MongoDB (collection `airports`)

| Élément | Valeur |
|---|---|
| Champ `location` | `{ type: "Point", coordinates: [longitude, latitude] }`, sur les 6 074 aéroports |
| Index `location_2dsphere` | utilisé par `$geoNear` |

## Requêtes

| Fonction | Résultat |
|---|---|
| `aeroports_dans_rayon(db, lat, lon, rayon_km)` | aéroports à moins de `rayon_km` du point |
| `aeroports_les_plus_proches(db, lat, lon, n=1)` | les `n` aéroports les plus proches |
| `position(db, iata)` | coordonnées d'un aéroport, pour chercher autour de lui |

Les résultats sont triés par distance, avec un champ `distance_km`. `exclure="TUN"` retire un aéroport du résultat.

La même recherche par rayon dans mongosh (50 km autour de Paris) :

```js
db.airports.aggregate([
  { $geoNear: {
      near: { type: "Point", coordinates: [2.3522, 48.8566] },
      key: "location", spherical: true,
      distanceField: "distance_km", distanceMultiplier: 0.001,
      maxDistance: 50000 } },
  { $project: { _id: 0, iata: 1, name: 1, distance_km: 1 } }
])
```

## Remarque

Les distances sont à vol d'oiseau. MongoDB utilise un rayon terrestre de 6 378,1 km : l'écart avec un calcul basé sur 6 371 km est d'environ 0,1 %.

## Scores du réseau (propriétés de `Airport` dans Neo4j)

| Propriété | Sens | Projection |
|---|---|---|
| `degree` | nombre de destinations directes | orientée |
| `pagerank` | importance : être desservi par des aéroports eux-mêmes importants | orientée |
| `betweenness` | nombre de plus courts chemins (en nombre de vols) passant par l'aéroport | orientée |
| `community` | groupe d'aéroports très reliés entre eux, 1 = le plus grand | non orientée |

3 272 aéroports ont ces scores ; les 2 802 aéroports sans `CONNECTS` n'en ont pas. Toutes les liaisons comptent autant : ni la distance ni le nombre de vols ne servent de poids.

Dans Neo4j Browser :

```cypher
MATCH (a:Airport) WHERE a.pagerank IS NOT NULL
RETURN a.iata, a.city, a.degree, a.pagerank, a.betweenness, a.community
ORDER BY a.pagerank DESC LIMIT 20
```

**Limite.** `CONNECTS` mélange les routes mondiales de 2014 (OpenFlights) et 3 108 liaisons présentes seulement dans les vols américains de 2019-2023. Les aéroports américains sont donc favorisés dans ces classements.

## Plus court chemin

`chemins.plus_court_chemin(driver, "TUN", "SYD")` applique Dijkstra avec `distance_km` comme poids, sans limite de vols. Une projection temporaire est créée puis supprimée à chaque appel. La page Itinéraires (membre 4) répond à une autre question : 3 vols au maximum, avec les retards et les escales.

## Collection `graph_metrics` (MongoDB)

Un document par aéroport relié (3 272) : `_id` (code IATA), `name`, `city`, `country`, `degree`, `pagerank`, `betweenness`, `community`. Les scores sont calculés dans Neo4j, puis joints dans MongoDB à `stats_airport` avec `$lookup`.

Pour les 198 aéroports américains ayant au moins 1 000 départs, corrélation de Spearman avec les retards au départ :

| Score | Retard moyen | Ponctualité |
|---|---|---|
| `degree` | +0,29 | -0,40 |
| `pagerank` | +0,22 | -0,37 |
| `betweenness` | +0,16 | -0,32 |

Les aéroports très connectés sont un peu moins ponctuels. Le lien est faible à modéré, et il ne prouve pas une cause.

## Simulation de résilience

`resilience.simuler(driver, ["ATL"])` compare deux projections : le réseau complet et le réseau sans les aéroports fermés. Rien n'est supprimé dans la base. Le réseau principal est la plus grande composante fortement connexe.

| Fermeture | Liaisons perdues | Aéroports coupés | Distance moyenne d'un trajet aux États-Unis |
|---|---|---|---|
| Atlanta (ATL) | 490 | 8 | +11,3 km |
| Anchorage (ANC) | 90 | 75 | +13,2 km |
| ATL, ORD et DFW | 1 498 | 25 | +77,0 km |

Les moyennes portent sur les paires qui restent reliées. Elles ne tiennent compte ni du nombre de vols ni des passagers.

## Tests

```bash
py -m pytest reseau/tests
```
