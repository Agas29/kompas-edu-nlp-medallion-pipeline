import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

INPUT_FILE = Path(__file__).with_name("articles_cleaned.json")

BULAN_INDO = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12
}


# Mengonversi format teks tanggal bahasa Indonesia ke objek tanggal valid
def parse_date(date_str):
    if not date_str:
        return datetime.now().date()
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", str(date_str))
    if match:
        day, month_name, year = match.groups()
        month = BULAN_INDO.get(month_name.lower(), 1)
        try:
            return datetime(int(year), int(month), int(day)).date()
        except ValueError:
            return datetime.now().date()
    return datetime.now().date()


# Mengambil data bersih dari tabel cleaned_articles di database Silver atau fallback ke file JSON
def fetch_silver_data():
    try:
        import psycopg2
        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="silver", user="l2", password="l2admin", host=host, port=5002, connect_timeout=2
                )
                break
            except Exception:
                continue

        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT url, title, published_date, author, tags, clean_text, topic, location_province FROM cleaned_articles;")
            rows = cursor.fetchall()
            cursor.close()
            conn.close()

            articles = []
            for row in rows:
                articles.append({
                    "url": row[0],
                    "title": row[1],
                    "published_date": str(row[2]),
                    "author": row[3].split(", ") if row[3] else [],
                    "tags": row[4].split(", ") if row[4] else [],
                    "clean_text": row[5],
                    "topic": row[6],
                    "location_province": row[7],
                })
            print(f"[INFO] Berhasil mengambil {len(articles)} data dari Database Silver (Port 5002).")
            return articles
    except Exception as e:
        print(f"[WARNING] Gagal mengambil dari DB Silver: {e}")

    # Fallback ke JSON jika DB Silver tidak terjangkau
    if INPUT_FILE.exists():
        with open(INPUT_FILE, "r", encoding="utf-8") as file:
            print(f"[INFO] Membaca data dari fallback lokal: {INPUT_FILE.name}")
            return json.load(file)

    return []


# Memuat data hasil analisis ke tabel dimensi dan fakta Star Schema di PostgreSQL Gold
def load_to_dwh_gold(articles):
    if not articles:
        print("[WARNING] Tidak ada data untuk dimasukkan ke DWH Gold.")
        return

    try:
        import psycopg2
        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="gold", user="l3", password="l3admin", host=host, port=5003, connect_timeout=2
                )
                break
            except Exception:
                continue

        if not conn:
            print("[ERROR] Database Gold (port 5003) tidak terhubung!")
            return

        cursor = conn.cursor()
        topic_map, loc_map, author_map, time_map = {}, {}, {}, {}

        for item in articles:
            url = item.get("url", "")
            urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
            title = item.get("title", "")
            clean_text = item.get("clean_text", "")
            topic = item.get("topic", "Pendidikan Umum")
            prov = item.get("location_province", "Nasional / Tidak Terdeteksi")
            authors = item.get("author", [])
            author_name = authors[0] if isinstance(authors, list) and authors else "Redaksi Kompas"
            date_val = parse_date(item.get("published_date", ""))

            # 1. Dimensi Topik
            if topic not in topic_map:
                cursor.execute(
                    "INSERT INTO dim_topic (topic_name) VALUES (%s) ON CONFLICT (topic_name) DO UPDATE SET topic_name=EXCLUDED.topic_name RETURNING topic_id;",
                    (topic,)
                )
                topic_map[topic] = cursor.fetchone()[0]

            # 2. Dimensi Lokasi
            if prov not in loc_map:
                cursor.execute(
                    "INSERT INTO dim_location (province_name) VALUES (%s) ON CONFLICT (province_name) DO UPDATE SET province_name=EXCLUDED.province_name RETURNING location_id;",
                    (prov,)
                )
                loc_map[prov] = cursor.fetchone()[0]

            # 3. Dimensi Penulis
            if author_name not in author_map:
                cursor.execute(
                    "INSERT INTO dim_author (author_name) VALUES (%s) ON CONFLICT (author_name) DO UPDATE SET author_name=EXCLUDED.author_name RETURNING author_id;",
                    (author_name,)
                )
                author_map[author_name] = cursor.fetchone()[0]

            # 4. Dimensi Waktu
            if date_val not in time_map:
                month_names = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
                quarter = (date_val.month - 1) // 3 + 1
                cursor.execute(
                    """INSERT INTO dim_time (date_actual, day, month, month_name, year, quarter)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (date_actual) DO UPDATE SET date_actual=EXCLUDED.date_actual RETURNING time_id;""",
                    (date_val, date_val.day, date_val.month, month_names[date_val.month - 1], date_val.year, quarter)
                )
                time_map[date_val] = cursor.fetchone()[0]

            # 5. Tabel Fakta
            word_count = len(clean_text.split()) if clean_text else 0
            cursor.execute(
                """INSERT INTO fact_articles (urlhash, title, url, time_id, topic_id, location_id, author_id, clean_text, word_count)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (urlhash) DO UPDATE SET
                       topic_id = EXCLUDED.topic_id,
                       location_id = EXCLUDED.location_id,
                       clean_text = EXCLUDED.clean_text,
                       word_count = EXCLUDED.word_count;""",
                (urlhash, title, url, time_map[date_val], topic_map[topic], loc_map[prov], author_map[author_name], clean_text, word_count)
            )

        conn.commit()
        cursor.close()
        conn.close()
        print(f"[SUCCESS] Berhasil memuat {len(articles)} artikel ke Star Schema Database Gold (Port 5003).")
    except Exception as e:
        print(f"[ERROR] Gagal memuat ke DWH Gold: {e}")


# Menjalankan alur mandiri pemindahan data dari Silver ke Data Warehouse Gold
def main():
    print("=== Memulai Pipeline DWH Loader: Silver -> Gold (Star Schema) ===")
    articles = fetch_silver_data()
    load_to_dwh_gold(articles)


if __name__ == "__main__":
    main()
