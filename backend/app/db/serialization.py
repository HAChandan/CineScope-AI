"""Convert database values into JSON-safe Python values.

Query results go into graph state (checkpointed) and over SSE, so every value must be
plain JSON: str, int, float, bool, None, list or dict.
"""

import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

JSONValue = str | int | float | bool | None | list["JSONValue"] | dict[str, "JSONValue"]


def to_json_safe(value: Any) -> JSONValue:
    """Recursively convert `value` to something `json.dumps` accepts.

    - Decimal → float (NaN/Infinity → None)
    - datetime/date/time → ISO 8601 string
    - timedelta → total seconds (float)
    - bytes/memoryview → "<binary>"
    - Enum → its value as a string
    - UUID → string
    - list/tuple/set → list; dict → dict with string keys
    - anything else unknown → str(value)
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "<binary>"
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [to_json_safe(v) for v in value]
    return str(value)
