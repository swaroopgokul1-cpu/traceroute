"""Numbered evidence for one incident."""
import copy
import threading

from tools.masking import mask
from tools.suspicious import is_suspicious

MAX_TEXT_CHARS = 2000


def _shorten(value):
    if isinstance(value, str) and len(value) > MAX_TEXT_CHARS:
        return value[:MAX_TEXT_CHARS] + f"... [cut, {len(value)} characters in total]"
    if isinstance(value, list):
        return [_shorten(v) for v in value]
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    return value


class EvidenceStore:
    def __init__(self):
        self._items = {}
        self._lock = threading.Lock()

    def add(self, tool, args, result):
        """Mask, number and store a result. Returns the wrapped record.

        The record also has "suspicious_content": True if the result contains text
        that reads like an order to the AI. Otherwise that key is left out.
        """
        # Check the full text: shortening could cut the suspicious part off.
        suspicious = is_suspicious(result)
        # Mask first: shortening first could cut a secret in half and hide it
        # from the masking patterns.
        args, result = _shorten(mask(args)), _shorten(mask(result))
        with self._lock:
            evidence_id = f"E{len(self._items) + 1}"
            self._items[evidence_id] = {
                "evidence_id": evidence_id, "tool": tool, "args": args, "result": result}
            if suspicious:
                self._items[evidence_id]["suspicious_content"] = True
            return copy.deepcopy(self._items[evidence_id])

    def get(self, evidence_id):
        """Return the record, or None if the ID was never issued."""
        return copy.deepcopy(self._items.get(evidence_id))
