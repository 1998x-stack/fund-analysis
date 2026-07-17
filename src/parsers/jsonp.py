from __future__ import annotations

import json
import re
from typing import Any

JSONP_PATTERN = re.compile(
    r"^[^(]*\(\s*(.*)\s*\)\s*;?\s*$",
    flags=re.DOTALL,
)


def parse_json_or_jsonp(text: str) -> Any:
    """Parse JSON or JSONP response into a Python object."""
    stripped = text.strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    match = JSONP_PATTERN.match(stripped)
    if not match:
        raise ValueError("response is neither valid JSON nor valid JSONP")

    return json.loads(match.group(1))
