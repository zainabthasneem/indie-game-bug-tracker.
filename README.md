# Text-to-SQL Assistant

A local browser app for asking questions about indie game tests and bug reports stored in PostgreSQL.

## What it does

- Reads the database schema.
- Uses Gemini to ask follow-up questions when a request is unclear.
- Generates SQL for clear questions.
- Runs one `SELECT` query in a read-only transaction.
- Displays the SQL and up to 50 result rows.

## Database tables

- `games` stores game titles and genres.
- `testers` stores tester names, email addresses, and platforms.
- `bug_reports` stores bugs and links each report to a game and tester.

## Example questions

- Which game has the most open critical bugs?
- How many open bugs does Pixel Quest have?
- Which tester reported the game-freezing bug?

## Requirements

- Python 3.13
- PostgreSQL
- A Gemini API key

## Setup and run

From PowerShell, open the project folder and run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a local `.env` file with `GEMINI_API_KEY` and `DB_PASSWORD`. Keep this file private and never share its contents.

Create the game-tracker database and sample records:

```powershell
python setup_game_database.py
```

Start the app:

```powershell
python -m streamlit run app.py
```

The app uses the local database `indie_game_tracker_db`. The `.env` file contains private credentials and should not be shared or uploaded.