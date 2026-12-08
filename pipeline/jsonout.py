import json, re

def parse(text):
    """Pull the first JSON object/array out of a model reply. Tolerates prose before or after it
    (a trailing remark after the JSON used to fail the whole step with 'Extra data')."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    dec = json.JSONDecoder()
    err = None
    for i, ch in enumerate(text):
        if ch in "{[":
            try:
                return dec.raw_decode(text, i)[0]
            except json.JSONDecodeError as e:
                err = err or e
    raise err or json.JSONDecodeError("no JSON in reply", text, 0)
