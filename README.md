# Aviation BI : réseau aérien et retards de vols

Projet du cours Advanced BI (ENSI). Plateforme d'analyse du transport aérien qui combine **MongoDB** (vols, statistiques de retard) et **Neo4j** (réseau d'aéroports).

## Architecture

| Couche | Rôle |
|---|---|
| MongoDB `aviation_bi` | Collections `airports`, `airlines`, `routes`, `flights` (3 millions de vols) et `route_stats` (statistiques par paire d'aéroports) |
| Neo4j | Nœuds `Airport`, `Airline`, `Carrier`, `Flight` ; relations `ROUTE`, `DEPARTS_FROM`, `ARRIVES_AT`, `OPERATES` et `CONNECTS` (une liaison par paire d'aéroports, avec distance, retard moyen, taux d'annulation) |
| Application Streamlit | Pages d'analyse, d'itinéraires et assistant en langage naturel |

## Données

- [OpenFlights](https://github.com/jpatokal/openflights/tree/master/data) : aéroports, compagnies et routes du monde (données de 2014).
- [Flight Delay and Cancellation Dataset 2019-2023](https://www.kaggle.com/datasets/patrickzel/flight-delay-and-cancellation-dataset-2019-2023) : 3 millions de vols américains (du 01/01/2019 au 31/08/2023).

Les vols ne couvrent que les États-Unis. Le réseau mondial vient d'OpenFlights, sans statistique de retard.

## Structure du dépôt

| Dossier | Contenu |
|---|---|
| `ingestion/` | Nettoyage et premier chargement des données (membre 1) |
| `setup/` | Scripts qui recréent les deux bases complètes : index, `route_stats`, `CONNECTS` |
| `retards/` | Statistiques de retard (membre 2) |
| `reseau/` | Analyse du réseau et requêtes géographiques (membre 3) |
| `app/` | Application Streamlit |
| `data/` | Données brutes et nettoyées (le gros fichier des vols est géré avec Git LFS) |

## Démarrage rapide

1. `git clone`, puis `git lfs install` et `git lfs pull` (le fichier des vols pèse 605 Mo).
2. Environnement Python : `pip install -r requirements.txt`
3. Copier `setup/.env.example` en `.env` et remplir les valeurs.
4. Charger les bases : voir `setup/README.md`.
5. Calculer les statistiques de retard (membre 2) : `py retards/build.py`
6. Calculer les scores du réseau (membre 3) : `py reseau/build.py` (le plugin Graph Data Science doit être installé dans Neo4j)
7. Vérifier : `py app/check.py`
8. Lancer l'application : `streamlit run app/Home.py`

## Équipe et modules

| Membre | Module | Pages / dossiers |
|---|---|---|
| 1 | Ingestion et modèle de données | `ingestion/` |
| 2 | Analyse des retards | `retards/`, `app/pages/1_Retards.py` |
| 3 | Analyse du réseau (GDS) et requêtes géographiques | `app/pages/3_Reseau.py` |
| 4 | Application, itinéraires, assistant | `app/Home.py`, `app/pages/4_Itineraires.py`, `app/pages/5_Assistant.py` |

## Fonctionnalités de l'application

- **Itinéraires** : meilleurs trajets entre deux aéroports (jusqu'à 3 vols), triés par temps estimé (distance, retard moyen, escales) ou par distance. Les retards et les compagnies viennent de MongoDB, les chemins de Neo4j.
- **Assistant** : questions en français ou en anglais. Un modèle local (Ollama) choisit parmi 5 requêtes fixes en lecture seule ; sans Ollama, des règles simples prennent le relais.

## Limites

Réseau OpenFlights de 2014, vols américains seulement, temps de trajet estimé de façon simplifiée, pas de prévision des retards.



