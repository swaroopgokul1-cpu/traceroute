"""Mask secrets and personal data in any tool output.

mask(value) accepts strings, lists and dicts, at any depth. Masking twice
gives the same result as masking once.
"""
import re

SECRET = "[MASKED_SECRET]"

_PASSWORD_NAME = r"(?:password|passwd|passphrase|pwd|secret)[\w-]{0,40}"
_KEY_NAME = (r"(?:(?:api|access|private|signing|encryption|account|master|auth|session|ssh)[_-]?key"
             r"|token|credentials?)")
# "pass" on its own or after _ . or -, so "db_pass" is hidden but "compass" is not.
_SHORT_PASS = r"(?<![a-z0-9])pass"

# Applied in this order.
_RULES = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
     "[MASKED_PRIVATE_KEY]"),
    # scheme://user:pass@host -> the host stays, because it helps diagnosis
    (re.compile(r"(\b[a-z][a-z0-9+.-]{1,30}://)(?!\[MASKED)[^\s\"'<>]*@", re.I),
     r"\1[MASKED_CREDENTIALS]@"),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*"), "[MASKED_TOKEN]"),
    (re.compile(r"\b(?:sk-[\w-]{12,}|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}"
                r"|AIza[\w-]{30,}|xox[a-z]-[\w-]{10,}|glpat-[\w-]{15,}|hf_\w{20,}|gsk_\w{20,})"),
     "[MASKED_API_KEY]"),
    # The whole path of a Slack webhook link is a secret
    (re.compile(r"(\bhooks\.slack\.com/)(?!\[MASKED)[^\s\"'<>\\]+", re.I), r"\1[MASKED_TOKEN]"),
    (re.compile(r"(\bauthorization\\?[\"']?\s*[:=]\s*\\?[\"']?(?:(?:bearer|basic|token)\s+)?)"
                r"(?!\[MASKED|(?:bearer|basic|token)\s)[^\s\"'\\]+", re.I), r"\1[MASKED_TOKEN]"),
    (re.compile(r"(\bbearer\s+)(?!\[MASKED)[\w.~+/=-]{8,}", re.I), r"\1[MASKED_TOKEN]"),
    # password="two words"  /  "api_key": "abc"
    (re.compile(rf"((?:{_PASSWORD_NAME}|{_KEY_NAME})\\?[\"']?\s*[:=]\s*\\?([\"']))"
                r"(?!\[MASKED).+?(?=\\?\2|\Z)", re.I | re.S), rf"\1{SECRET}"),
    # password=abc  /  DB_TOKEN: abc
    (re.compile(rf"((?:{_PASSWORD_NAME}|{_KEY_NAME})\\?[\"']?\s*[:=]\s*)"
                r"(?!\[MASKED)[^\s\"'\\]+", re.I), rf"\1{SECRET}"),
    # pass=abc. Not "pass: abc", because "PASS: all checks" is ordinary text.
    (re.compile(rf"({_SHORT_PASS}=\\?[\"']?)(?!\[MASKED)[^\s\"'\\]+", re.I), rf"\1{SECRET}"),
    (re.compile(r"\b[A-Z0-9][A-Z0-9._%+-]{0,63}@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+", re.I), "[MASKED_EMAIL]"),
]

# 12-digit ID numbers such as Aadhaar: 234567890123, 2345 6789 0123, 2345-6789-0123
_ID_NUMBER = re.compile(r"(?<![\w.+-])(?:\d{12}|[2-9]\d{3}([ -])\d{4}\1\d{4})(?![\w-]|\.\d)")

_PHONE = re.compile(
    r"(?<![\w.+-])(?:"
    r"\+\d{1,3}[\s.-]?\(?\d{2,5}\)?(?:[\s.-]?\d{2,5}){1,3}"    # +91 98765 43210
    r"|(?:0|91[\s-])?[6-9]\d{4}[\s-]?\d{5}"                     # 9876543210, 91 98765 43210 (India)
    r"|\(\d{3}\)\s?\d{3}[\s.-]\d{4}|\d{3}[.-]\d{3}[.-]\d{4}"    # (415) 555-0132
    r")(?![\w-]|\.\d)")

_SENSITIVE_FIELD = re.compile(rf"{_PASSWORD_NAME}$|{_KEY_NAME}$|{_SHORT_PASS}$|authorization$", re.I)
_SENSITIVE_NAME = re.compile(rf"[\w.-]*(?:{_PASSWORD_NAME}|{_KEY_NAME})", re.I)
_CHANGE_FIELDS = {"old", "new", "from", "to", "before", "after", "value", "old_value", "new_value"}


def _mask_phone(match):
    digits = sum(ch.isdigit() for ch in match.group())
    return "[MASKED_PHONE]" if digits >= 10 else match.group()


def mask_text(text):
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    text = _ID_NUMBER.sub("[MASKED_ID_NUMBER]", text)
    return _PHONE.sub(_mask_phone, text)


def _hide(value):
    return value if value is None or value == "" or isinstance(value, bool) else SECRET


def mask(value):
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, int) and not isinstance(value, bool):
        # YAML reads "phone: 9876543210" as a number, not as text
        text = mask_text(str(value))
        return value if text == str(value) else text
    if isinstance(value, (list, tuple)):
        return [mask(item) for item in value]
    if isinstance(value, dict):
        # {"key": "DB_PASSWORD", "old": "a", "new": "b"}: hide old and new too
        names_a_secret = any(isinstance(v, str) and _SENSITIVE_NAME.fullmatch(v)
                             for v in value.values())
        result = {}
        for key, item in value.items():
            name = str(key)
            hidden = _SENSITIVE_FIELD.search(name) or (
                names_a_secret and name.lower() in _CHANGE_FIELDS)
            if hidden and isinstance(item, dict):
                result[mask_text(name)] = {str(k): _hide(v) for k, v in item.items()}
            else:
                result[mask_text(name)] = _hide(item) if hidden else mask(item)
        return result
    return value
