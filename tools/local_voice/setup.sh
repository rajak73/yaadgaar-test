#!/bin/bash
# Puts the local Hindi voice in its own folder, outside this repo (about 500 MB).
#   tools/local_voice/setup.sh            uses ~/kit-voice, or the folder in KIT_VOICE_DIR
# It downloads Python packages from pypi.org and two model files from the kokoro-onnx project on
# github.com, and checks the model files against the sums below. Run it again at any time: what is
# already there is kept. After this, the voice needs no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
folder="${KIT_VOICE_DIR:-$HOME/kit-voice}"
python="${PYTHON:-python3}"
from="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"

"$python" -c 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] < (3, 15))' || {
  echo "The voice needs Python 3.10 to 3.14. Name one with PYTHON=/path/to/python3.13 $0"; exit 2; }

sum_of() { "$python" -c 'import hashlib,sys; h=hashlib.sha256()
with open(sys.argv[1],"rb") as f:
    for part in iter(lambda: f.read(1<<20), b""): h.update(part)
print(h.hexdigest())' "$1"; }

get() {  # name, expected SHA-256
  local file="$folder/models/$1"
  if [ -f "$file" ] && [ "$(sum_of "$file")" = "$2" ]; then echo "$1 is already here."; return; fi
  echo "Getting $1"
  curl -fL --retry 2 -o "$file.part" "$from/$1"
  [ "$(sum_of "$file.part")" = "$2" ] || { echo "$1 is not the file this kit was tested with. Nothing was kept."
    rm -f "$file.part"; exit 1; }
  mv "$file.part" "$file"
}

mkdir -p "$folder/models"
get voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d
get kokoro-v1.0.onnx beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a
[ -x "$folder/venv/bin/python" ] || "$python" -m venv "$folder/venv"
"$folder/venv/bin/python" -m pip --version >/dev/null 2>&1 || "$folder/venv/bin/python" -m ensurepip >/dev/null
"$folder/venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$here/requirements.txt"
echo "The local voice is in $folder. Try: python3 tools/voice.py providers"
