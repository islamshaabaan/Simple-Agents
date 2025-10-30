from pydantic import Json
from embeddings_generator import embed_texts
from config import DB_CONFIG
from logger import get_logger
import os , psycopg2, json , uuid
import shutil, subprocess 


# 0. Create DB and Table (run once) if not exists.
def create_data_base_and_table():
    """Create database and required tables if they do not exist."""
    logger = get_logger()
    try:
        # ensure psql exists
        if not shutil.which("psql"):
            raise RuntimeError("psql not found on PATH")
        cmd = [
            "psql",
            "-h", DB_CONFIG['host'],
            "-U", DB_CONFIG['user'],
            "-d", DB_CONFIG['database'],
            "-f", "schema.sql",
        ]

        env = os.environ.copy()
        env["PGPASSWORD"] = DB_CONFIG['password']
        subprocess.run(cmd, check=True, env=env) 

    except Exception as e:
        logger.error(f"Error creating database: {e}")
        raise

class DataBaseConnection:
    def __init__(self):
        self.connection = None
        self.logger = get_logger()
           
        # Establish connection
        self.connect()
    
    def __del__(self):
        self.close()

    def connect(self):
        """Establish database connection."""
        try:
            print(DB_CONFIG)
            self.connection = psycopg2.connect(**DB_CONFIG)
            self.connection.autocommit = False
            self.logger.info("Connected to database")
        except Exception as e:
            self.logger.error(f"Failed to connect to database: {e}")
            raise

    def close(self):
        """Close database connection."""
        if self.connection:
            self.connection.close()
            self.connection = None
            self.logger.info("Disconnected from database")

class IngestionDB(DataBaseConnection):
    def __init__(self):
        super().__init__()
    
    def ingest_single_device(self, device):
        """Insert a device record into the devices table with embeddings."""
        try:
            if self.connection == None:
                self.logger.error('No Data Base Connection')
                return
        
            with self.connection.cursor() as cur:
                # Convert the summary text into embedding
                summary = device.get("full_summary", "") or ""
                embedding = embed_texts([summary])[0].tolist()

                query = """
                    INSERT INTO devices (id, source, device_name, intended_use, full_summary,
                        manufacturer, product_code, k_number, model_number,clearance_date, clearance_type, 
                        fda_summary_url, ifu_url,keywords, metadata, embedding
                    )
                    VALUES (%(id)s, %(source)s, %(device_name)s, %(intended_use)s, %(full_summary)s,
                        %(manufacturer)s, %(product_code)s, %(k_number)s, %(model_number)s,
                        %(clearance_date)s, %(clearance_type)s, %(fda_summary_url)s, %(ifu_url)s,
                        %(keywords)s, %(metadata)s, %(embedding)s
                    )
                    ON CONFLICT (id) DO NOTHING;
                """
                device_data = {
                    "id": device.get("id") or str(uuid.uuid4()),
                    "source": device.get("source", "manual"),
                    "device_name": device.get("device_name"),
                    "intended_use": device.get("intended_use"),
                    "full_summary": device.get("full_summary"),
                    "manufacturer": device.get("manufacturer"),
                    "product_code": device.get("product_code"),
                    "k_number": device.get("k_number"),
                    "model_number": device.get("model_number"),
                    "clearance_date": device.get("clearance_date"),
                    "clearance_type": device.get("clearance_type"),
                    "fda_summary_url": device.get("fda_summary_url"),
                    "ifu_url": device.get("ifu_url"),
                    "keywords": device.get("keywords"),
                    "metadata": [],
                    "embedding": embedding,
                }
                cur.execute(query, device_data)
                self.connection.commit()
                self.logger.info(f"Inserted device {device['id']}")
                cur.close()
        except Exception as e:
            self.connection.rollback()
            self.logger.error(f"Failed to insert device {device['id']}: {e}")
            raise

    def ingest_all_devices(self,data_dir="Similar_Devices"):
        """Ingest all JSON files from the specified directory."""
        print("==== Loading jsons from directory ====")
        for filename in os.listdir(data_dir):
            if filename.endswith(".json"):
                filepath = os.path.join(data_dir, filename)
                with open(filepath, "r", encoding="utf-8") as f:
                    devices = json.load(f)
                    if isinstance(devices, dict):
                        devices = [devices]
                    for device in devices:
                        self.ingest_single_device(device)
        self.close()
        print("All JSON files ingested.")

class SearchDB(DataBaseConnection):
    def __init__(self):
        super().__init__()

    def search_similar_devices(self, query_text, top_k=3):
        """Search for similar devices based on embedding."""
        if self.connection == None:
            self.logger.error('No Data Base Connection')
            return []
                
        with self.connection.cursor() as cur:
            query_emb = embed_texts([query_text])[0].tolist()

            sql = """
                SELECT
                    device_name, intended_use, k_number, product_code,
                    manufacturer, clearance_date, fda_summary_url, ifu_url,
                    1 - (embedding <=> %s::vector) AS similarity
                FROM devices
                ORDER BY embedding <=> %s::vector
                LIMIT %s;
            """
            cur.execute(sql, (query_emb, query_emb, top_k))
            rows = cur.fetchall()
            cur.close()
            return [
                {
                    "Device Name": r[0],
                    "Intended Use": r[1],
                    "510(k) Number": r[2],
                    "Product Code": r[3],
                    "Manufacturer": r[4],
                    "Clearance Date": r[5],
                    "Link to 510(k) Summary": r[6],
                    "Link to IFU": r[7],
                    "Similarity": float(r[8]),
                }
                for r in rows
            ]
