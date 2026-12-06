# Project Context & Agent Directory Guide: Kompas Edukasi Big Data Pipeline

> **Tujuan Dokumen:**  
> File ini dirancang khusus sebagai panduan navigasi konteks cepat untuk **AI Agent** maupun developer dalam memahami struktur proyek, infrastruktur multi-database, dependensi, konvensi kode, dan rencana pipeline data crawling hingga visualisasi.

---

## 1. Identitas & Deskripsi Proyek

* **Nama Proyek:** Perancangan Pengumpulan Data dengan Metode Data Crawling dan Data Ingestion (Portal Kompas Edukasi)
* **Kategori:** Big Data Engineering & NLP Analytics
* **Institusi:** Politeknik Astra (ASTRAtech) - Kelompok 2 Big Data
* **Domain Masalah:** Pengumpulan berita Kompas Edukasi (`edukasi.kompas.com`), ekstraksi topik berbasis Latent Dirichlet Allocation (LDA), ekstraksi entitas wilayah/lokasi geografis (NER), pemodelan Data Warehouse berbasis Star Schema, dan visualisasi via Streamlit.

---

## 2. Peta Direktori (Directory Map)

```text
D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas/
│
├── AGENTS.md                   # [File Ini] Panduan konteks & arsitektur direktori untuk AI Agent
├── .env.example                # Template konfigurasi environment (AIRFLOW_UID, dsb.)
├── .gitignore                  # Filter version control (logs, .pyc, database cache)
├── docker-compose.yaml         # Compose file utama untuk Apache Airflow (Scheduler, Webserver, Triggerer)
├── keygen.py                   # Generator Fernet Key untuk enkripsi Airflow metadata
│
├── dags/                       # Direktori Apache Airflow DAGs
│   ├── dags.py                 # Definisi Airflow DAG (ID: "dags_scraping") & penjadwalan
│   └── script/                 # Modul Python fungsional untuk task ETL / Scraping
│       ├── main.py             # Web scraping Kompas Edukasi (Requests + BeautifulSoup4)
│       ├── preprocessing.py    # Pembersihan teks mentah & fungsi ingestion ke DB staging
│       └── result.json         # Dump / sample cache hasil scraping
│
├── db/                         # Konfigurasi Database Multi-tier (Medallion Architecture)
│   ├── docker-compose.yaml     # Container PostgreSQL multi-tier: Bronze, Silver, dan Gold
│   ├── create_database_article.sql # Script SQL pembuatan database
│   └── create_table_articles.sql   # DDL skema tabel staging `articles`
│
├── logs/                       # Log eksekusi Apache Airflow
└── plugins/                    # Folder custom plugins / operators Apache Airflow
```

---

## 3. Arsitektur & Lingkungan Infrastruktur

### A. Konfigurasi Database Multi-Tier (Medallion Architecture)
Database dijalankan via Docker Compose pada direktori `db/docker-compose.yaml` menggunakan image `postgres:17-alpine`:

| Layer | Host Container | Port Host | User | Password | Database | Peran & Deskripsi |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Bronze (L1)** | `bronze` | `5001` | `l1` | `l1admin` | `bronze` | **Staging Area**: Menampung data teks mentah hasil scraping tanpa transformasi berat. |
| **Silver (L2)** | `silver` | `5002` | `l2` | `l2admin` | `silver` | **Cleansed & Enriched**: Data hasil text preprocessing (lowercasing, stopwords, stemming Sastrawi) dan anotasi NLP. |
| **Gold (L3)** | `gold` | `5003` | `l3` | `l3admin` | `gold` | **Data Warehouse (Star Schema)**: Tabel fakta (`fact_articles`) dan dimensi (`dim_time`, `dim_topic`, `dim_location`, `dim_author`) untuk analitik. |

> **Catatan Koneksi Docker Airflow ke DB:**  
> Ketika Airflow mengakses database PostgreSQL dari dalam container, gunakan `host.docker.internal` (misal: `host.docker.internal:5001`).

### B. Konfigurasi Apache Airflow
* **Compose File:** `docker-compose.yaml` (root)
* **Airflow Web UI:** `http://localhost:8080`
* **Fernet Key:** Diset melalui variabel lingkungan `AIRFLOW__CORE__FERNET_KEY` (dihasilkan oleh `keygen.py`).

---

## 4. Rincian Modul & Peran File

