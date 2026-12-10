import os

import psycopg2
from dotenv import load_dotenv


load_dotenv()

DB_NAME = "indie_game_tracker_db"
DB_PASSWORD = os.getenv("DB_PASSWORD")

if not DB_PASSWORD:
    raise SystemExit("DB_PASSWORD is missing from .env")


def connect(database_name):
    return psycopg2.connect(
        host="localhost",
        database=database_name,
        user="postgres",
        password=DB_PASSWORD,
        port=5432
    )


# Create the new database if it doesn't exist yet.
admin_connection = connect("postgres")
admin_connection.autocommit = True

with admin_connection.cursor() as cursor:
    cursor.execute(
        "SELECT 1 FROM pg_database WHERE datname = %s",
        (DB_NAME,)
    )

    if cursor.fetchone() is None:
        cursor.execute(f'CREATE DATABASE "{DB_NAME}"')
        print(f"Created database: {DB_NAME}")
    else:
        print(f"Database already exists: {DB_NAME}")

admin_connection.close()


# Create the tables and a few fictional sample records.
connection = connect(DB_NAME)

try:
    with connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS games (
                    game_id SERIAL PRIMARY KEY,
                    title VARCHAR(100) NOT NULL UNIQUE,
                    genre VARCHAR(50) NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS testers (
                    tester_id SERIAL PRIMARY KEY,
                    tester_name VARCHAR(100) NOT NULL,
                    email VARCHAR(150) NOT NULL UNIQUE,
                    platform VARCHAR(50) NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bug_reports (
                    bug_id SERIAL PRIMARY KEY,
                    game_id INTEGER NOT NULL REFERENCES games(game_id),
                    tester_id INTEGER NOT NULL REFERENCES testers(tester_id),
                    game_version VARCHAR(30) NOT NULL,
                    title VARCHAR(150) NOT NULL,
                    description TEXT,
                    severity VARCHAR(20) NOT NULL
                        CHECK (severity IN ('low', 'medium', 'high', 'critical')),
                    status VARCHAR(20) NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'in_progress', 'resolved')),
                    reported_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TIMESTAMP,
                    UNIQUE (game_id, tester_id, game_version, title)
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS query_history (
                    history_id BIGSERIAL PRIMARY KEY,
                    question TEXT NOT NULL,
                    interpreted_request TEXT,
                    sql_query TEXT,
                    execution_status VARCHAR(20) NOT NULL,
                    error_message TEXT,
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                );
            """)

            cursor.execute("""
                GRANT SELECT, INSERT ON TABLE query_history TO textsql_user;
            """)

            cursor.execute("""
                GRANT USAGE, SELECT ON SEQUENCE query_history_history_id_seq TO textsql_user;
            """)
            cursor.execute("""
                INSERT INTO games (title, genre)
                VALUES
                    ('Pixel Quest', 'Platformer'),
                    ('Starship Tactics', 'Strategy')
                ON CONFLICT (title) DO NOTHING;
            """)

            cursor.execute("""
                INSERT INTO testers (tester_name, email, platform)
                VALUES
                    ('Maya Chen', 'maya@example.com', 'Windows'),
                    ('Leo Park', 'leo@example.com', 'macOS')
                ON CONFLICT (email) DO NOTHING;
            """)

            sample_reports = [
                (
                    "Pixel Quest", "maya@example.com", "0.9.2",
                    "Character falls through bridge",
                    "The character falls through the bridge near the first checkpoint.",
                    "critical", "open"
                ),
                (
                    "Pixel Quest", "leo@example.com", "0.9.2",
                    "Music volume too low",
                    "Background music is difficult to hear during gameplay.",
                    "low", "open"
                ),
                (
                    "Starship Tactics", "maya@example.com", "1.1.0",
                    "Game freezes after boss fight",
                    "The game stops responding after the final boss encounter.",
                    "high", "in_progress"
                ),
            ]

            for report in sample_reports:
                game_title, tester_email = report[0], report[1]

                cursor.execute(
                    "SELECT game_id FROM games WHERE title = %s",
                    (game_title,)
                )
                game_id = cursor.fetchone()[0]

                cursor.execute(
                    "SELECT tester_id FROM testers WHERE email = %s",
                    (tester_email,)
                )
                tester_id = cursor.fetchone()[0]

                cursor.execute("""
                    INSERT INTO bug_reports (
                        game_id, tester_id, game_version, title,
                        description, severity, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (game_id, tester_id, game_version, title)
                    DO NOTHING;
                """, (game_id, tester_id, *report[2:]))

    print("Game tracker tables and sample records are ready.")

finally:
    connection.close()