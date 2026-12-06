-- Skema Silver Layer (Silver Database - Port 5002)
-- Sesuai Medallion Architecture: Menampung data bersih hasil NLP (Topic LDA & NER Location) berbentuk flat table

DROP TABLE IF EXISTS cleaned_articles CASCADE;

CREATE TABLE cleaned_articles (
    id SERIAL PRIMARY KEY,
    urlhash VARCHAR(64) UNIQUE NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    published_date TEXT,
    parsed_date DATE,
    author TEXT,
    tags TEXT,
    clean_text TEXT,
    topic VARCHAR(100),
    location_province VARCHAR(100),
    word_count INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
