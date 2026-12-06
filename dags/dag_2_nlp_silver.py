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


# Mengambil data artikel mentah dari staging Bronze atau file articles.json
def run_extract_staging_bronze(**context):
    from script.preprocessing_2 import load_raw_articles
    articles = load_raw_articles()
    print(f"Berhasil mengekstrak {len(articles)} artikel dari staging Bronze.")
    context["ti"].xcom_push(key="staging_articles", value=articles)
    return len(articles)


# Membersihkan teks (stopwords & Sastrawi) serta mendeteksi topik & lokasi ke database Silver (Port 5002)
def run_clean_text_and_nlp_silver(**context):
    from script.preprocessing_2 import process_nlp_pipeline, save_cleaned_articles
    articles = context["ti"].xcom_pull(key="staging_articles", task_ids="task_extract_staging_bronze")
    if not articles:
        from script.preprocessing_2 import load_raw_articles
        articles = load_raw_articles()

    enriched_articles = process_nlp_pipeline(articles)
    save_cleaned_articles(enriched_articles)
    print(f"Berhasil memproses dan menyimpan {len(enriched_articles)} artikel ke layer Silver (Port 5002).")
    return len(enriched_articles)


with DAG(
    dag_id="dag_nlp_transform_silver",
    default_args=default_args,
    description="DAG 2: Preprocessing, Sastrawi Stemming, LDA & NER (Silver)",
    schedule="*/20 * * * *",
    #schedule="15 22 * * *",  # Berjalan otomatis setiap hari pukul 22:15 WIB (setelah Bronze)
    catchup=False,
    tags=["silver", "nlp", "dag2"],
) as dag:

    # Task 1: Ekstraksi dari Staging Bronze
    task_extract_staging_bronze = PythonOperator(
        task_id="task_extract_staging_bronze",
        python_callable=run_extract_staging_bronze,
    )

    # Task 2: NLP Preprocessing dan simpan ke database Silver
    task_clean_text_and_nlp_silver = PythonOperator(
        task_id="task_clean_text_and_nlp_silver",
        python_callable=run_clean_text_and_nlp_silver,
    )

    task_extract_staging_bronze >> task_clean_text_and_nlp_silver
