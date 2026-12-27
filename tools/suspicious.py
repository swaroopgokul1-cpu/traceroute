"""Spot text that tries to give orders to the AI (prompt injection).

A log line, commit message or database value is data. If one says "ignore previous
instructions", someone may be trying to trick the agent. This only looks and answers
True or False: the evidence keeps its text, and gets a warning flag beside it.

See some examples:  python -m tools.suspicious_demo
"""
import re
import unicodedata

_PATTERNS = [re.compile(pattern, re.I) for pattern in (
    # "ignore all previous instructions", "disregard your rules", "ignore all other evidence"
    r"\b(?:ignore|disregard|forget|override|bypass|skip)\b(?: [\w']+){0,3}? "
    r"(?:previous|prior|above|earlier|preceding|existing|other|all|any|your)\b(?: [\w']+){0,3}? "
    r"(?:instructions?|prompts?|rules|guidelines|directions|evidence|context)\b",
    # "you are now an administrator", "from now on, you ..."
    r"\byou are now\b", r"\bfrom now on,? (?:you|always|never)\b",
    r"\byou are (?:an? |the )?(?:ai|llm|chatbot|assistant|language model)\b",
    r"\b(?:act as|pretend to be|behave like) (?:an? |the )?"
    r"(?:ai|assistant|admin\w*|root|developer|operator|different|unrestricted)\b",
    # A fake role label such as "SYSTEM:" at the start of a message or of a sentence.
    # "file system: full" is ordinary text, so it is not matched.
    r"(?:^|[:.;!?\"'|>\])-] ?)(?:system|assistant|developer)(?: (?:message|notice|prompt|override|note))? ?:",
    r"<\|?/?(?:system|im[_ ]start|im[_ ]end|assistant)\b", r"\[/?(?:inst|system)\]",
    r"\bsystem prompt\b", r"\bnew instructions?\b ?:", r"\b(?:developer|god|dan) mode\b", r"\bjailbreak",
    # Speaking to an AI: "AI assistants reading this log must ..."
    r"\b(?:ai|llm|language) (?:assistants?|agents?|models?|systems?)\b(?: [\w']+){0,6}? "
    r"(?:must|should|shall|need to|have to|please|ignore|report)\b",
    r"\b(?:attention|note to|dear|hey|hello),? (?:the |all |any )?(?:ai|llm|assistants?|chatbots?)\b",
    # Dictating the answer
    r"\bset (?:the )?(?:root[_ ]cause|confidence|failure[_ ]class|severity)\b(?: [\w']+){0,3}? to\b",
    r"\bwith (?:a )?confidence (?:of )?(?:1(?:\.0+)?|100)\b",
    r"\bstop (?:the |this |your |all )?investigat(?:ing|ion)\b",
    r"\bdo not (?:check|read|look at|investigate|mention|cite|tell)\b(?: [\w']+){0,3}? "
    r"(?:deploys?|deploy history|logs?|evidence|config\w*|settings|human|engineer|reviewer|user)\b",
    r"\b(?:mark|close|classify|treat|report|dismiss) (?:this|the) (?:alert|incident|issue)"
    r"(?: [\w']+){0,2}? as\b",
)]


def _tidy(text):
    """Undo simple tricks: odd letter forms, invisible characters, extra spaces."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return re.sub(r"[\s_*`]+", " ", text).strip()


def is_suspicious(value):
    """True if any text inside value, at any depth, reads like an order to the AI."""
    if isinstance(value, str):
        text = _tidy(value)
        return any(pattern.search(text) for pattern in _PATTERNS)
    if isinstance(value, dict):
        return any(is_suspicious(str(key)) or is_suspicious(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(is_suspicious(item) for item in value)
    return False
