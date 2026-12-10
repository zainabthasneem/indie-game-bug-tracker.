import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()
def get_config_value(name):
    value = os.getenv(name)

    if value:
        return value

    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:
        return None

def get_db_connection():
    database_url = get_config_value("DATABASE_URL")

    # Hosted database: Neon
    if database_url:
        return psycopg2.connect(
            database_url,
            sslmode="require"
        )

    # Local database: Codespaces PostgreSQL
    app_db_user = get_config_value("APP_DB_USER")
    app_db_password = get_config_value("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError(
            "Missing DATABASE_URL or local database credentials."
        )

    return psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user=app_db_user,
        password=app_db_password,
        port=5432
    )
