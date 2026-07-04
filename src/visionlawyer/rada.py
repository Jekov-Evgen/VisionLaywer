"""Перевірка актуальності редакції кодексу на zakon.rada.gov.ua.

Порівнює дату редакції проіндексованого тексту (з імені файлу) з поточною
редакцією на сайті. Best-effort: будь-який збій -> None (не блокує роботу бота).

Мережеві запити — через stdlib (urllib), без нових залежностей.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.request

_UA = "Mozilla/5.0 (compatible; VisionLawyer/1.0)"
# "Редакція</b> від <span class="dat0"><b>25.05.2026"
_EDITION_RE = re.compile(
    r"Редакція</b>\s*від\s*<span class=\"dat0\"><b>(\d{2})\.(\d{2})\.(\d{4})"
)


def _fetch_edition(law_no: str, timeout: float) -> str | None:
    enc = urllib.parse.quote(law_no, safe="/-")
    url = f"https://zakon.rada.gov.ua/laws/show/{enc}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            html = r.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return None
    m = _EDITION_RE.search(html)
    if not m:
        return None
    d, mo, y = m.groups()
    return f"{y}-{mo}-{d}"


def latest_edition(law_no: str, timeout: float = 15.0) -> str | None:
    """Повертає поточну редакцію закону на rada як 'YYYY-MM-DD' або None.

    У метаданих номер закону інколи має «_» замість «/» (напр. «213_95-ВР»),
    а rada очікує слеш — тому пробуємо обидва варіанти.
    """
    if not law_no:
        return None
    candidates = [law_no]
    if "_" in law_no:
        candidates.append(law_no.replace("_", "/"))
    for cand in candidates:
        edition = _fetch_edition(cand, timeout)
        if edition:
            return edition
    return None


def check(law_no: str, indexed_edition: str) -> dict:
    """Повертає {latest, indexed, outdated, ok}.

    outdated=True, якщо на сайті новіша редакція, ніж проіндексована.
    ok=False, якщо не вдалося перевірити.
    """
    latest = latest_edition(law_no)
    if not latest:
        return {"latest": None, "indexed": indexed_edition, "outdated": False, "ok": False}
    outdated = bool(indexed_edition) and latest > indexed_edition
    return {"latest": latest, "indexed": indexed_edition, "outdated": outdated, "ok": True}