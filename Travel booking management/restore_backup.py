import os
import json
from pymongo import MongoClient
from bson import json_util

# MongoDB connection details
DB_NAME = 'travel_booking_db'
BACKUP_DIR = 'database_backup'

def restore_database():
    client = MongoClient('localhost', 27017)
    db = client[DB_NAME]
    
    if not os.path.exists(BACKUP_DIR):
        print(f"Error: Backup directory '{BACKUP_DIR}' not found.")
        return

    # Map file names to collection names
    # Example: travel_booking_db.bus.json -> bus
    for filename in os.listdir(BACKUP_DIR):
        if filename.endswith('.json'):
            collection_name = filename.split('.')[-2]
            file_path = os.path.join(BACKUP_DIR, filename)
            
            print(f"Importing {filename} into collection '{collection_name}'...")
            
            with open(file_path, 'r') as f:
                data = json.load(f)
                
                # If it's a single object, wrap it in a list
                if isinstance(data, dict):
                    data = [data]
                
                # Parse MongoDB specific types like $oid, $date
                parsed_data = json_util.loads(json.dumps(data))
                
                if parsed_data:
                    # Clear existing data to avoid duplicates if that's desired
                    # db[collection_name].delete_many({}) 
                    
                    # Insert data
                    try:
                        # Use update_one with upsert or just insert_many
                        # For a restore, we usually want to clear or just insert
                        db[collection_name].insert_many(parsed_data, ordered=False)
                        print(f"  Successfully imported {len(parsed_data)} documents.")
                    except Exception as e:
                        print(f"  Warning/Error during import: {e}")

    print("Restore complete!")

if __name__ == '__main__':
    restore_database()
