"""Run after editing config/sources.yaml or web/site: refresh the outlet list in the app and copy the app to the root."""
import json, re, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from newsinshorts import sources
app = ROOT / "web/site/app.js"
app.write_text(re.sub(r"let publishers = \{.*?\};", lambda m: "let publishers = " + json.dumps(sources.publishers(), ensure_ascii=False) + ";", app.read_text(encoding="utf-8"), count=1, flags=re.S), encoding="utf-8")
for f in (ROOT / "web/site").iterdir():
    shutil.copy(f, ROOT / f.name)
