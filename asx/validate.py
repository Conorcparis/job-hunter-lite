"""validate_output(data, schema) -> (ok, errors). jsonschema if installed, else a basic fallback."""
try:
    import jsonschema
except ImportError:
    jsonschema = None

_T = {"object": dict, "array": list, "string": str, "number": (int, float),
      "integer": int, "boolean": bool, "null": type(None)}

def _basic(data, s, path="$"):
    errs, t = [], s.get("type")
    ts = t if isinstance(t, list) else [t] if t else []
    if ts and not any(isinstance(data, _T.get(x, object)) for x in ts): return [f"{path}: expected {t}"]
    if "enum" in s and data not in s["enum"]: return [f"{path}: not in enum"]
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in s and data < s["minimum"]: errs.append(f"{path}: below minimum")
        if "maximum" in s and data > s["maximum"]: errs.append(f"{path}: above maximum")
    if isinstance(data, dict):
        errs += [f"{path}: missing '{k}'" for k in s.get("required", []) if k not in data]
        for k, sub in s.get("properties", {}).items():
            if k in data: errs += _basic(data[k], sub, f"{path}.{k}")
    if isinstance(data, list) and "items" in s:
        for i, x in enumerate(data): errs += _basic(x, s["items"], f"{path}[{i}]")
    return errs

def validate_output(data, schema):
    if not schema: return True, []
    if jsonschema:
        v = jsonschema.Draft202012Validator(schema)
        errs = [f"{'/'.join(map(str, e.path)) or '$'}: {e.message}" for e in v.iter_errors(data)]
    else:
        errs = _basic(data, schema)
    return not errs, errs