### `dags/script/main.py` (Scraping Engine)
* **Fungsi Utama:**
  * `get_index()`: Mengakses `https://indeks.kompas.com/?site=edukasi&page={i}` untuk memanen URL artikel artikel berita.
  * `get_page(url)`: Melakukan scraping pada halaman artikel dan mengekstrak:
    * `judul`: `h1.read__title`
    * `tanggal`: `div.read__time`
    * `penulis`: `div.credit-title-nameEditor`
    * `kategori`: `.tagsCloud-tag ul li a`
    * `isi`: Paragraf bodi berita `div.read__content div.clearfix p`
  * `request(url)`: Mengirim HTTP GET request dengan header `User-Agent`.

### `dags/script/preprocessing.py` (Ingestion & Cleaning)
* **Fungsi Utama:**
  * `ingestion(data, urlHash)`: Menyimpan artikel ke tabel `articles` di PostgreSQL Bronze (Port 5001). Mengecek `urlhash` terlebih dahulu agar idempoten (tidak terjadi duplikasi data).
  * `preprocessing(content)`: Menghapus kalimat iklan / promosi portal (seperti *"baca juga"*, *"lanjutkan membaca"*, *"dapatkan update berita"*, dll.).

### `db/create_table_articles.sql` (Skema Bronze)
* **Struktur Tabel `articles`:**
  * `id`: `SERIAL PRIMARY KEY`
  * `urlhash`: `VARCHAR` (hash unik pencegah duplikasi)
  * `urls`: `VARCHAR`
  * `title`: `VARCHAR`
  * `content`: `TEXT`
  * `tag`: `VARCHAR`
  * `published_date`: `TIMESTAMP`
  * `created_at`: `TIMESTAMP DEFAULT CURRENT_TIMESTAMP`

---

## 5. Rencana & Roadmap Pipeline untuk AI Agent

Saat mengembangkan fitur baru atau mengedit file, ikuti pembagian tanggung jawab berikut:

### DAG 1: `dag_kompas_crawler` (Data Crawling & Staging)
1. **Target:** Menyelesaikan siklus crawling terjadwal.
2. **Tasks:**
   - `task_crawl_edukasi`: Crawling artikel berkala dari portal Kompas Edukasi.
   - `task_store_to_staging`: Ingestion data hasil scraping ke tabel `articles` / `raw_kompas_articles` di database `bronze` secara idempoten.

### DAG 2: `dag_nlp_transform_dwh` (Text Processing, NLP & DWH Loading)
1. **Target:** Ekstraksi analitik teks lanjutan dan pemodelan Star Schema.
2. **Tasks:**
   - `task_extract_staging`: Mengambil artikel mentah dari database `bronze` yang belum diproses.
   - `task_clean_text`: Lowercasing, pembersihan tanda baca/angka, stopwords removal, dan stemming Bahasa Indonesia menggunakan `Sastrawi`.
   - `task_run_lda`: Topic modeling menggunakan `scikit-learn` Latent Dirichlet Allocation (kluster isu beasiswa, literasi, fasilitas sekolah, prestasi).
   - `task_extract_ner_location`: Named Entity Recognition (NER) dengan `spaCy` untuk mendeteksi nama kota / provinsi di Indonesia.
   - `task_load_to_dwh`: Memuat data hasil analisis ke tabel dimensi dan fakta di database `gold`.

### Visualisasi: `Streamlit Dashboard`
1. **Interactive Choropleth Map**: Peta sebaran frekuensi berita isu pendidikan per provinsi di Indonesia.
2. **Donut Chart**: Persentase proporsi topik hasil LDA.
3. **Filter Bar**: Filter rentang tanggal dan kategori berita.

---

## 6. Aturan & Konvensi untuk AI Agent

1. **Idempotency Wajib**: Setiap task ingest atau transfer data harus aman dijalankan berulang kali tanpa membuat data ganda (`ON CONFLICT DO NOTHING` atau validasi `urlhash`).
2. **Modularitas Script**: Pisahkan logika bisnis komputasi berat (scraping, nlp, transform) ke dalam folder `dags/script/`, sedangkan file di root `dags/` hanya bertugas menyusun `DAG` dan `Operator` Airflow.
3. **Environment Separation**: Jangan mencampur tabel mentah dengan tabel analitik. Gunakan layer `bronze` untuk staging dan layer `gold` untuk Star Schema.
4. **Encoding & Text Format**: Pastikan seluruh manipulasi string teks bahasa Indonesia menggunakan encoding `UTF-8`.
