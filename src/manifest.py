"""Manifesto de auditoria (LGPD art. 37): registro encadeado das transformações."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


class Manifest:
    """Cadeia de hashes em JSONL: cada linha referencia o hash da anterior."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._prev = GENESIS
        if self.path.exists() and self.path.stat().st_size > 0:
            lines = self.path.read_text(encoding="utf-8").strip().splitlines()
            if lines:
                self._prev = json.loads(lines[-1])["hash"]

    def append(self, evento: str, **dados) -> dict:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "evento": evento,
            "dados": dados,
            "prev": self._prev,
        }
        payload = json.dumps(entry, sort_keys=True, ensure_ascii=False)
        entry["hash"] = hashlib.sha256((self._prev + payload).encode()).hexdigest()
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._prev = entry["hash"]
        return entry

    @staticmethod
    def verify(path: str | Path) -> bool:
        """Verifica a integridade da cadeia; False se algo foi alterado."""
        prev = GENESIS
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            h = e.pop("hash")
            payload = json.dumps(e, sort_keys=True, ensure_ascii=False)
            if hashlib.sha256((prev + payload).encode()).hexdigest() != h or e["prev"] != prev:
                return False
            prev = h
        return True
