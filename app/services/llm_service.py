from typing import Optional

from groq import (
    Groq,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

from app.config import GROQ_API_KEY, GROQ_MODEL


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def generate_answer(system_prompt: str, prompt: str) -> str:
    if not GROQ_API_KEY:
        raise LLMError(
            "GROQ_AUTHENTICATION_ERROR",
            "GROQ_API_KEY is not configured. Add it to your local .env file.",
        )

    try:
        client = Groq(api_key=GROQ_API_KEY, timeout=30.0)
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        return response.choices[0].message.content or ""
    except AuthenticationError as exc:
        raise LLMError(
            "GROQ_AUTHENTICATION_ERROR", "Groq authentication failed."
        ) from exc
    except RateLimitError as exc:
        raise LLMError(
            "GROQ_RATE_LIMIT", "Groq rate limit reached. Please try again later."
        ) from exc
    except (TimeoutError, APITimeoutError) as exc:
        raise LLMError(
            "GROQ_TIMEOUT", "The Groq request timed out. Please try again."
        ) from exc
    except APIStatusError as exc:
        status = getattr(exc, "status_code", None)
        if status and 500 <= status < 600:
            raise LLMError(
                "INTERNAL_SERVER_ERROR",
                "Groq is temporarily unavailable. Please try again later.",
            ) from exc
        raise LLMError("INTERNAL_SERVER_ERROR", "Groq request failed.") from exc
