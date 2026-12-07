"""Ask Gemini for a narrowly scoped parser compatibility patch."""
import os
from pathlib import Path

from google import genai

MAIN = Path(__file__).with_name("main.py")
REQUIRED = ("verify_safe_public_domain", "APPROVED_SOURCES", "follow_redirects=False", "Actor.charge")


def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required")
    original = MAIN.read_text(encoding="utf-8")
    # The prompt contains source code only. Environment variables and all secrets are excluded.
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=("Review this Python file only for Shopify product field parsing compatibility. "
                  "Return the complete corrected Python file, without Markdown fences. Preserve all security "
                  "checks, allowlists, pricing, and billing semantics. Do not request or include credentials.\n\n"
                  "SOURCE FILE:\n" + original),
    )
    candidate = (response.text or "").strip()
    if candidate.startswith("```python"):
        candidate = candidate[len("```python"):].strip()
        if candidate.endswith("```"):
            candidate = candidate[:-3].rstrip()
    elif candidate.startswith("```"):
        candidate = candidate[3:].strip()
        if candidate.endswith("```"):
            candidate = candidate[:-3].rstrip()
    if not candidate:
        raise RuntimeError("Gemini returned an empty patch")
    missing = [marker for marker in REQUIRED if marker not in candidate]
    if missing:
        raise RuntimeError("Refusing unsafe candidate; missing security markers: " + ", ".join(missing))
    # Compile before replacing the last known-good file.
    compile(candidate, str(MAIN), "exec")
    temp = MAIN.with_suffix(".py.candidate")
    temp.write_text(candidate + "\n", encoding="utf-8")
    temp.replace(MAIN)


if __name__ == "__main__":
    main()
