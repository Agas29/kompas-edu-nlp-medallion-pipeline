-- Minimalist PostgreSQL Schema: Kompas Education NLP (LDA) x Geo-Parsing x Time (Sep-Dec)

CREATE TABLE IF NOT EXISTS kompas_edu_analytics (
    id SERIAL PRIMARY KEY,
    urlhash VARCHAR(64) UNIQUE NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    clean_text TEXT,
    author TEXT,
    tags TEXT,
    published_date_raw TEXT,
    published_date DATE NOT NULL CHECK (EXTRACT(MONTH FROM published_date) BETWEEN 9 AND 12),
    published_year INT NOT NULL,
    published_month INT NOT NULL CHECK (published_month BETWEEN 9 AND 12),

    -- LDA Topic Modeling (Gensim optimal K via Cv Coherence)
    lda_optimal_k INT,
    lda_coherence_cv DOUBLE PRECISION,
    lda_topic_id INT,
    lda_topic_label VARCHAR(120),
    lda_topic_keywords TEXT,
    lda_topic_prob DOUBLE PRECISION,

    -- Geo-Parsing with Jakarta Anti-Bias
    location_province VARCHAR(100) NOT NULL DEFAULT 'Nasional / Tidak Terdeteksi',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    matched_locations TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_kompas_edu_pub_date ON kompas_edu_analytics (published_date);
CREATE INDEX IF NOT EXISTS idx_kompas_edu_month ON kompas_edu_analytics (published_month);
CREATE INDEX IF NOT EXISTS idx_kompas_edu_topic ON kompas_edu_analytics (lda_topic_id, lda_topic_label);
CREATE INDEX IF NOT EXISTS idx_kompas_edu_province ON kompas_edu_analytics (location_province);

-- Analytical View: Topic x Location x Month (Sep-Dec)
CREATE OR REPLACE VIEW vw_topic_location_time_q3q4 AS
SELECT
    published_year,
    published_month,
    lda_topic_id,
    lda_topic_label,
    location_province,
    latitude,
    longitude,
    COUNT(*) AS article_count
FROM kompas_edu_analytics
WHERE published_month BETWEEN 9 AND 12
GROUP BY
    published_year,
    published_month,
    lda_topic_id,
    lda_topic_label,
    location_province,
    latitude,
    longitude;
