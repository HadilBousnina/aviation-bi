from pathlib import Path
import numpy as np
import pandas as pd

# ============================================================
# CONFIGURATION
# ============================================================

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw"
OUT = BASE / "data" / "processed"


# Aéroports absents d'OpenFlights mais présents dans les vols
# Source : données FAA
AEROPORTS_MANQUANTS = [
    {
        "iata": "EAR",
        "icao": "KEAR",
        "name": "Kearney Regional Airport",
        "city": "Kearney",
        "country": "United States",
        "lat": 40.727041,
        "lon": -99.006770,
        "altitude": 2131,
        "timezone": "America/Chicago"
    },
    {
        "iata": "XWA",
        "icao": "KXWA",
        "name": "Williston Basin International Airport",
        "city": "Williston",
        "country": "United States",
        "lat": 48.259784,
        "lon": -103.750557,
        "altitude": 2356,
        "timezone": "America/Chicago"
    }
]


# ============================================================
# 1. CLEAN AIRPORTS
# ============================================================

def clean_airports():

    cols = [
        "id", "name", "city", "country", "iata", "icao",
        "lat", "lon", "altitude", "tz_offset", "dst",
        "timezone", "type", "source"
    ]

    df = pd.read_csv(
        RAW / "airports.dat",
        header=None,
        names=cols,
        na_values=["\\N", ""],
        keep_default_na=False
    )

    # Nettoyage des codes
    df["iata"] = df["iata"].str.strip().replace("-", pd.NA)

    # Conversion des coordonnées et de l'altitude
    for col in ["lat", "lon", "altitude"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Suppression des aéroports sans code IATA
    df = df.dropna(subset=["iata"])

    # Suppression des doublons exacts
    df = df.drop_duplicates()

    # Sélection des colonnes utiles
    df = df[
        [
            "iata", "icao", "name", "city", "country",
            "lat", "lon", "altitude", "timezone"
        ]
    ]

    # Ajout des aéroports manquants
    ajouts = pd.DataFrame(AEROPORTS_MANQUANTS)

    ajouts = ajouts[
        ~ajouts["iata"].isin(df["iata"])
    ]

    df = pd.concat(
        [df, ajouts],
        ignore_index=True
    )

    # Vérification de l'unicité IATA
    if df["iata"].duplicated().any():
        raise ValueError("Codes IATA dupliqués détectés.")

    return df


# ============================================================
# 2. CLEAN AIRLINES
# ============================================================

def clean_airlines():

    cols = [
        "id", "name", "alias", "iata",
        "icao", "callsign", "country", "active"
    ]

    df = pd.read_csv(
        RAW / "airlines.dat",
        header=None,
        names=cols,
        na_values=["\\N", ""],
        keep_default_na=False
    )

    # Nettoyage des codes IATA et ICAO
    for col in ["iata", "icao"]:
        df[col] = (
            df[col]
            .astype("string")
            .str.strip()
            .replace(["-", "N/A", ""], pd.NA)
        )

    # Conversion de l'identifiant
    df["id"] = pd.to_numeric(
        df["id"],
        errors="coerce"
    )

    # Suppression des identifiants manquants
    df = df.dropna(subset=["id"])

    df["id"] = df["id"].astype(int)

    # Retirer la ligne factice "Unknown" (id = -1)
    df = df[df["id"] > 0]

    # Suppression des doublons exacts
    df = df.drop_duplicates()

    # Vérification de l'unicité de l'identifiant
    if df["id"].duplicated().any():
        raise ValueError(
            "Identifiants de compagnies dupliqués."
        )

    return df


# ============================================================
# 3. CLEAN ROUTES
# ============================================================

def clean_routes(airports):

    cols = [
        "airline", "airline_id", "origin", "origin_id",
        "dest", "dest_id", "codeshare", "stops", "equipment"
    ]

    df = pd.read_csv(
        RAW / "routes.dat",
        header=None,
        names=cols,
        na_values=["\\N", ""],
        keep_default_na=False
    )

    # Garder les routes dont les deux aéroports sont connus
    codes = set(airports["iata"])
    df = df[df["origin"].isin(codes) & df["dest"].isin(codes)]

    # Retirer les boucles et les doublons
    df = df[df["origin"] != df["dest"]]
    df = df.drop_duplicates(["airline", "origin", "dest"])

    # Distance entre les deux aéroports (formule de haversine)
    coords = airports.set_index("iata")[["lat", "lon"]]
    lat1, lon1 = np.radians(coords.loc[df["origin"]].to_numpy()).T
    lat2, lon2 = np.radians(coords.loc[df["dest"]].to_numpy()).T
    a = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)

    df = df[["airline", "airline_id", "origin", "dest", "stops"]].copy()
    df["airline_id"] = df["airline_id"].astype("Int64")
    df["distance_km"] = (2 * 6371 * np.arcsin(np.sqrt(a))).round(1)

    return df


