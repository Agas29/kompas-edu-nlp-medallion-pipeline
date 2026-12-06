-- Skema Data Warehouse Star Schema (Gold Database - Port 5003)
-- Sesuai Slide 6 & Slide 7 PPT: Memisahkan dimensi waktu, topik, lokasi, dan penulis

DROP TABLE IF EXISTS fact_articles CASCADE;
DROP TABLE IF EXISTS dim_time CASCADE;
DROP TABLE IF EXISTS dim_topic CASCADE;
DROP TABLE IF EXISTS dim_location CASCADE;
DROP TABLE IF EXISTS dim_author CASCADE;

-- 1. Dimensi Waktu
CREATE TABLE dim_time (
    time_id SERIAL PRIMARY KEY,
    date_actual DATE UNIQUE NOT NULL,
    day INT NOT NULL,
    month INT NOT NULL,
    month_name VARCHAR(20) NOT NULL,
    year INT NOT NULL,
    quarter INT NOT NULL
);

-- 2. Dimensi Topik (Kluster LDA)
CREATE TABLE dim_topic (
    topic_id SERIAL PRIMARY KEY,
    topic_name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT
);

-- 3. Dimensi Lokasi (Provinsi Hasil NER / Geo-parsing)
CREATE TABLE dim_location (
    location_id SERIAL PRIMARY KEY,
    province_name VARCHAR(100) UNIQUE NOT NULL
);

-- 4. Dimensi Penulis
CREATE TABLE dim_author (
    author_id SERIAL PRIMARY KEY,
    author_name VARCHAR(255) UNIQUE NOT NULL
);

-- 5. Tabel Fakta Artikel
CREATE TABLE fact_articles (
    fact_id SERIAL PRIMARY KEY,
    urlhash VARCHAR(64) UNIQUE NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    time_id INT REFERENCES dim_time(time_id),
    topic_id INT REFERENCES dim_topic(topic_id),
    location_id INT REFERENCES dim_location(location_id),
    author_id INT REFERENCES dim_author(author_id),
    clean_text TEXT,
    word_count INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
