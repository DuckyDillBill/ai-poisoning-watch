"""Stores tracked by the index.

Every store here publishes machine-readable fitment on its public Shopify
product feed (/products.json). We only read that public feed.
To add a store: add a line, then run `python -m fei check-stores`.
"""
STORES = [
    # domain, display name, tag format
    ("blackopsautoworks.com", "Black Ops Auto Works", "convermax"),
    ("emnotek.com", "Emnotek", "convermax"),
    ("tswoffroad.com", "TSW Offroad", "convermax"),
    ("titanmotorsports.com", "Titan Motorsports", "convermax"),
    ("jeepandtruckparts.com", "Jeep and Truck Parts", "convermax"),
    ("turninconcepts.com", "Turn In Concepts", "convermax"),
    ("eliteracefab.com", "Elite Race Fab", "convermax"),
    ("fuelinjectorconnection.com", "Fuel Injector Connection", "convermax"),
    ("everythingtruckparts.com", "Everything Truck Parts", "convermax"),
    ("caliraisedoffroad.com", "Cali Raised Offroad", "convermax"),
    ("kiesmotorsports.com", "Kies Motorsports", "convermax"),
    ("stillen.com", "STILLEN", "stillen"),
]
