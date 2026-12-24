# Module Ingestion — Aviation BI

## 1. Objectif

Ce module assure l'exploration, le nettoyage, la préparation et le chargement des données aériennes dans MongoDB et Neo4j.

## 2. Sources de données

| Dataset | Description |
|---|---|
| airports.dat | Informations sur les aéroports |
| airlines.dat | Informations sur les compagnies aériennes |
| routes.dat | Routes aériennes |
| flights_sample_3m.csv | Historique de 3 millions de vols |

## 3. Préparation des données

Le script `clean.py` réalise :
- Le traitement des valeurs manquantes.
- La conversion des types de données.
- La suppression des doublons.
- La vérification des codes aéroportuaires.
- Le filtrage des routes invalides.
- Le calcul des distances entre aéroports.

Les données nettoyées sont enregistrées dans `data/processed/`.

## 4. Chargement MongoDB

Base de données : `aviation_bi`

| Collection | Documents |
|---|---:|
| airports | 6 074 |
| airlines | 6 161 |
| routes | 66 935 |
| flights | 3 000 000 |

## 5. Chargement Neo4j

Modèle de graphe :

**Nœuds :**
- Airport
- Airline
- Carrier
- Flight

**Relations :**
- DEPARTS_FROM
- ARRIVES_AT
- OPERATES
- ROUTE

### Résultats

| Élément | Nombre |
|---|---:|
| Nœuds Airport | 6 074 |
| Nœuds Airline | 6 161 |
| Nœuds Carrier | 18 |
| Nœuds Flight | 3 000 000 |
| Relations ROUTE | 66 935 |
| Relations DEPARTS_FROM | 3 000 000 |
| Relations ARRIVES_AT | 3 000 000 |
| Relations OPERATES | 3 000 000 |

## 6. Scripts d'exécution

```bash
python ingestion/clean.py
python ingestion/mongodb/load_data.py
python ingestion/neo4j/load_graph.py
```