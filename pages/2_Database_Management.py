
import os

import psycopg2
import streamlit as st

from dotenv import load_dotenv
from psycopg2 import sql


# Load environment variables
load_dotenv()


# Page configuration
st.set_page_config(
    page_title="Database Management",
    page_icon="🗄️",
    layout="wide"
)


# Database connection
# Database connection
def get_connection():

    app_db_user = os.getenv("APP_DB_USER")
    app_db_password = os.getenv("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError("APP_DB_USER or APP_DB_PASSWORD is missing from .env.")

    return psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user=app_db_user,
        password=app_db_password,
        port=5432
    )


# Get all database tables
def get_tables():

    connection = get_connection()

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """)

        tables = [row[0] for row in cursor.fetchall()]

        cursor.close()

        return tables

    finally:
        connection.close()


# Get table schema
def get_table_schema(table_name):

    connection = get_connection()

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                column_name,
                data_type,
                is_nullable,
                column_default
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
            ORDER BY ordinal_position;
        """, (table_name,))

        columns = cursor.fetchall()

        cursor.execute("""
            SELECT
                kcu.column_name,
                tc.constraint_type
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.table_schema = kcu.table_schema
             AND tc.table_name = kcu.table_name
            WHERE tc.table_schema = 'public'
              AND tc.table_name = %s
              AND tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE');
        """, (table_name,))

        constraints = cursor.fetchall()

        cursor.close()

        return columns, constraints

    finally:
        connection.close()


# Preview table records
def get_table_data(table_name):

    connection = get_connection()

    try:

        cursor = connection.cursor()

        query = sql.SQL(
            "SELECT * FROM {} LIMIT 50"
        ).format(sql.Identifier(table_name))

        cursor.execute(query)

        columns = [description[0] for description in cursor.description]

        records = cursor.fetchall()

        cursor.close()

        return columns, records

    finally:
        connection.close()


# Get foreign key relationships
def get_relationships():

    connection = get_connection()

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                tc.table_name AS source_table,
                kcu.column_name AS source_column,
                ccu.table_name AS target_table,
                ccu.column_name AS target_column
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage AS ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = 'public'
            ORDER BY source_table, source_column;
        """)

        relationships = cursor.fetchall()

        cursor.close()

        return relationships

    finally:
        connection.close()


# Page heading
st.title("🗄️ Database Management")

st.write(
    "Explore your PostgreSQL database, inspect table structures, "
    "preview records and understand table relationships."
)

st.divider()


# Database overview
st.subheader("Database Overview")

try:

    tables = get_tables()

    connection = get_connection()

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE';
        """)

        table_count = cursor.fetchone()[0]

        cursor.close()

    finally:
        connection.close()

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Database", "indie_game_tracker_db")

    with col2:
        st.metric("Total Tables", table_count)

except Exception as error:

    st.error(f"Could not connect to database: {error}")
    st.stop()


st.divider()


# Table Explorer
st.subheader("📋 Table Explorer")

if tables:

    selected_table = st.selectbox(
        "Select a table to explore:",
        tables
    )

    st.caption(f"Selected table: {selected_table}")


    # Schema Viewer
    st.subheader("🔍 Table Structure")

    try:

        columns, constraints = get_table_schema(selected_table)

        constraint_map = {}

        for column_name, constraint_type in constraints:

            if column_name not in constraint_map:
                constraint_map[column_name] = []

            constraint_map[column_name].append(constraint_type)

        schema_data = []

        for column in columns:

            column_name = column[0]
            data_type = column[1]
            nullable = column[2]
            default = column[3]

            schema_data.append({
                "Column Name": column_name,
                "Data Type": data_type,
                "Nullable": nullable,
                "Default Value": default,
                "Constraints": ", ".join(
                    constraint_map.get(column_name, [])
                ) or "None"
            })

        st.dataframe(
            schema_data,
            use_container_width=True,
            hide_index=True
        )

    except Exception as error:

        st.error(f"Could not load table structure: {error}")


    st.divider()


    # Data Preview
    st.subheader("📊 Data Preview")

    try:

        data_columns, records = get_table_data(selected_table)

        if records:

            st.caption("Showing up to 50 records.")

            st.dataframe(
                [
                    dict(zip(data_columns, record))
                    for record in records
                ],
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info("This table currently contains no records.")

    except Exception as error:

        st.error(f"Could not load table data: {error}")


else:

    st.info("No database tables were found.")


st.divider()


# Relationship Viewer
st.subheader("🔗 Table Relationships")

try:

    relationships = get_relationships()

    if relationships:

        for source_table, source_column, target_table, target_column in relationships:

            st.markdown(
                f"**{source_table}.{source_column}** "
                f"→ **{target_table}.{target_column}**"
            )

    else:

        st.info(
            "No foreign key relationships were found in the database."
        )

except Exception as error:

    st.error(f"Could not load relationships: {error}")


st.divider()

st.caption(
    "🔒 Read-only database explorer. "
    "No database modification operations are available on this page."
)
