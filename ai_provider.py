
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq
from google import genai


# Load environment variables from the project folder
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
def get_config_value(name):
    value = os.getenv(name)

    if value:
        return value

    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:
        return None

# AI models
GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_MODEL = "gemini-3.5-flash-lite"


def generate_json(prompt):

    groq_api_key = get_config_value("GROQ_API_KEY")
    gemini_api_key = get_config_value("GEMINI_API_KEY")

    groq_error = None

    # STEP 1: Try Groq first
    if groq_api_key:

        try:

            client = Groq(api_key=groq_api_key)

            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                response_format={"type": "json_object"}
            )

            response_text = response.choices[0].message.content

            if not response_text:
                raise ValueError("Groq returned an empty response.")

            return json.loads(response_text)

        except Exception as error:

            groq_error = error

    # STEP 2: Use Gemini if Groq fails
    if gemini_api_key:

        try:

            client = genai.Client(api_key=gemini_api_key)

            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config={
                    "response_mime_type": "application/json"
                }
            )

            if not response.text:
                raise ValueError("Gemini returned an empty response.")

            return json.loads(response.text)

        except Exception as gemini_error:

            if groq_error:
                raise RuntimeError(
                    f"Groq failed: {groq_error}. "
                    f"Gemini fallback also failed: {gemini_error}"
                ) from gemini_error

            raise RuntimeError(
                f"Gemini request failed: {gemini_error}"
            ) from gemini_error

    # STEP 3: Handle missing API keys
    if groq_error:
        raise RuntimeError(
            f"Groq failed: {groq_error}. "
            "GEMINI_API_KEY is also missing."
        ) from groq_error

    raise ValueError(
        "Missing GROQ_API_KEY and GEMINI_API_KEY in .env."
    )
