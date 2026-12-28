"""Three read-only tools that read Gokul's files in platform/.

read_config            platform/configs/<service>.yaml
get_dependency_map     platform/dependencies.json
search_past_incidents  platform/incidents_history.json
"""
import json
import math
import re

import yaml

from tools.config import SERVICES, platform_dir
from tools.errors import PlatformUnavailable, ToolError
from tools.masking import mask

MAX_INCIDENTS = 20

# Very common words say nothing about which incident is similar.
_COMMON_WORDS = set("a an and are as at be been but by for from had has have in into is it its "
                    "no not of on or that the then there this to was were when which while with".split())


def _read_text(relative_path):
    """Open one file for reading only."""
    try:
        return (platform_dir() / relative_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PlatformUnavailable(f"Cannot read {relative_path}: {exc.strerror}") from exc


def _read_json(relative_path, expected_type):
    try:
        data = json.loads(_read_text(relative_path))
    except ValueError as exc:
        raise PlatformUnavailable(f"{relative_path} is not valid JSON") from exc
    if not isinstance(data, expected_type):
        raise PlatformUnavailable(f"{relative_path} does not have the expected format")
    return data


def read_config(service):
    """Return one service's settings, with secrets masked."""
    if service not in SERVICES:        # also stops paths such as ../../.env
        raise ToolError(f"No settings for {service!r}. Use one of: {', '.join(SERVICES)}")
    path = f"configs/{service}.yaml"
    try:
        settings = yaml.safe_load(_read_text(path))
    except yaml.YAMLError:
        # The original message can quote the file, so do not pass it on.
        raise PlatformUnavailable(f"{path} is not valid YAML") from None
    # Dates in YAML become text, so the result can always be saved as JSON.
    return mask(json.loads(json.dumps(settings or {}, default=str)))


def get_dependency_map(service=None):
    """Return {service: [services it depends on]} for one service, or for all."""
    dependencies = _read_json("dependencies.json", dict)
    if service is None:
        return mask(dependencies)
    if service not in dependencies:
        raise ToolError(f"Unknown service {service!r}. Use one of: {', '.join(dependencies)}")
    return mask({service: dependencies[service]})


def _words(text):
    """Split text into simple word stems, so "failing" also finds "failed"."""
    stems = set()
    for word in re.findall(r"[a-z0-9]+", str(text).lower()):
        if word not in _COMMON_WORDS:
            stems.add(re.sub(r"(ing|ed|es|s)$", "", word) if len(word) > 4 else word)
    return stems


def search_past_incidents(query, limit=5):
    """Return past incidents that share words with the query, best match first."""
    wanted = _words(query)
    if not wanted:
        raise ToolError("query needs at least one meaningful word, such as 'etl permission denied'")
    if not 1 <= limit <= MAX_INCIDENTS:
        raise ToolError(f"limit must be from 1 to {MAX_INCIDENTS}")
    incidents = [item for item in _read_json("incidents_history.json", list) if isinstance(item, dict)]
    word_sets = [_words(" ".join(str(value) for value in item.values())) for item in incidents]

    scored = []
    for item, words in zip(incidents, word_sets):
        score = 0.0
        for word in wanted & words:
            # A word found in few incidents is a stronger clue than one found in many.
            found_in = sum(word in other for other in word_sets)
            score += math.log(1 + len(incidents) / found_in)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return mask([item for _, item in scored[:limit]])
