import hashlib
import json
import re
from pathlib import Path

OUTPUT_FILE = Path(__file__).with_name("articles.json")
PROMOTIONAL_PHRASES = (
    "baca juga",
    "lanjutkan membaca",
    "simak berita pilihan",
    "dapatkan update berita",
    "langganan sekarang",
)


# Membaca daftar URL yang sudah pernah di-crawl dari file JSON dan database Bronze agar tidak di-crawl ulang
def get_existing_urls(output_file=OUTPUT_FILE):
    existing_urls = set()

    if output_file.exists():
        try:
            with open(output_file, "r", encoding="utf-8") as file:
                data = json.load(file)
                for item in data:
                    if item.get("url"):
                        existing_urls.add(item["url"])
        except (json.JSONDecodeError, OSError):
            pass

    try:
        import psycopg2
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="bronze", user="l1", password="l1admin", host=host, port=5001, connect_timeout=2
                )
                cursor = conn.cursor()
                cursor.execute("SELECT url FROM raw_kompas_articles;")
                for (url,) in cursor.fetchall():
                    if url:
                        existing_urls.add(url)
                cursor.close()
                conn.close()
                break
            except Exception:
                continue
    except ImportError:
        pass

    return existing_urls


# Membersihkan teks dari kalimat promosi, tanda kutip, backslash, dan merapikan spasi
def clean_content(content):
    if isinstance(content, list):
        content = " ".join(str(paragraph) for paragraph in content)
    elif not isinstance(content, str):
        return ""

    content = content.lower()
    content = re.sub(r'[\'"“”‘’\\]', ' ', content)
    content = re.sub(r"[^\w\s.,!?;:-]", " ", content)
    content = re.sub(r"\s+", " ", content).strip()

    sentences = re.split(r"(?<=[.!?])\s+", content)
    clean_sentences = [
        sentence.strip()
        for sentence in sentences
        if sentence.strip()
        and not any(phrase in sentence for phrase in PROMOTIONAL_PHRASES)
    ]

    return " ".join(clean_sentences)


# Memproses daftar artikel untuk membersihkan teks isi pada setiap artikel berita
def preprocess_articles(articles):
    cleaned_articles = []

    for article in articles:
        cleaned_article = article.copy()
        raw_content = article.get("content") or article.get("isi", "")
        cleaned_article["content"] = clean_content(raw_content)
        cleaned_articles.append(cleaned_article)

    return cleaned_articles


# Memasukkan artikel mentah ke tabel staging PostgreSQL Bronze secara idempoten menggunakan urlhash
def save_to_staging_db(articles):
    if not articles:
        return

    try:
        import psycopg2
        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="bronze", user="l1", password="l1admin", host=host, port=5001, connect_timeout=2
                )
                break
            except Exception:
                continue

        if not conn:
            print("[INFO] Database Bronze (port 5001) tidak terhubung. Melewati penyimpanan DB staging.")
            return

        cursor = conn.cursor()
        insert_query = """
            INSERT INTO raw_kompas_articles (urlhash, url, title, published_date, author, tags, content)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (urlhash) DO NOTHING;
        """

        for item in articles:
            url = item.get("url", "")
            urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
            author_str = ", ".join(item.get("author", [])) if isinstance(item.get("author"), list) else str(item.get("author", ""))
            tags_str = ", ".join(item.get("tags", [])) if isinstance(item.get("tags"), list) else str(item.get("tags", ""))
            
            cursor.execute(insert_query, (
                urlhash, url, item.get("title", ""), item.get("published_date", ""),
                author_str, tags_str, item.get("content", "")
            ))

        conn.commit()
        cursor.close()
        conn.close()
        print(f"[SUCCESS] Berhasil sinkronisasi {len(articles)} artikel baru ke tabel raw_kompas_articles (Bronze).")
    except Exception as e:
        print(f"[WARNING] Gagal simpan ke DB staging: {e}")


# Menambahkan artikel baru ke file JSON tanpa menimpa data lama dan menyinkronkan ke PostgreSQL Bronze
def save_articles(new_articles, output_file=OUTPUT_FILE):
    existing_articles = []
    if output_file.exists():
        try:
            with open(output_file, "r", encoding="utf-8") as file:
                existing_articles = json.load(file)
        except (json.JSONDecodeError, OSError):
            existing_articles = []

    existing_urls = {item.get("url") for item in existing_articles if item.get("url")}
    truly_new_articles = [
        item for item in new_articles
        if item.get("url") and item["url"] not in existing_urls
    ]

    combined_articles = existing_articles + truly_new_articles
    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(combined_articles, file, indent=4, ensure_ascii=False)

    print(f"[INFO] {len(truly_new_articles)} artikel baru ditambahkan. Total sekarang: {len(combined_articles)} artikel di {output_file.name}.")
    save_to_staging_db(truly_new_articles)


# Menjalankan pengujian fungsi pembersihan teks menggunakan contoh data dummy
def main():
    sample_articles = [
        {
            "url": "https://example.com/berita-pendidikan",
            "title": "Contoh Berita Pendidikan",
            "published_date": "2026-11-05",
            "author": ["Penulis Contoh"],
            "tags": ["Pendidikan"],
            "content": [
                'Pemerintah mengumumkan program "merdeka belajar" untuk sekolah.',
                "Baca juga berita lainnya di sini.",
                'Program tersebut dikatakan \\"sangat penting\\" tahun depan!',
            ],
        }
    ]

    cleaned_articles = preprocess_articles(sample_articles)
    save_articles(cleaned_articles)


if __name__ == "__main__":
    main()
