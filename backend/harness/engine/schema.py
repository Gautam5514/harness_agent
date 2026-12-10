"""JSON-schema helpers and the guard that repairs model output."""

import json


def obj(**props):
    return {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}


def arr(item):
    return {"type": "array", "items": item}


STR = {"type": "string"}
INT = {"type": "integer"}


def enum(*values):
    return {"type": "string", "enum": list(values)}


def clean_items(items, item_schema):
    """Model output -> list of dicts with every field present and the right type.

    Guards against items arriving as a JSON string, as strings instead of objects,
    or with missing or wrongly typed fields, so one odd reply cannot crash a task.
    Enum fields fall back to their first value when the model invents a new one.
    """
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except ValueError:
            return []
    if isinstance(items, dict):
        items = items.get("items", [items])
    if not isinstance(items, list):
        return []
    props = item_schema["properties"]
    cleaned = []
    for item in items:
        if isinstance(item, str):
            try:
                item = json.loads(item)
            except ValueError:
                continue
        if not isinstance(item, dict):
            continue
        row = {}
        for key, spec in props.items():
            value = item.get(key)
            if spec["type"] == "integer":
                try:
                    row[key] = int(float(value))
                except (TypeError, ValueError):
                    row[key] = 0
            else:
                row[key] = "" if value is None else str(value).strip()
                if "enum" in spec and row[key] not in spec["enum"]:
                    row[key] = spec["enum"][0]
        cleaned.append(row)
    return cleaned
