from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator

default_args = {
    "owner": "kelompok_2_bigdata",
    "depends_on_past": False,
    "start_date": datetime(2026, 11, 1),
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


# Mengambil artikel baru dari portal Kompas Edukasi (Q3: September - Desember) dan melewati URL yang sudah pernah di-crawl
def run_crawl_edukasi(**context):
    from script.main import get_index, get_page
    from script.preprocessing import get_existing_urls

    dag_conf = (context.get("dag_run").conf if context.get("dag_run") else None) or {}
    start_date = dag_conf.get("start_date")
    end_date = dag_conf.get("end_date")

    urls = get_index(start_date=start_date, end_date=end_date)
    existing_urls = get_existing_urls()
    new_urls = [u for u in urls if u not in existing_urls]

    print(f"Total URL: {len(urls)} | Dilewati: {len(urls) - len(new_urls)} | Baru: {len(new_urls)}")

    articles = []
    for url in new_urls:
        art = get_page(url)
        if art:
            articles.append(art)

    context["ti"].xcom_push(key="raw_articles", value=articles)
    print(f"Selesai mengambil {len(articles)} artikel baru dari portal Kompas.")
    return len(articles)


# Memasukkan artikel baru ke file JSON dan menyinkronkan ke PostgreSQL Bronze tanpa menimpa data lama
def run_store_to_staging_bronze(**context):
    import json
    from script.preprocessing import OUTPUT_FILE, preprocess_articles, save_articles, save_to_staging_db

    articles = context["ti"].xcom_pull(key="raw_articles", task_ids="task_crawl_edukasi")
    if articles:
        cleaned = preprocess_articles(articles)
        save_articles(cleaned)
        print(f"Selesai menambahkan {len(cleaned)} artikel baru ke staging Bronze (Port 5001).")
        return len(cleaned)

    print("Tidak ada artikel baru dari web. Menyinkronkan data yang ada di articles.json ke Bronze...")
    if OUTPUT_FILE.exists():
        with open(OUTPUT_FILE, "r", encoding="utf-8") as file:
            existing_articles = json.load(file)
        if existing_articles:
            save_to_staging_db(existing_articles)
            return len(existing_articles)
    return 0


with DAG(
    dag_id="dag_kompas_crawler_bronze",
    default_args=default_args,
    description="DAG 1: Data Crawling & Ingestion (Bronze)",
    schedule="*/15 * * * *",  # Berjalan otomatis setiap hari pukul 22:00 WIB
    catchup=False,
    tags=["bronze", "crawling", "dag1"],
) as dag:

    # Task 1: Crawling artikel Kompas Edukasi
    task_crawl_edukasi = PythonOperator(
        task_id="task_crawl_edukasi",
        python_callable=run_crawl_edukasi,
    )

    # Task 2: Simpan data mentah ke PostgreSQL Bronze
    task_store_to_staging_bronze = PythonOperator(
        task_id="task_store_to_staging_bronze",
        python_callable=run_store_to_staging_bronze,
    )

    task_crawl_edukasi >> task_store_to_staging_bronze
