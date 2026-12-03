
import os

import psycopg2
import streamlit as st

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel

from clarification import check_ambiguity


# SQL response structure
class SQLResult(BaseModel):
    interpreted_request: str
    sql: str


# Load environment variables
load_dotenv()

st.set_page_config(
    page_title="Text-to-SQL App",
    page_icon="🔎"
)


# Initialize session state
if "pending_question" not in st.session_state:
    st.session_state.pending_question = None

if "follow_up" not in st.session_state:
    st.session_state.follow_up = None

if "clarification_id" not in st.session_state:
    st.session_state.clarification_id = 0

if "last_result" not in st.session_state:
    st.session_state.last_result = None

if "app_error" not in st.session_state:
    st.session_state.app_error = None


# Main Text-to-SQL function
def run_question(question):

    api_key = os.getenv("GEMINI_API_KEY")
    db_password = os.getenv("DB_PASSWORD")

    if not api_key or not db_password:
        raise ValueError(
            "Missing GEMINI_API_KEY or DB_PASSWORD in .env."
        )

    connection = None
    cursor = None

    try:

        # Connect to PostgreSQL
        connection = psycopg2.connect(
            host="localhost",
            database="indie_game_tracker_db",
            user="postgres",
            password=db_password,
            port=5432
        )

        cursor = connection.cursor()

        # Extract database schema
        cursor.execute("""
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position;
        """)

        schema_rows = cursor.fetchall()

        schema = "\n".join(
            f"Table: {table}, Column: {column}, Type: {data_type}"
            for table, column, data_type in schema_rows
        )

        # STEP 1: Check ambiguity
        ambiguity_result = check_ambiguity(question, schema)

        if ambiguity_result["is_ambiguous"]:

            follow_up = ambiguity_result.get(
                "clarification_question"
            )

            if not follow_up:
                raise ValueError(
                    "The clarification engine did not provide a question."
                )

            return {
                "kind": "clarification",
                "follow_up": follow_up
            }

        # STEP 2: Generate SQL
        client = genai.Client(api_key=api_key)

        prompt = f"""
You are a Text-to-SQL assistant for a PostgreSQL database.

Database schema:
{schema}

User question:
{question}

The question has already passed the ambiguity detection stage.
Your task is ONLY to generate the SQL query.

Rules:
1. Use only the exact tables and columns in the schema.
2. Generate only one read-only SELECT query.
3. For game questions, join bug_reports.game_id to games.game_id.
4. For tester questions, join bug_reports.tester_id to testers.tester_id.
5. Compare text without regard to capitalization when appropriate.
6. Never generate SQL that changes data or the database.
7. Do not generate multiple SQL statements.

Return JSON with exactly these fields:
- interpreted_request: a short restatement of the request
- sql: the SQL SELECT query
"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )

        result = SQLResult.model_validate_json(response.text)

        if not result.sql:
            raise ValueError("The AI did not provide a SQL query.")

        sql = result.sql.strip()

        if sql.endswith(";"):
            sql = sql[:-1].strip()

        # Basic SQL safety check
        first_word = sql.split(maxsplit=1)[0].lower() if sql else ""

        if first_word != "select" or ";" in sql:
            raise ValueError("Only one SELECT query is allowed.")

        # STEP 3: Execute SQL in a read-only transaction
        connection.rollback()
        connection.set_session(readonly=True)

        cursor.execute(sql)

        columns = [
            description[0]
            for description in cursor.description
        ]

        rows = cursor.fetchmany(50)

        return {
            "kind": "answer",
            "interpreted_request": result.interpreted_request,
            "sql": sql,
            "columns": columns,
            "rows": [
                dict(zip(columns, row))
                for row in rows
            ]
        }

    finally:

        if cursor is not None:
            cursor.close()

        if connection is not None:
            connection.close()


# Streamlit interface
st.title("Text-to-SQL Assistant")

st.write(
    "Ask a question about the data in your PostgreSQL database."
)


# Original question form
with st.form("question_form"):

    question = st.text_input(
        "Your question",
        placeholder="For example: Which game has the most open critical bugs?"
    )

    ask_clicked = st.form_submit_button("Ask")


if ask_clicked:

    st.session_state.app_error = None
    st.session_state.last_result = None
    st.session_state.pending_question = None
    st.session_state.follow_up = None

    if not question.strip():

        st.warning("Type a question first.")

    else:

        try:

            with st.spinner("Working on your question..."):
                result = run_question(question)

            if result["kind"] == "clarification":

                st.session_state.pending_question = question
                st.session_state.follow_up = result["follow_up"]
                st.session_state.clarification_id += 1

            else:

                st.session_state.last_result = result

        except Exception as error:

            st.session_state.app_error = str(error)


# Clarification form
if st.session_state.pending_question:

    st.info(
        st.session_state.follow_up
        or "Please clarify your question."
    )

    answer_key = (
        f"follow_up_answer_{st.session_state.clarification_id}"
    )

    with st.form("follow_up_form"):

        follow_up_answer = st.text_input(
            "Your answer",
            placeholder="Enter your clarification",
            key=answer_key
        )

        continue_clicked = st.form_submit_button("Continue")

    if continue_clicked:

        st.session_state.app_error = None

        if not follow_up_answer.strip():

            st.warning(
                "Type an answer to the follow-up question."
            )

        else:

            combined_question = (
                f"Original question: "
                f"{st.session_state.pending_question}\n"
                f"Clarification: {follow_up_answer}"
            )

            try:

                with st.spinner("Continuing..."):
                    result = run_question(combined_question)

                if result["kind"] == "clarification":

                    st.session_state.pending_question = combined_question
                    st.session_state.follow_up = result["follow_up"]
                    st.session_state.clarification_id += 1
                    st.session_state.last_result = None

                else:

                    st.session_state.pending_question = None
                    st.session_state.follow_up = None
                    st.session_state.last_result = result

            except Exception as error:

                st.session_state.app_error = str(error)


# Display errors
if st.session_state.app_error:

    st.error(st.session_state.app_error)


# Display SQL results
if st.session_state.last_result:

    result = st.session_state.last_result

    st.write(
        "**Interpreted request:**",
        result["interpreted_request"]
    )

    st.write("**SQL:**")

    st.code(
        result["sql"],
        language="sql"
    )

    if result["rows"]:

        st.write("**Results** (showing up to 50 rows):")

        st.dataframe(
            result["rows"],
            width="stretch"
        )

    else:

        st.info(
            "The query ran successfully and returned no rows."
        )
