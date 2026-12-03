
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

Database schema:
{schema}

User question:
{question}

Determine whether the question can be translated into SQL
without making an unsupported assumption.

Rules:
1. If a word or phrase has multiple reasonable meanings,
   ask for clarification.
2. Do not guess the meaning of subjective terms such as
   best, popular, biggest, latest or most successful.
3. If a ranking metric is not specified, ask which metric
   should be used.
4. Do not ask unnecessary questions when the request is clear.
5. Ask only ONE specific follow-up question.
6. Use the database schema when deciding ambiguity.

Examples:

Question: Show me the best game.
Ambiguous: true
Reason: Best could mean highest ratings or most bug reports.

Question: Show all bug reports.
Ambiguous: false

Question: Show bugs in the game with the most bug reports.
Ambiguous: false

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
