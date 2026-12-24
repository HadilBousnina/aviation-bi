# Module Retards (membre 2)

Statistiques de retard calculées dans MongoDB, injectées dans Neo4j et affichées dans la page « Retards » du dashboard.

## Lancer le module

Prérequis : les bases sont en place (`setup/README.md`) et le fichier `.env` est rempli.

```bash
pip install pymongo neo4j python-dotenv pandas streamlit plotly pytest
```

```bash
python retards/build.py
```

```bash
streamlit run app/Home.py
```

`build.py` prend une à deux minutes et peut être relancé sans créer de doublons. `build.py mongo` et `build.py neo4j` lancent une seule étape.

Les nœuds `Flight` de Neo4j ne sont pas utilisés : ce module n'a besoin que des étapes `mongo`, `connects` et des aéroports et routes de Neo4j.

## Fichiers

| Fichier | Contenu |
|---|---|
| `pipelines.py` | pipelines d'agrégation MongoDB |
| `graph.py` | injection dans Neo4j et requêtes Cypher |
| `build.py` | lance les deux étapes |
| `requetes.cypher` | requêtes de démonstration pour Neo4j Browser |
| `charts.py` | graphiques Plotly |
| `../app/pages/1_Retards.py` | page du dashboard |
| `tests/` | comparaison avec un recalcul pandas indépendant |

## Définitions

- **Retard moyen** : en minutes, négatif si avance. Les vols sans valeur (annulés, déroutés) sont ignorés.
- **Ponctualité** (`ontime_rate`) : part des vols programmés arrivés avec moins de 15 minutes de retard. Un vol annulé ou dérouté compte comme non ponctuel.
- **Causes** : minutes par cause, renseignées seulement pour les retards d'au moins 15 minutes.

Les taux sont stockés entre 0 et 1.

## Collections MongoDB

| Collection | Documents | `_id` |
|---|---:|---|
| `stats_global` | 1 | `"all"` |
| `stats_airline` | 18 | code compagnie |
| `stats_airport` | 380 | code IATA, avec `departures` et `arrivals` |
| `stats_month` | 56 | `"2019-01"` |
| `stats_weekday` | 7 | 1 (lundi) à 7 |
| `stats_route` | 7 785 | `"LAX-JFK"`, avec le détail par compagnie dans `airlines` |

`route_stats` (membre 4) n'est pas modifiée. `stats_route` donne les mêmes moyennes et ajoute la ponctualité et le détail par compagnie.

## Ajouts dans Neo4j

| Élément | Propriétés | Nombre |
|---|---|---:|
| `Airport` | `departures`, `arrivals`, `avg_dep_delay`, `avg_arr_delay`, `ontime_rate`, `cancel_rate` | 380 |
| `CONNECTS` | `ontime_rate` | 7 785 |
| `ROUTE` | `avg_delay`, `flights`, `ontime_rate`, `cancel_rate` | 4 810 |
| `DELAY_STATS` (nouveau) | `airline`, `airline_name`, `flights`, `avg_delay`, `avg_dep_delay`, `ontime_rate`, `cancel_rate` | 17 819 |

`DELAY_STATS` relie deux aéroports, une fois par compagnie. Elle existe parce que les `ROUTE` d'OpenFlights datent de 2014 : seuls 4 810 des 17 819 triplets origine, destination, compagnie y figurent. Ajouter les autres dans `ROUTE` aurait changé le réseau utilisé par les membres 1 et 3.

Pour `Airport`, `ontime_rate` et `cancel_rate` portent sur les vols au départ.

## Résultats principaux

- 79,3 % des vols sont ponctuels, 2,6 % sont annulés, et le retard moyen à l'arrivée est de 4,3 min.
- Endeavor Air (84,9 %) et Delta (84,1 %) sont les plus ponctuelles ; Allegiant (70,3 %) et JetBlue (70,8 %) les moins ponctuelles.
- Parmi les 20 plus grands hubs, Newark a le plus fort retard au départ (16,1 min) et Seattle le plus faible (7,2 min).
- L'avion arrivé en retard (38 %) et la compagnie (37 %) expliquent l'essentiel des minutes de retard.
- 99 % des annulations « Sécurité » datent de 2020 : elles correspondent à la période du Covid.

## Tests

```bash
pytest retards/tests
```

Les tests relisent `data/processed/flights.csv` (Git LFS) et comparent chaque groupe aux collections et au graphe.
