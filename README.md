# 🎓 Big Data Analytics: Portal Berita Kompas Edukasi

Pipeline Big Data & NLP end-to-end untuk mengumpulkan berita **Kompas Edukasi** (`edukasi.kompas.com`) pada periode **September–Desember**, melakukan pemodelan topik otomatis dengan **LDA**, ekstraksi wilayah otomatis dengan **NER & Geo-Parsing (Jakarta Anti-Bias)**, penyimpanan berlapis (**Medallion Architecture**: Bronze $\rightarrow$ Silver $\rightarrow$ Gold), orkestrasi **Apache Airflow**, dan visualisasi interaktif menggunakan **NiceGUI**.

---

## 🏗️ Arsitektur & Alur Data

```text
Kompas Edukasi (Sep–Des)
        │
        ▼
[Stage 1: Bronze (Port 5001)]  ── Crawling & staging mentah (dags/script/main.py, preprocessing.py)
        │
        ▼
[Stage 2: Silver (Port 5002)]  ── Sastrawi + LDA otomatis + spaCy NER & Geo-Parsing (dags/script/preprocessing_2.py)
        │
        ▼
[Stage 3: Gold   (Port 5003)]  ── Data Warehouse Star Schema (dags/script/load_dwh.py)
        │
        ▼
[Stage 4: Dashboard NiceGUI]   ── Peta sebaran, donut LDA, ranking provinsi, kalender crawl (app.py)
```

> **Jalur Alternatif Minimalis (Standalone):**  
> Tersedia [`pipeline.py`](pipeline.py) + [`schema.sql`](schema.sql) untuk eksekusi langsung dalam 1 script menggunakan **Gensim LDA** (seleksi $K$ optimal via *$C_v$ Coherence*) + **Geo-Parsing Jakarta Anti-Bias** + filter eksplisit **September–Desember**.

---

## 📂 Struktur Direktori

```text
F02 - Data_Crawling_Kompas/
├── README.md                       # Dokumentasi utama proyek
├── .env                            # Konfigurasi Airflow & _PIP_ADDITIONAL_REQUIREMENTS
├── docker-compose.yaml             # Service Apache Airflow (UI di port 8088)
├── app.py                          # Dashboard interaktif NiceGUI (port 8501)
├── pipeline.py                     # Standalone pipeline: Gensim LDA (Cv) + Jakarta Anti-Bias Geo-Parsing
├── schema.sql                      # Skema tabel tunggal & view analitik untuk pipeline.py
│
├── dags/
│   ├── dag_1_crawler_bronze.py     # DAG 1: Crawling Q3/Q4 (Sep–Des) ke Bronze
│   ├── dag_2_nlp_silver.py         # DAG 2: Preprocessing, LDA & NER/Geo-Parsing ke Silver
│   ├── dag_3_dwh_gold.py           # DAG 3: Loader Star Schema ke Gold
│   └── script/
│       ├── main.py                 # Web crawler Kompas Edukasi (Sep–Des)
│       ├── preprocessing.py        # Cleaning awal & ingest idempoten ke Bronze
│       ├── preprocessing_2.py      # Sastrawi + LDA otomatis + spaCy NER/GeoPy + Jakarta Anti-Bias
│       ├── load_dwh.py             # ETL Silver -> Gold Star Schema (upsert)
│       └── reset_database.py       # Utilitas reset seluruh DB & cache JSON
│
└── db/
    ├── docker-compose.yaml         # 3 container PostgreSQL: Bronze (5001), Silver (5002), Gold (5003)
    ├── create_table_articles.sql   # DDL Bronze (raw_kompas_articles)
    ├── create_table_silver.sql     # DDL Silver (cleaned_articles)
    ├── create_star_schema.sql      # DDL Gold (fact_articles & 4 tabel dimensi)
    └── reset_all.sql               # Script SQL truncate semua layer
```

---

## ⚙️ Metode Otomatisasi NLP & Geo-Parsing

