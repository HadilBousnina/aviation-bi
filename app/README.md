# Application Streamlit : Aviation BI

## Lancer l'application

1. Installer les paquets : `pip install -r requirements.txt`
2. Créer un fichier `.env` à la racine (voir `setup/.env.example`)
3. Charger les données (voir `setup/README.md`), puis `py retards/build.py` et `py reseau/build.py` (ce dernier demande le plugin Graph Data Science dans Neo4j)
4. Lancer : `streamlit run app/Home.py`

## Pages

| Page | Contenu | Membre |
|---|---|---|
| Home | État des deux bases | 4 |
| Retards | Statistiques de retard (MongoDB) et requêtes Cypher | 2 |
| Réseau | Hubs, communautés, plus court chemin, résilience, recherche géographique (Neo4j GDS et MongoDB) | 3 |
| Itinéraires | Meilleurs trajets (Neo4j) et statistiques des compagnies (MongoDB) | 4 |
| Assistant | Questions en langage naturel (Ollama local, 5 outils fixes) | 4 |

## Assistant (Ollama)

Ajouter `OLLAMA_MODEL=gemma4:e4b` dans `.env`. Sans cette ligne, l'assistant utilise des règles simples.

## Ajouter une page

Créer `app/pages/N_Nom.py` (N = numéro d'ordre dans le menu). Utiliser `config.get_mongo()` pour MongoDB et `config.neo4j_query(cypher, **params)` pour Neo4j.

