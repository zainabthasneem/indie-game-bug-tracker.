import json
import re
import difflib
import pandas as pd
import plotly.express as px
import os
import time

import psycopg2
import sqlglot
from sqlglot import exp
import streamlit as st

from dotenv import load_dotenv
from ai_provider import generate_json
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


# Query History
# Query History
def initialize_query_history():

    app_db_user = os.getenv("APP_DB_USER")
    app_db_password = os.getenv("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError("Missing APP_DB_USER or APP_DB_PASSWORD in .env.")

    connection = psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user=app_db_user,
        password=app_db_password,
        port=5432
    )

    try:
        cursor = connection.cursor()

        cursor.execute("SELECT 1 FROM query_history LIMIT 0;")

        cursor.close()

    finally:
        connection.close()


def save_query_history(
    question,
    interpreted_request,
    sql_query,
    execution_status,
    error_message=None
):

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
            INSERT INTO query_history (
                question,
                interpreted_request,
                sql_query,
                execution_status,
                error_message
            )
            VALUES (%s, %s, %s, %s, %s);
        """, (
            question,
            interpreted_request,
            sql_query,
            execution_status,
            error_message
        ))

        connection.commit()
        cursor.close()

    finally:
        connection.close()



st.set_page_config(

    page_title="Text-to-SQL App",
    page_icon="🔎"
)

# Initialize Query History table
try:
    initialize_query_history()
except Exception as error:
    st.warning(f"Query History initialization failed: {error}")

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

    # Parse SQL using PostgreSQL syntax
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError:
        raise ValueError("Invalid SQL syntax.")

    statements = [
        statement for statement in statements
        if statement is not None
    ]

    # Allow exactly one SQL statement
    if len(statements) != 1:
        raise ValueError("Only one SQL statement is allowed.")

    expression = statements[0]

    # Allow SELECT queries only
    if not isinstance(expression, exp.Select):
        raise ValueError("Only SELECT queries are allowed.")

    # Reject data-modifying operations, including inside CTEs
    forbidden_operations = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Create,
        exp.Drop,
        exp.Alter,
        exp.Merge,
        exp.Command,
    )

    if any(expression.find_all(*forbidden_operations)):
        raise ValueError("Data modification commands are not allowed.")

    # Reject SELECT INTO
    if expression.args.get("into") is not None:
        raise ValueError("SELECT INTO is not allowed.")

    # Reject row-locking queries
    if expression.args.get("locks"):
        raise ValueError("Row-locking queries are not allowed.")

    # Start a read-only transaction
    connection.rollback()
    cursor.execute("SET TRANSACTION READ ONLY")

    # Check the query plan
    cursor.execute("EXPLAIN " + sql)
    cursor.fetchall()

    return True



# AI Error Correction

# AI Error Correction
def correct_sql_error(question, schema, sql, error):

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

    response_data = generate_json(prompt)

    return SQLCorrection.model_validate(response_data)
# AI Result Summary

# --------------------------------------------------
# AI RESULT SUMMARY
# --------------------------------------------------

def generate_result_summary(
    question,
    interpreted_request,
    columns,
    rows
):

    prompt = f"""
You are an AI data analyst for a Text-to-SQL application.

Original user question:
{question}

Interpreted request:
{interpreted_request}

Result columns:
{columns}

Query results:
{json.dumps(rows, default=str)}

Analyze the query results.

Return JSON with exactly these fields:
- summary: A short, clear summary of the results.
- key_findings: A list of important findings.

Rules:
1. Use only information present in the results.
2. Do not invent values or statistics.
3. If there are no meaningful findings,
   return an empty key_findings list.
