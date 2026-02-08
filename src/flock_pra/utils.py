import re


def slugify(text: str) -> str:
    """Convert department name to a filesystem-safe slug."""
    text = text.lower()
    text = re.sub(r"[''']s\b", "s", text)  # possessives
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")
