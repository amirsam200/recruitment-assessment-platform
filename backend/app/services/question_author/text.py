"""Persian text normalization, tokenization and chunking (Spec 11 §3-4). Pure functions."""

from __future__ import annotations

import re

ZWNJ = "‌"
CHUNK_TARGET_CHARS = 800
CHUNK_OVERLAP_CHARS = 120
# A heading starts a new chunk once the current chunk has at least this much text.
HEADING_FLUSH_CHARS = 200

_CHAR_MAP = str.maketrans({
    "\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9",  # Arabic yeh/alef maksura/kaf -> Persian
    "\u00a0": " ", "\u200f": "", "\u200e": "", "\ufeff": "",  # nbsp, RLM, LRM, BOM
})
# Matching only: stored text keeps its digits and spelling.
_TOKEN_MAP = str.maketrans({
    "\u06c0": "\u0647",  # heh with yeh above -> heh
    **{chr(0x06F0 + d): str(d) for d in range(10)},  # Persian digits
    **{chr(0x0660 + d): str(d) for d in range(10)},  # Arabic-Indic digits
})
_INLINE_SPACE = re.compile(r"[ \t\f\v]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_HEADING = re.compile(r"^#{1,6}\s")
_SENTENCE_END = re.compile(r"(?<=[.!?؟؛])\s+|\n")
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)

STOPWORDS = frozenset({
    # Persian
    "و", "در", "به", "از", "که", "این", "آن", "با", "را", "برای", "است", "هست", "یک", "تا", "بر", "هم",
    "یا", "اگر", "باید", "می", "نمی", "ها", "های", "هایی", "هر", "شود", "شوند", "شده", "شد", "کند", "کنند",
    "کرد", "بود", "باشد", "ای", "ی", "چه", "روی", "پس", "نیز", "اما", "دیگر", "همه", "خود", "وی", "او",
    "ما", "شما", "آنها", "اینکه", "چون", "بین", "پیش", "پس", "بعد", "قبل", "طور", "کنید", "دهید", "شوید",
    "تر", "ترین", "سپس", "یعنی", "هیچ", "مورد", "موارد",
    # English
    "the", "a", "an", "of", "to", "and", "or", "in", "on", "is", "are", "for", "with", "be", "by", "at",
})


def normalize_fa(text: str) -> str:
    """Unify Arabic/Persian letters and digits, keep ZWNJ, collapse inline whitespace, keep paragraphs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").translate(_CHAR_MAP)
    lines = [_INLINE_SPACE.sub(" ", line).strip() for line in text.split("\n")]
    return _MANY_NEWLINES.sub("\n\n", "\n".join(lines)).strip()


def tokenize(text: str) -> list[str]:
    """Normalized lower-case words; ZWNJ splits words (so plural suffixes become stopwords)."""
    normalized = normalize_fa(text).translate(_TOKEN_MAP).lower().replace(ZWNJ, " ")
    return [t for t in _TOKEN.findall(normalized) if len(t) > 1 and t not in STOPWORDS]


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _blocks(text: str) -> list[str]:
    """Paragraphs split on blank lines; a Markdown heading line is always its own block."""
    blocks: list[str] = []
    for paragraph in text.split("\n\n"):
        current: list[str] = []
        for line in paragraph.split("\n"):
            if _HEADING.match(line):
                if current:
                    blocks.append("\n".join(current))
                    current = []
                blocks.append(line)
            elif line:
                current.append(line)
        if current:
            blocks.append("\n".join(current))
    return blocks


def _split_long(block: str, target: int) -> list[str]:
    """Split an over-long block on sentence ends, then on words, into pieces <= target."""
    pieces: list[str] = []
    current = ""
    for sentence in (s.strip() for s in _SENTENCE_END.split(block)):
        if not sentence:
            continue
        words = [sentence] if len(sentence) <= target else sentence.split(" ")
        for unit in words:
            while len(unit) > target:  # a single word longer than target
                if current:
                    pieces.append(current)
                    current = ""
                pieces.append(unit[:target])
                unit = unit[target:]
            joiner = " " if current else ""
            if len(current) + len(joiner) + len(unit) > target:
                pieces.append(current)
                current = unit
            else:
                current += joiner + unit
    if current:
        pieces.append(current)
    return pieces


def _tail(text: str, size: int) -> str:
    """The last ~size characters of text, starting at a word boundary."""
    if len(text) <= size:
        return text
    tail = text[-size:]
    space = tail.find(" ")
    return tail[space + 1:] if 0 <= space < len(tail) - 1 else tail


def chunk_text(text: str, target: int = CHUNK_TARGET_CHARS, overlap: int = CHUNK_OVERLAP_CHARS) -> list[str]:
    """Pack paragraphs into ~target-char chunks; size-based splits carry ~overlap chars of context."""
    normalized = normalize_fa(text)
    pieces: list[tuple[str, bool]] = []
    for block in _blocks(normalized):
        is_heading = bool(_HEADING.match(block))
        if len(block) <= target:
            pieces.append((block, is_heading))
        else:
            pieces.extend((p, False) for p in _split_long(block, target))

    chunks: list[str] = []
    current = ""
    for piece, is_heading in pieces:
        if current and is_heading and len(current) >= HEADING_FLUSH_CHARS:
            chunks.append(current)
            current = piece
        elif current and len(current) + 2 + len(piece) > target:
            chunks.append(current)
            tail = _tail(current, overlap)
            current = f"{tail}\n\n{piece}" if tail and not is_heading else piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks
