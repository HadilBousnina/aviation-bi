# Mise en place des bases (MongoDB et Neo4j)

Ce dossier recrée, sur n'importe quelle machine, les deux bases du projet Aviation BI à partir des fichiers de `data/processed/`. Il y a deux méthodes qui donnent le même résultat.

## Résultat attendu

| Base | Contenu |
|---|---|
| MongoDB `aviation_bi` | `airports` 6074, `airlines` 6161, `routes` 66935, `flights` 3000000, `route_stats` 7785, plus les index |
| Neo4j | nœuds `Airport` 6074, `Airline` 6161, `Carrier` 18, `Flight` 3000000 |
| Neo4j | relations `ROUTE` 66935, `DEPARTS_FROM`, `ARRIVES_AT` et `OPERATES` 3000000 chacune, `CONNECTS` 40151 (dont 7765 avec retard) |

## Prérequis

1. Cloner le dépôt, activer l'environnement Python et installer les paquets : `pip install pymongo neo4j python-dotenv pandas`.
2. Télécharger le vrai fichier des vols (605 Mo) : `git lfs install` puis `git lfs pull`. Sa taille doit être d'environ 605 140 651 octets.
3. Copier `setup/.env.example` en `.env` à la racine du dépôt et remplir les valeurs.
4. MongoDB et Neo4j doivent être démarrés sur la machine.

## Méthode A : un seul script Python

- `py setup/setup_all.py` lance les quatre étapes dans l'ordre : `mongo`, `stats`, `neo4j`, `connects`.
- `py setup/setup_all.py mongo` lance une seule étape (on peut en citer plusieurs).
- Le script peut être relancé : MongoDB est rechargé, Neo4j ne recharge pas les vols s'ils sont déjà là.
- Le chargement de Neo4j (3 millions de vols) prend de plusieurs dizaines de minutes à quelques heures, et demande une dizaine de Go de disque.

## Méthode B : les commandes une par une (dossier `commands/`)

Les fichiers sont à utiliser dans l'ordre, chaque commande est commentée.

1. `1_mongodb_chargement.ps1` : chargement des 4 fichiers dans MongoDB avec `mongoimport` (PowerShell).
2. `2_mongodb_index_et_stats.js` : index et collection `route_stats` (console mongosh de Compass).
3. `3_mongodb_export_stats.ps1` : export de `route_stats` en CSV et copie des CSV dans le dossier d'import de Neo4j (PowerShell).
4. `4_neo4j_chargement.cypher` : contraintes et chargement de Neo4j (Neo4j Browser, une requête à la fois).
5. `5_neo4j_connects.cypher` : liaisons `CONNECTS` (Neo4j Browser, une requête à la fois).

## Différences entre les deux méthodes

- Les valeurs vides sont stockées à `null` dans MongoDB avec la méthode A, et absentes des documents avec la méthode B. Cela ne change pas les requêtes.
- La méthode A ne nécessite pas le dossier d'import de Neo4j, car elle envoie les données par le pilote Python.

## Vérification

`py app/check.py` affiche tous les comptages avec la mention OK quand ils correspondent aux valeurs attendues.

## Remarque sur les scripts de la membre 1

Les scripts de `ingestion/` produisent les mêmes bases. Ce dossier ajoute :
- des index MongoDB (aucun n'existait) ;
- des contraintes Neo4j sur `Airport` et `Airline` (sans elles, l'import des routes est très lent) ;
- la collection `route_stats` et les liaisons `CONNECTS`, utilisées par les itinéraires.
