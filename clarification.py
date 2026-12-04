
import os
import json

from dotenv import load_dotenv
from google import genai

load_dotenv()


def check_ambiguity(question, schema):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env")

    client = genai.Client(api_key=api_key)

    prompt = f"""
You are the ambiguity detection engine of a Text-to-SQL system.

Database schema and available context:
{schema}

User question:
{question}

Determine whether the question needs clarification.

Rules:
1. Ask for clarification only when essential information is missing.
2. Do not invent ambiguity or database records.
3. Never claim that multiple records exist unless the supplied
   database context confirms this.
4. If a game title is provided and the database context confirms
   it identifies one game, do not ask which game.
5. Use previous conversation context to understand follow-up questions.
6. Do not ask the user to repeat information already provided.
7. Do not ask unnecessary questions when the request is clear.
8. Ask only ONE specific follow-up question.
9. Subjective terms such as "best" may need clarification
   if no suitable metric is specified.
10. Use actual database information when available.

Examples:

Question: Show all bug reports.
Ambiguous: false

Question: Show me the best game.
Ambiguous: true

Question: Show bugs in Pixel Quest.
Ambiguous: false, if the database context identifies one game.

Return only valid JSON in this format:

{{
    "is_ambiguous": true,
    "clarification_question": "Your question here"
}}

If the question is clear, return:

{{
    "is_ambiguous": false,
    "clarification_question": null
}}
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )

    return json.loads(response.text)
