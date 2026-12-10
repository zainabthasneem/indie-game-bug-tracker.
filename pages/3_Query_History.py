
import os

import psycopg2
import streamlit as st


from dotenv import load_dotenv


# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Query History",
    page_icon="📜",
    layout="wide"
)


def get_query_history():

    app_db_user = os.getenv("APP_DB_USER")
    app_db_password = os.getenv("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError("APP_DB_USER or APP_DB_PASSWORD is missing from .env.")

    connection = psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user=app_db_user,
        password=app_db_password,
        port=5432
    )

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                history_id,
                question,
                interpreted_request,
                sql_query,
                execution_status,
                error_message,
                created_at
            FROM query_history
            ORDER BY created_at DESC
            LIMIT 50;
        """)

        columns = [description[0] for description in cursor.description]

        records = cursor.fetchall()

        history = [
            dict(zip(columns, record))
            for record in records
        ]

        cursor.close()

        return history

    finally:
        connection.close()


# Page heading
st.title("📜 Query History")

st.write(
    "View your previous questions, generated SQL queries, "
    "and their execution status."
)

st.divider()


# Refresh button
if st.button("🔄 Refresh Query History"):
    st.rerun()


# Display query history
try:

    history_records = get_query_history()

    if history_records:

        st.caption(f"Showing {len(history_records)} recent queries.")

        for record in history_records:

            status = record["execution_status"]

            if status == "success":
                status_icon = "✅"
            else:
                status_icon = "❌"

            created_at = record["created_at"]

            if created_at:
                formatted_date = created_at.strftime(
                    "%d %b %Y, %I:%M %p"
                )
            else:
                formatted_date = "Date unavailable"

            with st.expander(
                f"{status_icon} {record['question']} "
                f"— {formatted_date}"
            ):

                st.write("**Interpreted Request:**")

                st.write(
                    record["interpreted_request"] or "Not available"
                )

                st.write("**SQL Query:**")

                if record["sql_query"]:

                    st.code(
                        record["sql_query"],
                        language="sql"
                    )

                else:
                    st.info("No SQL query was generated.")

                st.write("**Execution Status:**", status)

                if record["error_message"]:
                    st.error(record["error_message"])

    else:

        st.info("No previous queries found.")

except Exception as error:

    st.error(f"Could not load Query History: {error}")
