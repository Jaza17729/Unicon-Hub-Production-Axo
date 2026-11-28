"""Offline validator for the keywords used by the two supplied contracts.

Not a general JSON Schema implementation. Unknown validation keywords fail closed.
"""
import json
import math
import re
from datetime import datetime
from pathlib import Path


def read_json(path):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result: raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON number")))


def validate(value, schema, path="$", check_keywords=True):
    allowed = {"$schema", "$id", "title", "description", "type", "properties", "required",
               "additionalProperties", "items", "minItems", "maxItems", "minLength", "maxLength",
               "pattern", "enum", "const", "minimum", "maximum", "uniqueItems", "oneOf",
               "allOf", "if", "then", "format"}
    if set(schema) - allowed: raise ValueError("Unsupported contract keyword")
    types = {"object": lambda x: type(x) is dict, "array": lambda x: type(x) is list,
             "string": lambda x: type(x) is str, "integer": lambda x: type(x) is int,
             "number": lambda x: type(x) in (int, float) and math.isfinite(x),
             "boolean": lambda x: type(x) is bool, "null": lambda x: x is None}
    if "type" in schema:
        expected = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(types[t](value) for t in expected): raise ValueError(f"{path}: invalid type")
    if "enum" in schema and value not in schema["enum"]: raise ValueError(f"{path}: enum")
    if "const" in schema and (value != schema["const"] or type(value) is not type(schema["const"])): raise ValueError(f"{path}: const")
    if isinstance(value, dict):
        if set(schema.get("required", [])) - value.keys(): raise ValueError(f"{path}: missing fields")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False and value.keys() - props.keys(): raise ValueError(f"{path}: unknown fields")
        for key, item in value.items():
            if key in props: validate(item, props[key], path + "." + key)
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", float("inf")): raise ValueError(f"{path}: array size")
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in value}) != len(value): raise ValueError(f"{path}: duplicate items")
        for i, item in enumerate(value): validate(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", float("inf")): raise ValueError(f"{path}: text size")
        if "pattern" in schema and not re.search(schema["pattern"], value): raise ValueError(f"{path}: pattern")
        if schema.get("format") == "date-time":
            if datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None: raise ValueError(f"{path}: timezone required")
    if type(value) in (int, float):
        if not math.isfinite(value) or value < schema.get("minimum", -float("inf")) or value > schema.get("maximum", float("inf")): raise ValueError(f"{path}: number range")
    for part in schema.get("allOf", []): validate(value, part, path)
    if "oneOf" in schema:
        successes = 0
        for part in schema["oneOf"]:
            try: validate(value, part, path); successes += 1
            except ValueError: pass
        if successes != 1: raise ValueError(f"{path}: oneOf")
    if "if" in schema:
        try: validate(value, schema["if"], path)
        except ValueError: pass
        else: validate(value, schema.get("then", {}), path)
