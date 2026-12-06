-- Script SQL untuk Mengosongkan Seluruh Database (Bronze, Silver, Gold)
-- Jalankan sesuai koneksi database masing-masing di DBeaver:

-- 1. Jalankan di Database BRONZE (Port 5001):
-- TRUNCATE TABLE raw_kompas_articles RESTART IDENTITY CASCADE;

-- 2. Jalankan di Database SILVER (Port 5002):
-- TRUNCATE TABLE cleaned_articles RESTART IDENTITY CASCADE;

-- 3. Jalankan di Database GOLD (Port 5003):
-- TRUNCATE TABLE fact_articles, dim_time, dim_topic, dim_location, dim_author RESTART IDENTITY CASCADE;

-- Query
-- python "D:\Code\Python\C01 - Big Data\F02 - Data_Crawling_Kompas\dags\script\reset_database.py"