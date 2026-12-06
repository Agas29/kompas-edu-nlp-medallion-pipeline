-- Skema Staging Layer (Bronze Database - Port 5001)
-- Sesuai Slide 5: tabel raw_kompas_articles untuk menampung artikel mentah secara idempoten

DROP TABLE IF EXISTS raw_kompas_articles CASCADE;
DROP TABLE IF EXISTS articles CASCADE;

CREATE TABLE raw_kompas_articles (
    id SERIAL PRIMARY KEY,
    urlhash VARCHAR(64) UNIQUE NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    published_date TEXT,
    author TEXT,
    tags TEXT,
    content TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Alias view agar kompatibel dengan query legacy
CREATE OR REPLACE VIEW articles AS SELECT * FROM raw_kompas_articles;
