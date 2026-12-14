"""Add hashes of packaged files for safe portable removal."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

if __name__ == "__main__":
    path = Path(sys.argv[1])
    prefix = path.stem + "/"
    with zipfile.ZipFile(path, "a") as archive:
        files = {f.filename[len(prefix):]: hashlib.sha256(archive.read(f)).hexdigest()
                 for f in archive.infolist() if f.filename.startswith(prefix) and not f.is_dir()}
        if "Start.cmd" not in files or "program-files.json" in files:
            raise ValueError("Unexpected archive")
        archive.writestr(prefix+"program-files.json", json.dumps(files, indent=2))
