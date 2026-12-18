import re

_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_address(value: str) -> bool:
    """Cheap sanity check (not a full RFC 5322 validator)."""
    return bool(_ADDRESS.match(value or ""))
