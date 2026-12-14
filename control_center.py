"""Private control-center authentication and input validation helpers."""
import hmac

MIN_CONTROL_TOKEN_LENGTH = 32
MAX_CONTROL_PROMPT_LENGTH = 2500


def is_authorized(configured_token: str, authorization_header: str) -> bool:
    """Fail closed unless a sufficiently strong server-side token is configured."""
    configured = (configured_token or "").strip()
    header = (authorization_header or "").strip()
    if len(configured) < MIN_CONTROL_TOKEN_LENGTH or not header.startswith("Bearer "):
        return False
    supplied = header[7:].strip()
    if not supplied:
        return False
    return hmac.compare_digest(configured, supplied)


def clean_control_prompt(value) -> str:
    """Bound chat input without treating user text as trusted instructions."""
    if not isinstance(value, str):
        return ""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > MAX_CONTROL_PROMPT_LENGTH:
        return ""
    return cleaned
