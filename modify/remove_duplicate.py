from pymongo import MongoClient

# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")
db = client["bazarbin_data"]
collection = db["prices"]

# Fetch all documents sorted by timestamp
docs = list(collection.find({"timestamp": {"$exists": True}}).sort("timestamp", 1))

to_delete = []
seen_timestamps = set()

for doc in docs:
    timestamp = doc["timestamp"]
    # Only remove exact duplicates. Distinct posts may legitimately share a
    # minute (the channel can publish more than once per minute).
    if timestamp in seen_timestamps:
        to_delete.append(doc["_id"])
    else:
        seen_timestamps.add(timestamp)

# Remove documents with duplicate timestamps
if to_delete:
    result = collection.delete_many({"_id": {"$in": to_delete}})
    print(f"Deleted {result.deleted_count} documents.")
else:
    print("No documents to delete.")
