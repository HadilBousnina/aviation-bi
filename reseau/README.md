# Module Réseau et géographie (membre 3)

Pour l'instant : les requêtes géographiques dans MongoDB. L'analyse du réseau (Neo4j GDS) viendra ensuite.

## Lancer le module

Prérequis : MongoDB est chargé (`setup/README.md`) et le fichier `.env` est rempli.

```bash
py reseau/build.py geo
```

À relancer après chaque `py setup/setup_all.py mongo` : cette commande supprime et recrée `airports`, donc efface le champ `location` et l'index.

## Fichiers

| Fichier | Contenu |
|---|---|
| `geo.py` | champ GeoJSON, index 2dsphere et requêtes |
| `build.py` | prépare les données et affiche deux exemples |
| `tests/test_geo.py` | comparaison avec un recalcul indépendant des distances |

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

## Tests

```bash
py -m pytest reseau/tests
```
