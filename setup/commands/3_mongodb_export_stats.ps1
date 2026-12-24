# ==================================================
# 3. MongoDB -> fichier CSV : export de route_stats (PowerShell)
# ==================================================
# Neo4j lit ses CSV dans son dossier "import".
# Neo4j Desktop : sur ta base, "..." puis "Open folder" puis "Import".

$env:Path += ";C:\Program Files\MongoDB\Tools\100\bin"

# À remplacer par ton dossier d'import Neo4j
$IMPORT = "C:\chemin\vers\le\dossier\import"

# Attendu : "exported 7785 records"
mongoexport --db aviation_bi --collection route_stats --type=csv --fields origin,dest,flights,avg_arr_delay,avg_dep_delay,cancel_rate --out "$IMPORT\route_stats.csv"

# Copie aussi les 4 fichiers du chargement Neo4j (fichier 4) dans le même dossier
Copy-Item data\processed\*.csv $IMPORT
