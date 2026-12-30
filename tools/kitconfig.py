"""Read config.js from Python, so every tool takes names from one place.

config.js is written as a plain "key": value object so that the browser and
these tools can both read it. This module finds the object, forgives a
trailing comma or a // comment line, and returns a dict.

Use:
    from kitconfig import load_config
    cfg = load_config()
    cfg["brand_name"]
"""

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.js")
MARKER = "window.KIT_CONFIG"


class ConfigError(Exception):
    """config.js could not be read as a plain object."""


def parse_config_text(text):
    """Return the config dict from the text of config.js."""
    start = text.find(MARKER)
    if start < 0:
        raise ConfigError("config.js must contain '%s = { ... };'" % MARKER)
    open_at = text.find("{", start)
    close_at = text.rfind("}")
    if open_at < 0 or close_at < open_at:
        raise ConfigError("config.js: could not find the { ... } object")
    body = text[open_at:close_at + 1]
    # Drop whole-line // comments (a URL such as https:// never starts a line).
    body = "\n".join(
        line for line in body.splitlines() if not line.lstrip().startswith("//")
    )
    # Forgive a comma before a closing bracket.
    body = re.sub(r",(\s*[}\]])", r"\1", body)
    try:
        data = json.loads(body)
    except ValueError as err:
        raise ConfigError(
            'config.js is not a plain "key": value object: %s. '
            "Use double quotes and keep comments above the object." % err
        )
    if not isinstance(data, dict):
        raise ConfigError("config.js: the config must be an object")
    return data


def load_config(path=None):
    """Read config.js (or another path) and return its values as a dict."""
    with open(path or CONFIG_PATH, encoding="utf-8") as handle:
        return parse_config_text(handle.read())


def is_filled(value):
    """True when a person has put a real value in place of a placeholder."""
    if not isinstance(value, str):
        return value not in (None, [], {})
    value = value.strip()
    return bool(value) and not (value.startswith("[") and value.endswith("]"))


if __name__ == "__main__":
    config = load_config()
    for key in sorted(config):
        mark = "ok     " if is_filled(config[key]) else "TO FILL"
        print("%s  %s = %r" % (mark, key, config[key]))
