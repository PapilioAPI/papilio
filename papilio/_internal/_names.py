import re
from keyword import iskeyword


def names(value: str) -> tuple[str, str]:
    """Accept a CLI spelling and return its command and import names."""
    package = value.replace("-", "_")
    if iskeyword(package) or not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", package):
        raise ValueError(f"Invalid name: {value!r}")
    return package.replace("_", "-"), package
