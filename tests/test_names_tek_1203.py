"""12-03: production learned "Tech" -> "Tek" (state/pronunciations.json) and from then on the D-57 check read the
Turkish word "tek" ("tek komutla") as a misspelt "Tech": 3 pre-production tests went red and any real carousel
with "Tek" in it would have been refused. A spoken form that is an ordinary Turkish word is never a misspelling."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from names import phonetic_spellings  # noqa: E402


def test_turkish_tek_is_not_a_misspelt_tech():
    lex = {"Tech": "Tek", "Claude": "Klod"}
    assert phonetic_spellings("Tek komutla tüm dosyayı düzenliyor.", "tek bir adım", lex=lex) == []


def test_real_spoken_names_are_still_caught():
    lex = {"Tech": "Tek", "Claude": "Klod"}
    assert phonetic_spellings("Klod yeni özelliği açtı.", lex=lex) == ["Klod (yazılışı: Claude)"]
