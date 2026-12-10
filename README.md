# 🎮 Text-to-SQL Assistant

An AI-powered application that converts natural-language questions into SQL queries, allowing users to explore an indie game bug-tracking database without writing SQL manually.

Built using Python, Streamlit, PostgreSQL, and AI APIs.

## ✨ Features

- **Natural Language to SQL:** Convert questions into PostgreSQL queries.
- **AI Integration:** Groq primary provider with Gemini fallback.
- **Ambiguity Detection:** Ask follow-up questions when requests are unclear.
- **SQL Validation:** Validate queries before execution using SQLGlot.
- **AI Error Correction:** Detect and correct SQL errors, with revalidation.
- **SQL Explanation:** Understand generated SQL queries.
- **AI Result Summaries:** Generate key findings from query results.
- **Visual Analytics:** Create charts from query results.
- **Query History:** Review previous questions and executions.
- **Dashboard:** Explore bug statistics and trends.
- **Database Management:** Browse tables, structures, and relationships.
- **CSV Export:** Export query results.

## 📸 Application Screenshots

<table>
  <tr>
    <td width="50%">
      <h3>Text-to-SQL Assistant</h3>
      <img src="screenshots/text-to-sql.png" width="100%">
    </td>
    <td width="50%">
      <h3>Interactive Dashboard</h3>
      <img src="screenshots/dashboard.png" width="100%">
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>Graph Analytics</h3>
      <img src="screenshots/graph.png" width="100%">
    </td>
    <td width="50%">
      <h3>AI Key Findings</h3>
      <img src="screenshots/key-findings.png" width="100%">
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>Database Management</h3>
      <img src="screenshots/database-management.png" width="100%">
    </td>
    <td width="50%">
      <h3>Query History</h3>
      <img src="screenshots/query-history.png" width="100%">
    </td>
  </tr>
</table>

## 🛠️ Tech Stack

| Technology | Purpose |
|---|---|
| Python | Backend logic |
| Streamlit | User interface |
| PostgreSQL | Database |
| Groq | Primary AI provider |
| Google Gemini | AI fallback |
| SQLGlot | SQL validation |
| Plotly | Data visualization |
| Psycopg2 | Database connectivity |
| Pydantic | Structured AI responses |

## 🏗️ Architecture

```mermaid
flowchart TD
    A[User Question] --> B[Streamlit Application]
    B --> C[Ambiguity and Safety Checks]
    C --> D[AI Provider]
    D --> E[Groq]
    D --> F[Gemini Fallback]
    E --> G[SQL Generation]
    F --> G
    G --> H[SQL Validation]
    H --> I[PostgreSQL Database]
    I --> J[Query Results]
    J --> K[AI Summary and Visualization]
    K --> L[User Interface]
```

## 🗄️ Database

PostgreSQL database: `indie_game_tracker_db`

| Table | Description |
|---|---|
| `games` | Game information |
| `testers` | Tester information |
| `bug_reports` | Bug reports |
| `query_history` | Query execution history |

## 💬 Example Questions

- Which game has the most open critical bugs?
- How many open bugs does Pixel Quest have?
- Which tester reported the game-freezing bug?
- Show the number of bugs reported for each game.

## 🚀 Installation

**1. Clone the repository**

```bash
git clone https://github.com/zainabthasneem/indie-game-bug-tracker.git
cd indie-game-bug-tracker
```

**2. Create and activate a virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure environment variables**

Create a `.env` file in the project root:

```env
DB_PASSWORD=your_postgres_admin_password
APP_DB_USER=textsql_user
APP_DB_PASSWORD=your_application_password
GROQ_API_KEY=your_groq_api_key
GEMINI_API_KEY=your_gemini_api_key
```

At least one AI API key is required. Keep your `.env` file private.

**5. Configure PostgreSQL**

Create the restricted application role as a PostgreSQL administrator:

```sql
CREATE ROLE textsql_user LOGIN PASSWORD 'your_application_password';
```

**6. Create the database**

```bash
python setup_game_database.py
```

**7. Grant application permissions**

Connect to `indie_game_tracker_db` as an administrator and execute:

```sql
GRANT CONNECT ON DATABASE indie_game_tracker_db TO textsql_user;
GRANT USAGE ON SCHEMA public TO textsql_user;
GRANT SELECT ON TABLE games, testers, bug_reports TO textsql_user;
GRANT SELECT, INSERT ON TABLE query_history TO textsql_user;
GRANT USAGE, SELECT ON SEQUENCE query_history_history_id_seq TO textsql_user;
```

**8. Run the application**

```bash
streamlit run app.py
```

The application expects PostgreSQL to be available on `localhost:5432`.

## 🔐 Security

- Only single-statement `SELECT` queries are permitted.
- SQL is parsed and validated before execution.
- Data-modifying operations are rejected.
- Queries run in read-only transactions.
- A restricted PostgreSQL account is used for application access.
- AI-corrected SQL is validated again before execution.

## 👩‍💻 Author

**Zainab Thasneem**

GitHub: [@zainabthasneem](https://github.com/zainabthasneem)
