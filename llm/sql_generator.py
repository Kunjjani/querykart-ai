import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types

from llm.prompts import build_sql_prompt

load_dotenv()


def generate_sql(user_question):

    start_time = time.perf_counter()

    if not user_question.strip():
        raise ValueError("User question cannot be empty.")

    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL")

    if not api_key:
        raise ValueError("Gemini API key not found.")

    if not model_name:
        raise ValueError("Gemini model not configured.")

    print("\n[1/4] Initializing Gemini client...", flush=True)

    client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(
        timeout=90000,
        retry_options=types.HttpRetryOptions(
            attempts=3,
            initial_delay=2.0,
            max_delay=10.0,
            exp_base=2.0,
            http_status_codes=[429, 500, 502, 503, 504]
        )
    )
)

    print("Model:", model_name)

    print("\n[2/4] Building SQL prompt...", flush=True)

    prompt_start = time.perf_counter()

    prompt = build_sql_prompt(user_question)

    print(
        f"Prompt generated in "
        f"{time.perf_counter() - prompt_start:.2f} seconds"
    )

    print(f"Prompt length: {len(prompt)} characters")

    print("\n[3/4] Sending request to Gemini...", flush=True)

    api_start = time.perf_counter()

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1
        )
    )

    print(
        f"Gemini responded in "
        f"{time.perf_counter() - api_start:.2f} seconds"
    )

    print("\n[4/4] Processing response...", flush=True)

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    generated_sql = response.text.strip()

    print(
        f"\nTotal execution time: "
        f"{time.perf_counter() - start_time:.2f} seconds"
    )

    return generated_sql