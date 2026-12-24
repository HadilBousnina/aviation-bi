// ==================================================
// 2. MongoDB : index et statistiques de retard par route
// ==================================================
// À coller dans la console >_MONGOSH de MongoDB Compass (ou dans mongosh).

use aviation_bi

// --- Index : accélèrent les requêtes sur les 3 millions de vols ---
db.airports.createIndex({ iata: 1 }, { unique: true })
db.routes.createIndex({ origin: 1, dest: 1 })
db.flights.createIndex({ ORIGIN: 1, DEST: 1 })
db.flights.createIndex({ AIRLINE_CODE: 1 })
db.flights.createIndex({ FL_DATE: 1 })

// --- Statistiques par paire origine-destination -> collection route_stats ---
// Retard moyen à l'arrivée et au départ (minutes), taux d'annulation, nombre de vols.
// Les valeurs vides sont ignorées par $avg. Prend 1 à 2 minutes.
db.flights.aggregate([
  { $group: {
      _id: { origin: "$ORIGIN", dest: "$DEST" },
      flights: { $sum: 1 },
      avg_arr_delay: { $avg: "$ARR_DELAY" },
      avg_dep_delay: { $avg: "$DEP_DELAY" },
      cancel_rate: { $avg: "$CANCELLED" } } },
  { $project: {
      _id: 0,
      origin: "$_id.origin",
      dest: "$_id.dest",
      flights: 1,
      avg_arr_delay: { $round: ["$avg_arr_delay", 2] },
      avg_dep_delay: { $round: ["$avg_dep_delay", 2] },
      cancel_rate: { $round: ["$cancel_rate", 4] } } },
  { $out: "route_stats" }
], { allowDiskUse: true })

db.route_stats.createIndex({ origin: 1, dest: 1 })

// --- Vérification ---
db.route_stats.countDocuments()                      // attendu : 7785
db.route_stats.findOne({ origin: "LAX", dest: "JFK" }) // attendu : 4403 vols, retard moyen 1.87
