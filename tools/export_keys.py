"""Write Qt's names of the keys to ``src/retheme/data/keys.json`` (needs PyQt6)."""

import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence

OUT = Path(__file__).resolve().parent.parent / "src/retheme/data/keys.json"
names = {}
for key in Qt.Key:
    text = QKeySequence(key.value).toString(QKeySequence.SequenceFormat.PortableText)
    if len(text) > 1 and text.isprintable():
        names.setdefault(text, key.value)
OUT.write_text(json.dumps(names, indent=0, sort_keys=True) + "\n")
print(len(names), "keys")
