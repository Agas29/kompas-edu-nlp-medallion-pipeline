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


# Memuat data hasil analisis dari database Silver ke Star Schema (Fakta & Dimensi) di database Gold (Port 5003)
def run_load_to_dwh_gold(**context):
    from script.load_dwh import fetch_silver_data, load_to_dwh_gold
    articles = fetch_silver_data()
    load_to_dwh_gold(articles)
    print(f"Berhasil memuat {len(articles)} artikel ke Star Schema Data Warehouse Gold (Port 5003).")
    return len(articles)


with DAG(
    dag_id="dag_load_dwh_gold",
    default_args=default_args,
    description="DAG 3: Star Schema Data Warehouse Loader (Gold)",
    schedule="*/25 * * * *",
    #schedule="30 22 * * *",  # Berjalan otomatis setiap hari pukul 22:30 WIB (setelah Silver)
    catchup=False,
    tags=["gold", "dwh", "star-schema", "dag3"],
) as dag:

    # Task 1: Load data dari Silver ke Gold Star Schema
    task_load_to_dwh_gold = PythonOperator(
        task_id="task_load_to_dwh_gold",
        python_callable=run_load_to_dwh_gold,
    )
