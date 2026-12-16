"""Build the installable plugin ZIP from plugin/ (no keys inside, ever)."""
import os, zipfile
ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC = os.path.join(ROOT, "plugin")
OUT = os.path.join(ROOT, "dist", "calibre_kr_metadata.zip")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name in sorted(os.listdir(SRC)):
        if name.endswith((".py", ".txt")):
            z.write(os.path.join(SRC, name), name)
print(OUT)
