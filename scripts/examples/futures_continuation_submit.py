"""B3 research-role submission program for one precomputed synthetic H4 row."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.stdout.buffer.write(Path("/input").read_bytes())
