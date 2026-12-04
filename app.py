
import pandas as pd
import plotly.express as px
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
    sql_explanation: str


# SQL correction response structure
class SQLCorrection(BaseModel):
    sql: str
    sql_explanation: str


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

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "clarification_context" not in st.session_state:
    st.session_state.clarification_context = None

# SQL Validation
def validate_sql(sql, cursor, connection):

    sql = sql.strip()

    if not sql:
        raise ValueError("SQL query is empty.")

    first_word = sql.split(maxsplit=1)[0].lower()

    if first_word != "select":
        raise ValueError("Only SELECT queries are allowed.")

    if ";" in sql:
        raise ValueError("Multiple SQL statements are not allowed.")

    connection.rollback()
    connection.set_session(readonly=True)

    cursor.execute("EXPLAIN " + sql)
    cursor.fetchall()

    return True


# AI Error Correction
def correct_sql_error(client, question, schema, sql, error):

    prompt = f"""
You are a PostgreSQL SQL error correction assistant.

Database schema:
{schema}

Original user question:
{question}

Incorrect SQL:
{sql}

PostgreSQL error:
{error}

Correct the SQL query so it answers the original question.

Rules:
1. Use only tables and columns in the schema.
2. Generate only one SELECT query.
3. Never generate INSERT, UPDATE, DELETE, DROP, ALTER or other modification commands.
4. Do not invent tables or columns.
5. Preserve the original question's meaning.

Return JSON with exactly these fields:
- sql: corrected SQL query
- sql_explanation: beginner-friendly explanation of the corrected query.
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )

    return SQLCorrection.model_validate_json(response.text)


# Main Text-to-SQL function
def run_question(question):

    if not question.strip():
        raise ValueError("Please enter a question.")

    # Block direct database modification requests
    blocked_commands = (
        "drop", "delete", "update", "insert",
        "alter", "truncate", "create"
    )

    first_word = question.strip().lower().split()[0]

    if first_word in blocked_commands:
        raise ValueError(
            "Database modification commands are not allowed. "
            "This assistant only supports read-only queries."
        )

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
               # Get actual database values for clarification
        cursor.execute("""
            SELECT game_id, title
            FROM games
            ORDER BY title;
        """)

        game_rows = cursor.fetchall()

        cursor.execute("""
            SELECT DISTINCT severity
            FROM bug_reports
            ORDER BY severity;
        """)

        severity_values = [
            row[0] for row in cursor.fetchall()
        ]

        cursor.execute("""
            SELECT DISTINCT status
            FROM bug_reports
            ORDER BY status;
        """)

        status_values = [
            row[0] for row in cursor.fetchall()
        ]

        database_context = f"""
Actual games in the database:
{game_rows}

Actual severity values:
{severity_values}

Actual status values:
{status_values}
"""
        game_rows = cursor.fetchall()

        database_context = (
            "\nActual games in the database:\n"
            + "\n".join(
                f"Game ID: {game_id}, Title: {title}"
                for game_id, title in game_rows
            )
        )
        # Prepare previous conversation
        conversation_history = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in st.session_state.chat_history
        )

        # STEP 1: Check ambiguity using conversation context
        ambiguity_question = question

        if conversation_history:
            ambiguity_question = f"""
Previous conversation:
{conversation_history}