Semua pelabelan dilakukan **otomatis tanpa kategori manual**:

1. **Preprocessing Teks Bahasa Indonesia**:
   - Penghapusan dateline (`JAKARTA, KOMPAS.com -`) dan *year-end recap noise* (`kaleidoskop`, `kilas balik`, `terpopuler`, dsb.).
   - Stopwords removal + stemming kata dasar dengan **PySastrawi**.
2. **Topic Modeling (LDA)**:
   - **Airflow / Silver (`preprocessing_2.py`)**: `scikit-learn` `LatentDirichletAllocation` dengan pelabelan otomatis dari top-3 kata kunci kluster.
   - **Standalone (`pipeline.py`)**: `gensim` `LdaModel` dengan pemilihan jumlah topik optimal $K \in \{3..7\}$ via **$C_v$ Coherence Score** dan ekstraksi topik dominan (`argmax`).
3. **NER & Geo-Parsing (Jakarta Anti-Bias)**:
   - **spaCy (`xx_ent_wiki_sm`) + `EntityRuler` + GeoPy Nominatim** (dengan cache lokal & normalisasi 38 provinsi Indonesia).
   - **Jakarta Anti-Bias**: Menghapus dateline awal, menyaring penyebutan Jakarta di sekitar konteks institusi/redaksi pusat (`kementerian`, `istana`, `dpr`, `redaksi`, dsb.), dan menerapkan **non-capital priority** (memprioritaskan provinsi daerah non-DKI Jakarta jika muncul bersamaan).
4. **Filter Waktu (Sep–Des)**:
   - Crawling dan analitik difokuskan pada rentang **September–Desember** (`9 <= month <= 12`).

---

## 🗄️ Konfigurasi Database Multi-Tier

| Layer | Database | Port | User | Password | Skema DDL |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Bronze (L1)** | `bronze` | `5001` | `l1` | `l1admin` | `db/create_table_articles.sql` |
| **Silver (L2)** | `silver` | `5002` | `l2` | `l2admin` | `db/create_table_silver.sql` |
| **Gold (L3)** | `gold` | `5003` | `l3` | `l3admin` | `db/create_star_schema.sql` |

---

## 🚀 Cara Menjalankan

### 1. Persiapan Environment (`conda data-science`)
```powershell
conda activate data-science
pip install nicegui plotly pandas numpy beautifulsoup4 requests PySastrawi scikit-learn gensim spacy geopy psycopg2-binary
python -m spacy download xx_ent_wiki_sm
```

### 2. Nyalakan Database Medallion (Docker)
```powershell
cd "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas\db"
docker compose up -d
```
*(Jalankan file DDL pada tabel di atas di DBeaver / psql jika database masih kosong.)*

### 3. Jalankan Pipeline

**Opsi A — Pipeline Medallion (Manual / Lokal):**
```powershell
cd "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas"
python dags\script\main.py             # 1. Crawling Sep–Des -> Bronze
python dags\script\preprocessing_2.py  # 2. Sastrawi + LDA + NER/Geo -> Silver
python dags\script\load_dwh.py         # 3. Star Schema -> Gold
```

**Opsi B — Orkestrasi via Apache Airflow:**
```powershell
cd "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas"
docker compose up -d
```
Buka Airflow UI di `http://localhost:8088` (`airflow` / `airflow`), lalu jalankan berurutan:
1. `dag_kompas_crawler_bronze`
2. `dag_nlp_transform_silver`
3. `dag_load_dwh_gold`

**Opsi C — Standalone Minimalist Pipeline (Gensim LDA + $C_v$ Coherence):**
```powershell
cd "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas"
python pipeline.py
```

### 4. Jalankan Dashboard NiceGUI
```powershell
cd "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas"
python app.py
```
Buka browser di **`http://localhost:8501`**.

---

## 🧹 Reset Data
Untuk mengosongkan seluruh tabel Bronze, Silver, Gold, dan cache JSON lokal:
```powershell
python dags\script\reset_database.py
```
