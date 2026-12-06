import json
from pathlib import Path

# Lokasi file lokal cache JSON
JSON_BRONZE = Path(__file__).parent / "articles.json"
JSON_SILVER = Path(__file__).parent / "articles_cleaned.json"

# Konfigurasi koneksi ketiga database PostgreSQL
DATABASES = [
    {
        "name": "Bronze (Staging Mentah)",
        "dbname": "bronze",
        "user": "l1",
        "password": "l1admin",
        "port": 5001,
        "truncate_sql": "TRUNCATE TABLE raw_kompas_articles RESTART IDENTITY CASCADE;"
    },
    {
        "name": "Silver (Cleansed & NLP)",
        "dbname": "silver",
        "user": "l2",
        "password": "l2admin",
        "port": 5002,
        "truncate_sql": "TRUNCATE TABLE cleaned_articles RESTART IDENTITY CASCADE;"
    },
    {
        "name": "Gold (Star Schema DWH)",
        "dbname": "gold",
        "user": "l3",
        "password": "l3admin",
        "port": 5003,
        "truncate_sql": "TRUNCATE TABLE fact_articles, dim_time, dim_topic, dim_location, dim_author RESTART IDENTITY CASCADE;"
    }
]


# Mengosongkan data pada seluruh database PostgreSQL (Bronze, Silver, Gold)
def reset_postgres_databases():
    try:
        import psycopg2
    except ImportError:
        print("[ERROR] Library psycopg2 tidak ditemukan. Jalankan: pip install psycopg2-binary")
        return

    print("--- Mengosongkan Database PostgreSQL ---")
    for db in DATABASES:
        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname=db["dbname"],
                    user=db["user"],
                    password=db["password"],
                    host=host,
                    port=db["port"],
                    connect_timeout=2
                )
                break
            except Exception:
                continue

        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute(db["truncate_sql"])
                conn.commit()
                cursor.close()
                conn.close()
                print(f"[BERHASIL] Seluruh tabel di {db['name']} (Port {db['port']}) telah dikosongkan.")
            except Exception as e:
                print(f"[GAGAL] Gagal mengosongkan {db['name']}: {e}")
        else:
            print(f"[SKIP] Database {db['name']} (Port {db['port']}) sedang offline.")


# Mengosongkan isi file lokal articles.json dan articles_cleaned.json
def reset_local_json_files():
    print("\n--- Mengosongkan File JSON Lokal ---")
    for path in [JSON_BRONZE, JSON_SILVER]:
        if path.exists():
            with open(path, "w", encoding="utf-8") as f:
                json.dump([], f)
            print(f"[BERHASIL] File {path.name} telah dikosongkan menjadi [].")
        else:
            print(f"[INFO] File {path.name} belum ada.")


# Menjalankan seluruh proses pembersihan total pada database dan file lokal
def main():
    print("=== MEMULAI RESET TOTAL: BRONZE, SILVER, & GOLD ===\n")
    reset_postgres_databases()
    reset_local_json_files()
    print("\n=== SEMUA DATA TELAH BERSIH (SIAP RUN DARI AWAL) ===")


if __name__ == "__main__":
    main()
