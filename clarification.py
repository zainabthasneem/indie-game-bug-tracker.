
import os
import json
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)


def check_ambiguity(question):
    prompt = f"""
You are an ambiguity detection assistant for a Text-to-SQL project.

Determine whether the user's question is ambiguous
and needs clarification before generating SQL.

User question: {question}

Return only JSON in this format:
{{
    "is_ambiguous": true,
    "clarification_question": "Ask one specific follow-up question"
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

    result = json.loads(response.text)
    return result


# Test the clarification engine
question = "Show me the best customers"

result = check_ambiguity(question)

print("Original question:", question)
print("Ambiguous:", result["is_ambiguous"])
print("Clarification question:", result["clarification_question"])