4. Use simple and understandable English.
"""

    response_data = generate_json(prompt)

    summary = response_data.get("summary")
    key_findings = response_data.get("key_findings")

    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("AI did not provide a valid result summary.")

    if not isinstance(key_findings, list):
        raise ValueError("AI did not provide valid key findings.")

    return {
        "summary": summary,
        "key_findings": key_findings
    }

# --------------------------------------------------
# READ-ONLY REQUEST SAFETY CHECK
# --------------------------------------------------


def check_read_only_request(question):

    normalized_question = re.sub(
        r"[_\-]+", " ", question.lower()
    )
    normalized_question = " ".join(normalized_question.split())

    # Allow narrowly defined educational questions
    educational_patterns = (
        r"what does (the )?(sql )?(delete|drop|truncate|update|insert|alter|create) (command|statement|keyword) mean\??",
        r"what is (the )?(sql )?(delete|drop|truncate|update|insert|alter|create) (command|statement|keyword)\??",
        r"explain (the )?(sql )?(delete|drop|truncate|update|insert|alter|create) (command|statement|keyword)",
        r"how does (the )?(delete|drop|truncate|update|insert|alter|create) (command|statement) work( in sql)?\??"
    )

    if any(
        re.fullmatch(pattern, normalized_question)
        for pattern in educational_patterns
    ):
        return

    modification_actions = {
        "delete", "drop", "truncate", "update",
        "insert", "alter", "create", "remove",
        "erase", "clear", "wipe", "destroy",
        "modify", "change", "replace", "overwrite",
        "purge", "empty", "reset", "edit",
        "upsert", "merge", "append"
    }

    words = re.findall(r"[a-z]+", normalized_question)

    for word in words:

        if word in modification_actions:
            raise ValueError(
                "Database modification requests are not allowed. "
                "This assistant only supports read-only queries."
            )

        if len(word) >= 4 and difflib.get_close_matches(
            word,
            modification_actions,
            n=1,
            cutoff=0.84
        ):
            raise ValueError(
                "Possible database modification request detected. "
                "This assistant only supports read-only queries."
            )

    indirect_patterns = (
        r"\bget rid of\b",
        r"\bmake .* disappear\b",
        r"\bmake .* vanish\b",
        r"\bempty out\b",
        r"\bclean out\b",
        r"\bremove everything\b",
        r"\bstart over\b",
        r"\bget everything out\b",
        r"\bmake .* empty\b",
        r"\bleave no .* behind\b"
    )

    for pattern in indirect_patterns:
        if re.search(pattern, normalized_question):
            raise ValueError(
                "Possible database modification request detected. "
                "This assistant only supports read-only queries."
            )

# --------------------------------------------------
# MAIN TEXT-TO-SQL FUNCTION
# --------------------------------------------------

def run_question(question):
    check_read_only_request(question)
    app_db_user = os.getenv("APP_DB_USER")
    app_db_password = os.getenv("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError("APP_DB_USER or APP_DB_PASSWORD is missing from .env.")

    connection = None
    cursor = None

    try:

        # Connect to PostgreSQL
        connection = psycopg2.connect(
            host="localhost",
            database="indie_game_tracker_db",
            user=app_db_user,
            password=app_db_password,
            port=5432
        )

        cursor = connection.cursor()

        # Retrieve database schema
        cursor.execute("""
            SELECT
                table_name,
                column_name,
                data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position;
        """)

        schema_rows = cursor.fetchall()

        if not schema_rows:
            raise ValueError(
                "No database tables or columns were found."
            )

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

Available severity levels:
{severity_values}

Available bug statuses:
{status_values}
"""

        # Prepare previous conversation
        conversation_history = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in st.session_state.chat_history
        )

        # STEP 1: CHECK AMBIGUITY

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

        # STEP 2: GENERATE SQL

        prompt = f"""
You are a Text-to-SQL assistant for a PostgreSQL database.

Database schema:
{schema}

Actual database values:
{database_context}

Previous conversation:
{conversation_history if conversation_history else "No previous conversation."}

Current user question:
{question}

IMPORTANT:
1. Understand the current question using the previous conversation.
2. Resolve words such as "it", "that", "which one" and "those"
   using previous context.
3. Do not ask the user to repeat information already provided.
4. Preserve the meaning of the current question.

Rules:
1. Use only the exact tables and columns in the schema.
2. Generate only one read-only SELECT query.
3. For game questions, join bug_reports.game_id to games.game_id.
4. For tester questions, join bug_reports.tester_id to testers.tester_id.
5. For text comparisons, use case-insensitive matching with
   LOWER(column) = LOWER('value') when appropriate.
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

        response_data = generate_json(prompt)

        result = SQLResult.model_validate(response_data)

        if not result.sql:
            raise ValueError("The AI did not provide a SQL query.")

        sql = result.sql.strip()

        if sql.endswith(";"):
            sql = sql[:-1].strip()

        sql_explanation = result.sql_explanation

        # STEP 3: VALIDATE AND EXECUTE SQL

        try:

            validate_sql(sql, cursor, connection)
            query_start_time = time.perf_counter()
            cursor.execute(sql)

        except psycopg2.Error as sql_error:

            error_message = sql_error.pgerror or str(sql_error)

            st.warning(
                "SQL error detected. AI is attempting to correct it..."
            )

            connection.rollback()

            # STEP 4: AI ERROR CORRECTION

            correction = correct_sql_error(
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
            query_start_time = time.perf_counter()
            cursor.execute(sql)

        # STEP 5: COLLECT QUERY RESULTS

        columns = [
            description[0]
            for description in cursor.description
        ]

        rows = cursor.fetchmany(50)
        execution_time_ms = (
            time.perf_counter() - query_start_time
        ) * 1000

        rows_retrieved = len(rows)
        result_rows = [
            dict(zip(columns, row))
            for row in rows
        ]

        # STEP 6: GENERATE AI RESULT SUMMARY

        result_summary = generate_result_summary(
            question,
            result.interpreted_request,
            columns,
            result_rows
        )

        return {
            "kind": "answer",
            "interpreted_request": result.interpreted_request,
            "sql": sql,
            "sql_explanation": sql_explanation,
            "validation": "Passed",
            "columns": columns,
            "rows": result_rows,
            "result_summary": result_summary,
            "execution_time_ms": execution_time_ms,
            "rows_retrieved": rows_retrieved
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



# Smart Question Suggestions
st.subheader("Smart Question Suggestions")

suggestions = [
    "Which game has the most bug reports?",
    "Show all open critical bugs.",
    "Which tester reported the most bugs?",
    "How many bugs are reported for each game?",
    "Which games have unresolved bugs?"
]

suggestion_columns = st.columns(2)

for index, suggestion in enumerate(suggestions):

    with suggestion_columns[index % 2]:

        if st.button(
            suggestion,
            key=f"smart_suggestion_{index}",
            use_container_width=True
        ):

            st.session_state.question_input = suggestion
            st.session_state.submit_suggestion = True
            st.rerun()


# Original question form
with st.form("question_form"):

    question = st.text_input(
        "Your question",
        placeholder="For example: Which game has the most open critical bugs?",
        key="question_input"
    )

    ask_clicked = st.form_submit_button("Ask")

if ask_clicked or st.session_state.get("submit_suggestion", False):

    st.session_state.submit_suggestion = False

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

                  try:
                      save_query_history(
                          question,
                          result["interpreted_request"],
                          result["sql"],
                          "success"
                      )
                  except Exception as history_error:
                      st.warning(
                          f"Could not save query history: {history_error}"
                      )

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

              try:
                  save_query_history(
                      question,
                      None,
                      None,
                      "failed",
                      str(error)
                  )
              except Exception as history_error:
                  st.warning(
                      f"Could not save query history: {history_error}"
                  )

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

                    # Save successful query
                    try:
                        save_query_history(
                            combined_question,
                            result["interpreted_request"],
                            result["sql"],
                            "success"
                        )
                    except Exception as history_error:
                        st.warning(
                            f"Could not save query history: {history_error}"
                        )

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

                # Save failed query
                try:
                    save_query_history(
                        combined_question,
                        None,
                        None,
                        "failed",
                        str(error)
                    )
                except Exception as history_error:
                    st.warning(
                        f"Could not save query history: {history_error}"
                    )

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

    # Query Performance Analysis
    st.subheader("⚡ Query Performance Analysis")

    performance_col1, performance_col2 = st.columns(2)

    with performance_col1:
        st.metric(
            "Execution Time",
            f"{result['execution_time_ms']:.2f} ms"
        )

    with performance_col2:
        st.metric(
            "Rows Retrieved",
            result["rows_retrieved"]
        )

        st.caption(
        "Execution time measures database query execution "
        "and result retrieval, excluding AI processing."
    )

    # Display query results
    if result["rows"]:

        st.write("**Results** (showing up to 50 rows):")

        st.dataframe(
    result["rows"],
    width="stretch",
    hide_index=True
)

        # CSV Export
        csv_data = pd.DataFrame(
            result["rows"],
            columns=result["columns"]
        ).to_csv(index=False)

        st.download_button(
            label="📥 Download CSV",
            data=csv_data,
            file_name="query_results.csv",
            mime="text/csv",
            key="download_query_results"
        )
        # AI Result Summary
        summary = result["result_summary"]

        st.subheader("AI Result Summary")
        st.info(summary["summary"])

        if summary["key_findings"]:

            st.write("**Key Findings:**")

            for finding in summary["key_findings"]:
                st.markdown(f"- {finding}")

        # AI Visual Analytics
        create_visualization(result["rows"])

    else:

        st.info(
            "The query ran successfully and returned no rows."
        )
