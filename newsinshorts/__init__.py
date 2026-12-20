"""NewsInShorts: official sources in, verified vertical news shorts out."""
from pathlib import Path
import os
ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("NIS_DATA", ROOT / "data"))
FONTS = ROOT / "assets" / "fonts"
