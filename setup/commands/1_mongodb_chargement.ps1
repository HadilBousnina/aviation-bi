# ==================================================
# 1. MongoDB : chargement des 4 fichiers (PowerShell, depuis la racine du dépôt)
# ==================================================
# Prérequis : MongoDB Database Tools (winget install MongoDB.DatabaseTools)
#             et data/processed/flights.csv téléchargé (git lfs install ; git lfs pull)

# Si mongoimport est introuvable : ajouter le dossier de l'outil au PATH de cette fenêtre
$env:Path += ";C:\Program Files\MongoDB\Tools\100\bin"

# --drop supprime la collection avant l'import (pas de doublons si on relance)
# --ignoreBlanks laisse de côté les valeurs vides au lieu de les stocker
# Attendu : 6074, 6161, 66935 et 3000000 documents (la dernière commande prend quelques minutes)
mongoimport --db aviation_bi --collection airports --type csv --headerline --ignoreBlanks --drop --file data/processed/airports.csv
mongoimport --db aviation_bi --collection airlines --type csv --headerline --ignoreBlanks --drop --file data/processed/airlines.csv
mongoimport --db aviation_bi --collection routes --type csv --headerline --ignoreBlanks --drop --file data/processed/routes.csv
mongoimport --db aviation_bi --collection flights --type csv --headerline --ignoreBlanks --drop --file data/processed/flights.csv
