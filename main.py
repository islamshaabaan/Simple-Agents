from database_ingestion import IngestionDB , SearchDB

if __name__ == "__main__":
    print("Ingesting JSON device data...")
    ingest_db = IngestionDB()
    search_db = SearchDB()
    ingest_db.ingest_all_devices("Similar_Devices")

    print("\nRunning similarity search...")
    query = "A small wearable ECG device for continuous heart monitoring"
    results = search_db.search_similar_devices(query, top_k=3)

    print("\nTop similar devices:")
    for r in results:
        print(r)