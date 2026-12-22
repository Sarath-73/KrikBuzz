import os
import re
import json

import httpx


class GeminiUnavailable(Exception):
    pass


async def call_gemini(prompt: str) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-1.5-flash:generateContent?key={api_key}"
    )
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            response.raise_for_status()
            try:
                data = response.json()
            except (json.JSONDecodeError, ValueError):
                return None
            candidates = data.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                return None
            content = candidates[0].get("content")
            if not isinstance(content, dict):
                return None
            parts = content.get("parts")
            if not isinstance(parts, list) or not parts:
                return None
            text = parts[0].get("text")
            if not isinstance(text, str):
                return None
            text = text.strip()
            return text or None
    except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.RequestError):
        return None


async def generate_ball_commentary(ball_data: dict) -> str:
    fallback = deterministic_ball_commentary(ball_data)
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return fallback

    prompt = (
        "Write one short cricket commentary line using only this supplied ball data. "
        "Do not invent any player statistic, score, or event.\n"
        f"{ball_data}"
    )
    generated = await call_gemini(prompt)
    if validate_ball_commentary(generated, ball_data):
        return generated[:500]
    return fallback


def deterministic_ball_commentary(ball_data: dict) -> str:
    if ball_data.get("is_wicket"):
        bowler = str(ball_data.get("bowler", "")).strip()
        return f"Wicket for {bowler}. A wicket has fallen." if bowler else "A wicket has fallen."
    if ball_data.get("is_wide"):
        return "Wide ball."
    if ball_data.get("is_no_ball"):
        return "No ball."
    runs = ball_data.get("runs")
    if runs == 0:
        return "No run."
    return f"{runs} run{'s' if runs != 1 else ''} scored."


def validate_ball_commentary(text: str | None, ball_data: dict) -> bool:
    if not isinstance(text, str):
        return False
    text = text.strip()
    if len(text) < 5 or len(text) > 500:
        return False

    lower = text.lower()
    forbidden = (
        " century ",
        " half-century ",
        " top scorer ",
        "match winning",
        "career",
        "record",
    )
    if any(term.strip() in f" {lower} " for term in forbidden):
        return False

    runs = ball_data.get("runs")
    if isinstance(runs, int):
        numbers = re.findall(r"\d+", text)
        allowed_numbers = {str(runs)}
        if ball_data.get("is_wicket"):
            allowed_numbers.update({"1"})
        if any(number not in allowed_numbers for number in numbers):
            return False

    bowler = str(ball_data.get("bowler", "")).strip()
    if ball_data.get("is_wicket") and bowler:
        if bowler.lower() not in lower:
            return False

    batsman = str(ball_data.get("batsman", "")).strip()
    supplied_names = {
        bowler.lower(),
        batsman.lower(),
    }
    known_name = re.findall(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)+\b", text)
    if any(name.lower() not in supplied_names for name in known_name):
        return False

    return True


def validate_verified_answer(generated: str | None, exact_answer: str) -> bool:
    if not isinstance(generated, str):
        return False
    generated = generated.strip()
    if not generated or len(generated) > 500:
        return False

    exact_numbers = set(re.findall(r"\d+(?:\.\d+)?", exact_answer))
    generated_numbers = set(re.findall(r"\d+(?:\.\d+)?", generated))
    if not generated_numbers.issubset(exact_numbers):
        return False

    generated_lower = generated.lower()
    exact_lower = exact_answer.lower()

    if "top scorer" in exact_lower:
        name_match = re.match(r"(.+?) is the top scorer with ", exact_answer)
        if name_match:
            name = name_match.group(1).strip()
            if name.lower() not in generated_lower:
                return False

    if "run rate" in exact_lower:
        run_rate_match = re.search(r"\d+(?:\.\d+)?", exact_answer)
        if run_rate_match and run_rate_match.group(0) not in generated:
            return False

    if "unavailable" in exact_lower:
        return "unavailable" in generated_lower

    name_pattern = r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)+\b"
    exact_names = {
        name.lower()
        for name in re.findall(name_pattern, exact_answer)
    }
    generated_names = {
        name.lower()
        for name in re.findall(name_pattern, generated)
    }
    if not generated_names.issubset(exact_names):
        return False

    if "top scorer" in exact_lower:
        name_match = re.match(r"(.+?) is the top scorer with ", exact_answer)
        if name_match:
            name = name_match.group(1).strip()
            if name.lower() not in generated_lower:
                return False

    return True


async def generate_verified_answer(exact_answer: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return exact_answer

    prompt = (
        "Rephrase only this exact verified cricket fact. "
        "Do not add, remove, calculate or infer any number or player name. "
        f"Verified fact: {exact_answer}"
    )
    generated = await call_gemini(prompt)
    if validate_verified_answer(generated, exact_answer):
        return generated[:500]
    return exact_answer


async def moderate_chat(message: str) -> bool:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return False

    prompt = (
        "Moderate this cricket fan chat message. "
        "Respond with exactly ABUSIVE or SAFE. "
        "ABUSIVE means threats, hate, sexual abuse, harassment, or severe profanity. "
        f"Message: {message}"
    )
    generated = await call_gemini(prompt)
    if generated not in ("SAFE", "ABUSIVE"):
        return False
    return generated == "SAFE"