Current user question:
{question}
"""

        ambiguity_result = check_ambiguity(
            ambiguity_question,
            schema + database_context
)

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

Previous conversation:
{conversation_history if conversation_history else "No previous conversation."}

Current user question:
{question}

IMPORTANT:
1. Understand the current question using the previous conversation.
2. Resolve words such as "it", "that", "which one" and "those" using previous context.
3. Do not ask the user to repeat information already provided.
4. Preserve the meaning of the current question.

Rules:
1. Use only the exact tables and columns in the schema.
2. Generate only one read-only SELECT query.
3. For game questions, join bug_reports.game_id to games.game_id.
4. For tester questions, join bug_reports.tester_id to testers.tester_id.
5. For text comparisons, use case-insensitive matching with LOWER(column) = LOWER('value') when appropriate.
6. Use the actual values stored in the database when filtering text columns.
7. Never generate SQL that changes data or the database.
8. Do not generate multiple SQL statements.

Return JSON with exactly these fields:
- interpreted_request: a short restatement of the request
- sql: the SQL SELECT query
- sql_explanation: a clear, beginner-friendly explanation.

For sql_explanation:
1. Explain which tables are used.
2. Explain important columns and conditions.
3. Explain JOIN, WHERE, GROUP BY or ORDER BY if present.
4. Describe what results the query returns.
5. Keep the explanation simple and accurate.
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

        # STEP 3: Validate and execute SQL
        sql_explanation = result.sql_explanation

        try:
            validate_sql(sql, cursor, connection)
            cursor.execute(sql)

        except psycopg2.Error as sql_error:

            error_message = sql_error.pgerror or str(sql_error)

            st.warning(
                "SQL error detected. AI is attempting to correct it..."
            )

            connection.rollback()

            # STEP 4: Ask AI to correct the SQL
            correction = correct_sql_error(
                client,
                question,
                schema,
                sql,
                error_message
            )

            sql = correction.sql.strip()

            if sql.endswith(";"):
                sql = sql[:-1].strip()

            sql_explanation = correction.sql_explanation

            # Validate corrected SQL again
            validate_sql(sql, cursor, connection)

            # Execute corrected SQL
            cursor.execute(sql)

        # STEP 5: Fetch results
        columns = [
            description[0]
            for description in cursor.description
        ]

        rows = cursor.fetchmany(50)

        return {
            "kind": "answer",
            "interpreted_request": result.interpreted_request,
            "sql": sql,
            "sql_explanation": sql_explanation,
            "validation": "Passed",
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


# AI Visual Analytics
def create_visualization(rows):

    if not rows:
        return

    df = pd.DataFrame(rows)

    # Convert suitable columns into numbers
    for column in df.columns:
        converted = pd.to_numeric(
            df[column],
            errors="coerce"
        )

        if converted.notna().sum() == df[column].notna().sum():
            df[column] = converted

    if len(df.columns) < 2:
        return

    numeric_columns = df.select_dtypes(
        include="number"
    ).columns.tolist()

    categorical_columns = df.select_dtypes(
        exclude="number"
    ).columns.tolist()

    st.subheader("AI Visual Analytics")

    if numeric_columns and categorical_columns:

        x_column = categorical_columns[0]
        y_column = numeric_columns[0]

        if df[x_column].nunique() <= 6:

            fig = px.pie(
                df,
                names=x_column,
                values=y_column,
                title=f"{y_column} by {x_column}",
                color_discrete_sequence=[
                    "#8B5CF6",
                    "#C4B5FD",
                    "#302B50",
                    "#A78BFA"
                ]
            )

        else:

            fig = px.bar(
                df,
                x=x_column,
                y=y_column,
                title=f"{y_column} by {x_column}",
                color_discrete_sequence=["#8B5CF6"]
            )

    elif len(numeric_columns) >= 2:

        fig = px.scatter(
            df,
            x=numeric_columns[0],
            y=numeric_columns[1],
            title="Relationship between values",
            color_discrete_sequence=["#8B5CF6"]
        )

    else:
        return

    # Apply modern purple styling
    fig.update_layout(
        paper_bgcolor="#17152B",
        plot_bgcolor="#17152B",
        font=dict(color="#F8FAFC"),
        title_font=dict(color="#C4B5FD", size=20),
        xaxis=dict(
            gridcolor="#494263",
            zerolinecolor="#494263"
        ),
        yaxis=dict(
            gridcolor="#494263",
            zerolinecolor="#494263"
        ),
        legend=dict(font=dict(color="#F8FAFC"))
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


# Streamlit interface
st.title("Text-to-SQL Assistant")

st.write(
    "Ask a question about the data in your PostgreSQL database."
)


# Conversation history sidebar
with st.sidebar:

    st.subheader("Conversation History")

    for message in st.session_state.chat_history:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    if st.button("Clear Conversation"):

        st.session_state.chat_history = []
        st.session_state.last_result = None
        st.session_state.pending_question = None
        st.session_state.follow_up = None
        st.session_state.clarification_context = None
        st.rerun()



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
    st.session_state.clarification_context = None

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

                st.session_state.clarification_context = {
                    "original_question": question,
                    "clarification_question": result["follow_up"]
                }

            else:

                st.session_state.chat_history.append({
                    "role": "user",
                    "content": question
                })

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": result["interpreted_request"]
                })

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

            original_question = st.session_state.pending_question
            clarification_context = st.session_state.clarification_context

            combined_question = (
                f"Original question: {clarification_context['original_question']}\n"
                f"Clarification question: {clarification_context['clarification_question']}\n"
                f"User's clarification: {follow_up_answer}"
            )

            try:

                with st.spinner("Continuing..."):
                    result = run_question(combined_question)

                if result["kind"] == "clarification":

                    st.session_state.pending_question = combined_question
                    st.session_state.follow_up = result["follow_up"]
                    st.session_state.clarification_id += 1
                    st.session_state.clarification_context = {
                        "original_question": combined_question,
                        "clarification_question": result["follow_up"]
                    }
                    st.session_state.last_result = None

                else:

                    st.session_state.pending_question = None
                    st.session_state.follow_up = None
                    st.session_state.clarification_context = None

                    st.session_state.chat_history.append({
                        "role": "user",
                        "content": (
                            f"{original_question}\n"
                            f"Clarification: {follow_up_answer}"
                        )
                    })

                    st.session_state.chat_history.append({
                        "role": "assistant",
                        "content": result["interpreted_request"]
                    })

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

    if result["validation"] == "Passed":
        st.success("SQL Validation Passed ✓")

    st.subheader("AI SQL Explanation")
    st.info(result["sql_explanation"])

    if result["rows"]:

        st.write("**Results** (showing up to 50 rows):")

        st.dataframe(
            result["rows"],
            width="stretch"
        )

        create_visualization(result["rows"])

    else:

        st.info(
            "The query ran successfully and returned no rows."
        )