# ============================================================
# 4. CLEAN FLIGHTS
# ============================================================

def clean_flights():

    df = pd.read_csv(
        RAW / "flights_sample_3m.csv",
        low_memory=False
    )

    # Nettoyage des espaces dans les colonnes textuelles
    text_cols = df.select_dtypes(include=["object", "str"]).columns

    for col in text_cols:
        df[col] = df[col].str.strip()

    # Conversion de la date
    df["FL_DATE"] = pd.to_datetime(
        df["FL_DATE"],
        errors="coerce"
    )

    # Suppression des dates invalides uniquement
    df = df.dropna(subset=["FL_DATE"])

    # Conversion des colonnes numériques
    numeric_cols = [
        "DOT_CODE", "FL_NUMBER",
        "CRS_DEP_TIME", "DEP_TIME", "DEP_DELAY",
        "TAXI_OUT", "WHEELS_OFF", "WHEELS_ON", "TAXI_IN",
        "CRS_ARR_TIME", "ARR_TIME", "ARR_DELAY",
        "CANCELLED", "DIVERTED",
        "CRS_ELAPSED_TIME", "ELAPSED_TIME",
        "AIR_TIME", "DISTANCE",
        "DELAY_DUE_CARRIER", "DELAY_DUE_WEATHER",
        "DELAY_DUE_NAS", "DELAY_DUE_SECURITY",
        "DELAY_DUE_LATE_AIRCRAFT"
    ]

    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Conversion des indicateurs en entiers
    df["CANCELLED"] = df["CANCELLED"].astype("Int8")
    df["DIVERTED"] = df["DIVERTED"].astype("Int8")

    # Suppression des doublons exacts
    df = df.drop_duplicates()

    return df


# ============================================================
# 5. MAIN - EXECUTION ET EXPORTATION
# ============================================================

if __name__ == "__main__":

    OUT.mkdir(parents=True, exist_ok=True)

    # Airports
    airports = clean_airports()

    print("\n========== AIRPORTS ==========")
    print("Dimensions :", airports.shape)
    print("\nValeurs manquantes :")
    print(airports.isnull().sum())
    print(
        "\nCodes IATA dupliqués :",
        airports["iata"].duplicated().sum()
    )

    airports.to_csv(
        OUT / "airports.csv",
        index=False
    )

    print(f"{len(airports)} aéroports conservés.")

    # Airlines
    airlines = clean_airlines()

    print("\n========== AIRLINES ==========")
    print("Dimensions :", airlines.shape)
    print("\nValeurs manquantes :")
    print(airlines.isnull().sum())
    print(
        "\nIDs dupliqués :",
        airlines["id"].duplicated().sum()
    )

    airlines.to_csv(
        OUT / "airlines.csv",
        index=False
    )

    print(f"{len(airlines)} compagnies conservées.")

    # Routes
    routes = clean_routes(airports)

    print("\n========== ROUTES ==========")
    print("Dimensions :", routes.shape)
    print(routes.isnull().sum())

    routes.to_csv(OUT / "routes.csv", index=False)

    print(f"{len(routes)} routes conservées.")

    print("\nNettoyage terminé.")
        
        
    # Flights
    flights = clean_flights()

    print("\n========== FLIGHTS ==========")
    print("Dimensions :", flights.shape)
    print("\nValeurs manquantes :")
    print(flights.isnull().sum())

    print("\nVols annulés :", flights["CANCELLED"].sum())
    print("Vols déroutés :", flights["DIVERTED"].sum())

    flights.to_csv(
        OUT / "flights.csv",
        index=False
    )

    print(f"{len(flights)} vols conservés.")