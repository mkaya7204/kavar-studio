"""#60 watch (user 12-06: "bu durumu takip eden ... sadece bilgi versin ki böyle bir durum olduğunda ... sistemin nasıl
davranış gösterdiğini görüp ... varsayım yapmadan üzerine konuşuruz"). When a post has no real picture and pictures are
MADE for it, every step is written down: why, what was drawn by which route in how long, errors, the editor's verdict,
whether it was queued. It only records: it never catches, blocks, retries or changes what the system does, and a
failure to write is ignored. `python daily.py made` and every fetch / production log show it.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "state" / "made_watch.jsonl"


def record(event: str, **fields) -> None:
    """One row: event = start (no real picture, drawing begins) / drawn / verdict / crash."""
    try:
        row = {"at": datetime.now().isoformat(timespec="seconds"), "event": event, **fields}
        print(f"   [made-watch] {event}: " + ", ".join(f"{k}={str(v)[:160]}" for k, v in fields.items()), flush=True)
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    except Exception:  # noqa: BLE001  the watch never changes what the system does
        pass


def rows(days: int = 2) -> list[dict]:
    since = datetime.now() - timedelta(days=days)
    out = []
    try:
        for line in LOG.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if datetime.fromisoformat(row["at"]) >= since:
                    out.append(row)
            except (ValueError, KeyError):
                continue
    except OSError:
        return []
    return out


def report(days: int = 2) -> list[str]:
    """Plain lines for the "yükle" report; one line saying nothing happened when nothing did."""
    found = rows(days)
    if not found:
        return [f"made pictures (#60 watch): none in the last {days} days (every post had its own picture)"]
    lines = [f"made pictures (#60 watch), last {days} days: {len(found)} events"]
    for r in found:
        rest = ", ".join(f"{k}={str(v)[:200]}" for k, v in r.items() if k not in ("at", "event"))
        lines.append(f"   {r['at']} {r['event']}: {rest}")
    return lines
