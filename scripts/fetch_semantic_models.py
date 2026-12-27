"""Explicit, pinned download of public Apache-2.0 model weights; no runtime HTTP."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

MANIFEST=Path(__file__).resolve().parents[1]/"fixtures"/"semantic-models.json"

def fetch(root):
    manifest=json.loads(MANIFEST.read_text())
    for name,spec in manifest.items():
        target=root/name
        target.mkdir(parents=True,exist_ok=True)
        for filename,expected in spec["files"].items():
            path=target/filename
            if path.exists():
                with path.open("rb") as f:
                    if hashlib.file_digest(f,"sha256").hexdigest()==expected:
                        continue
                raise RuntimeError(f"Refusing to replace wrong-checksum model: {name}/{filename}")
            remote="onnx/"+filename if filename.endswith(".onnx") else filename
            url=f"https://huggingface.co/{spec['repository']}/resolve/{spec['revision']}/{remote}"
            with tempfile.NamedTemporaryFile(dir=target,delete=False) as f:
                temp=Path(f.name)
                try:
                    with urlopen(url,timeout=120) as response:
                        total=0
                        digest=hashlib.sha256()
                        while block:=response.read(65536):
                            total+=len(block)
                            if total>100*1024*1024:
                                raise RuntimeError("Pinned model exceeds download bound")
                            digest.update(block); f.write(block)
                    if digest.hexdigest()!=expected:
                        raise RuntimeError("Pinned model checksum mismatch")
                    f.flush()
                    temp.replace(path)
                finally:
                    temp.unlink(missing_ok=True)
            print(f"Verified {name}/{filename}")

if __name__=="__main__":
    fetch(Path(sys.argv[1] if len(sys.argv)==2 else ".models"))
