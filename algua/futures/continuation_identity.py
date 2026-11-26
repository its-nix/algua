"""Source identity for the H4 recipe across its statistics extraction."""

from hashlib import sha256
from pathlib import Path

# Only the exact byte-for-byte split of roadmap 463785a represents the original recipe.
_SPLIT_SHA256 = "cc26e280259dab293ee63536cfa73cd6010774edeed91480dd18542e021fca06"
_ORIGINAL_SHA256 = "1e6404da7ae17d6747cb36743d146689495dbeead37c15cdd15afccaba8e7bf8"


def recipe_sha256(recipe: Path) -> str:
    statistics = recipe.with_name("continuation_statistics.py")
    hashes = (sha256(path.read_bytes()).digest() for path in (recipe, statistics))
    fingerprint = sha256(b"".join(hashes)).hexdigest()
    return _ORIGINAL_SHA256 if fingerprint == _SPLIT_SHA256 else fingerprint
