import os

import psycopg2
import streamlit as st
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel


class ClarificationResult(BaseModel):
    needs_clarification: bool
    interpreted_request: str
    follow_up_question: str | None
    sql: str | None = None


load_dotenv()
st.set_page_config(page_title="Text-to-SQL App", page_icon="🔎")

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


def run_question(question):
    api_key = os.getenv("GEMINI_API_KEY")
    db_password = os.getenv("DB_PASSWORD")

    if not api_key or not db_password:
        raise ValueError("Missing GEMINI_API_KEY or DB_PASSWORD in .env.")

    connection = None
    cursor = None

    try:
        connection = psycopg2.connect(
            host="localhost",
            database="indie_game_tracker_db",
            user="postgres",
            password=db_password,
            port=5432
        )
        cursor = connection.cursor()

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

        client = genai.Client(api_key=api_key)

        prompt = f"""
        You help answer questions about this PostgreSQL database.

        Database schema:
        {schema}

        User question and any clarification:
        {question}

        Decide whether the request is clear enough to answer.

        Return JSON with these fields:
        - needs_clarification: true or false
        - interpreted_request: a short restatement of the request
        - follow_up_question: one question if unclear, otherwise null
        - sql: one read-only SELECT query if clear, otherwise null
        Use only the exact tables and columns shown in the schema.
        Compare text without regard to capitalization when appropriate.
        For game questions, join bug_reports.game_id to games.game_id.
        For tester questions, join bug_reports.tester_id to testers.tester_id.
        Generate only one SELECT query. Never generate SQL that changes
        data or the database. Do not generate SQL if clarification is needed.
        """

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )

        result = ClarificationResult.model_validate_json(response.text)

        if result.needs_clarification:
            return {
                "kind": "clarification",
                "follow_up": result.follow_up_question
            }

        if not result.sql:
            raise ValueError("The AI did not provide a SQL query.")

        sql = result.sql.strip()
        if sql.endswith(";"):
            sql = sql[:-1].strip()

        first_word = sql.split(maxsplit=1)[0].lower() if sql else ""

        if first_word != "select" or ";" in sql:
            raise ValueError("Only one SELECT query is allowed.")

        # Run the query in a read-only transaction.
        connection.rollback()
        connection.set_session(readonly=True)
        cursor.execute(sql)

        columns = [description[0] for description in cursor.description]
        rows = cursor.fetchmany(50)

        return {
            "kind": "answer",
            "interpreted_request": result.interpreted_request,
            "sql": sql,
            "columns": columns,
            "rows": [dict(zip(columns, row)) for row in rows]
        }

    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


st.title("Text-to-SQL Assistant")
st.write("Ask a question about the data in your PostgreSQL database.")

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


if st.session_state.pending_question:
    st.info(st.session_state.follow_up or "Please clarify your question.")

    answer_key = f"follow_up_answer_{st.session_state.clarification_id}"

    with st.form("follow_up_form"):
        follow_up_answer = st.text_input(
            "Your answer",
            placeholder="For example: Use the highest enrollment count",
            key=answer_key
        )
        continue_clicked = st.form_submit_button("Continue")

    if continue_clicked:
        st.session_state.app_error = None

        if not follow_up_answer.strip():
            st.warning("Type an answer to the follow-up question.")
        else:
            combined_question = (
                f"Original question: {st.session_state.pending_question}\n"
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


if st.session_state.app_error:
    st.error(st.session_state.app_error)


if st.session_state.last_result:
    result = st.session_state.last_result

    st.write("**Interpreted request:**", result["interpreted_request"])
    st.write("**SQL:**")
    st.code(result["sql"], language="sql")

    if result["rows"]:
        st.write("**Results** (showing up to 50 rows):")
        st.dataframe(result["rows"], width="stretch")
    else:
        st.info("The query ran successfully and returned no rows.")