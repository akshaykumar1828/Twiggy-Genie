"""Verify the official challenge fixtures without extracting untrusted archive paths."""
import argparse
import hashlib
import io
from pathlib import Path
import urllib.request
import zipfile

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
DIGESTS = {
    "restaurants.json": "4b5456c2fc5d90e8f641a93bf0ed376503597e3eab25f3b7b5b1142235eaed08",
    "dishes.json": "c83e1dea36bc499cc46e5b01205694a7c3315d16720ab6caea08b3ed15b15c23",
    "intents.json": "9135aee90a94cc974c912253203610d96d07e3c94f9afa4b1b42bd012df0a2bc",
}
ROOT = Path(__file__).resolve().parents[1] / ".catalogue"


def verify(name, data):
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"Unexpected {name}. Use the original, unmodified v1 dataset.")
    return data


def prepare(source=None):
    if source and source.is_dir():
        files = {name: verify(name, (source / name).read_bytes()) for name in DIGESTS}
    else:
        if not source:
            with urllib.request.urlopen(URL, timeout=45) as response:
                source = io.BytesIO(response.read(2_000_000))
        with zipfile.ZipFile(source) as archive:
            files = {}
            for name in DIGESTS:
                with archive.open("twiggy_genie_v1/" + name) as entry:
                    files[name] = verify(name, entry.read(1_000_000))
    ROOT.mkdir(exist_ok=True)
    for name, data in files.items():
        (ROOT / name).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?", type=Path)
    prepare(parser.parse_args().source)
    print("Verified all three v1 fixtures")
