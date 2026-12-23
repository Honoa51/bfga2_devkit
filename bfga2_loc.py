"""
Battlefleet Gothic Armada 2 modkit module.

Processes Localization Files
"""
from typing import TypedDict
from dataclasses import dataclass

@dataclass
class XmlEntry:
    """Single parsed entry from a BFGA2 Lang<CODE>/xml file"""
    tag: str | None
    text: str

@dataclass
class LocalizationDocument:
    """Parsed BFGA2 localization XML document with language code and ordered entries"""
    lang: str
    entries: list[XmlEntry]

# =================================================
# Static References
# =================================================

_LANG_TO_FILE_CODE: dict[str, str] = {
    "en": "EN",
    "fr": "FR",
    "ru": "RU",
    "es": "ES",
    "de": "DE",
    "zh-Hans": "CHN"
}

_CRLF = "\r\n"
_INDENT = "   "

_XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>'
_LANG_PREFIX = '<root short_language="'
_LANG_SUFFIX = '">'
_XML_FOOTER = '</root>'

# ==============================
# Private Helper Functions
# ==============================

def _validate_lang(lang: str) -> None:
    if lang not in _LANG_TO_FILE_CODE:
        max_len = max((len(code) for code in _LANG_TO_FILE_CODE), default=8)
        preview = lang if len(lang) <= max_len else f"{lang[:max_len]}..."
        valid = ", ".join(sorted(_LANG_TO_FILE_CODE))
        raise ValueError(f"Unsupported language {preview!r}. Expected one of: {valid}")

def _validate_xml_wrapper(xml_text: str) -> None:

    if not xml_text.startswith(f"{_XML_HEADER}{_CRLF}"):
        raise ValueError(f"Missing or invalid XML header; expected {_XML_HEADER}{_CRLF!r}")

    after_header = xml_text.removeprefix(f"{_XML_HEADER}{_CRLF}")
    if not after_header.startswith(_LANG_PREFIX):
        raise ValueError(f"Missing or invalid XML root opening tag; expected {_LANG_PREFIX!r}")

    after_root_prefix = after_header.removeprefix(_LANG_PREFIX)
    if _LANG_SUFFIX not in after_root_prefix:
        raise ValueError(f"Missing or invalid XML root suffix; expected {_LANG_SUFFIX!r}")

    lang, rest = after_root_prefix.split(_LANG_SUFFIX, 1)
    _validate_lang(lang)

    if not rest.endswith(_XML_FOOTER):
        raise ValueError(f"Missing or invalid XML root closing tag; expected {_XML_FOOTER!r}")
    
def _parse_tag_chunk(chunk: str) -> tuple[str, str]:
    """Extract the tag and text from a stripped localization entry."""
    for i in range(0, (len(chunk) - 3) // 2 + 1):
        tag_candidate = chunk[:i]
        if chunk.startswith(tag_candidate + ">") and chunk.endswith("</" + tag_candidate):
            text = chunk.removeprefix(tag_candidate + ">").removesuffix("</" + tag_candidate)
            return tag_candidate, text
    raise ValueError(f"Could not find matching tag and delimiters in {chunk!r}")

def _parse_chunk(chunk: str) -> tuple[str | None, str]:
    """Parse a single stripped localization entry. Returns (tag, text) for a standard entry, or (None, text) for an XML comment."""
    if chunk.startswith("!--") and chunk.endswith("--"):
        return None, chunk.removeprefix("!--").removesuffix("--")
    return _parse_tag_chunk(chunk)

# Public Functions
def parse_bfga2_xml(xml_text: str) -> LocalizationDocument:
    """
    Parse BFGA2 localization xml into an ordered list of entries.

    Each entry is represented by a dictionary containing:
        tag: Localization key, or None for an XML comment.
        text: Text content of the entry.
        
    Preserves entry order and duplicate localization keys
    """
    _validate_xml_wrapper(xml_text)

    after_prefix = xml_text.removeprefix(f"{_XML_HEADER}{_CRLF}{_LANG_PREFIX}")
    lang, rest = after_prefix.split(_LANG_SUFFIX, 1)
    body = rest.removesuffix(_XML_FOOTER).removeprefix(_CRLF).removesuffix(_CRLF)

    if not body:
        return LocalizationDocument(lang=lang, entries =[])

    trimmed_body = body.removeprefix(f"{_INDENT}<").removesuffix(">")
    chunks = trimmed_body.split(f">{_CRLF}{_INDENT}<")

    entries: list[XmlEntry] = []

    for chunk in chunks:
        tag, text = _parse_chunk(chunk)
        entries.append(XmlEntry(tag=tag, text=text))

    return LocalizationDocument(lang=lang, entries=entries)

def serialize_bfga2_xml(document: LocalizationDocument) -> str:
    """Serialize a LocalizationDocument object back into a BFGA2 localization XML text"""
    lang = document.lang
    entries = document.entries
    language_line = f'{_LANG_PREFIX}{lang}{_LANG_SUFFIX}'

    lines: list[str] = []

    for entry in entries:
        tag = entry.tag
        text = entry.text
        if tag is None:
            lines.append(f"{_INDENT}<!--{text}-->")
        else:
            lines.append(f"{_INDENT}<{tag}>{text}</{tag}>")

    ret_string = _CRLF.join((
        _XML_HEADER,
        language_line,
        *lines,
        _XML_FOOTER
    ))

    _validate_xml_wrapper(ret_string)

    return ret_string

# Main Function Experiments

from bfga2_paths import get_path
from bfga2_crypto import read_bfga2_text_file

def find_tag_indices(entries: list[XmlEntry], tag: str) -> list[int]:
    return [i for i, entry in enumerate(entries) if entry.tag == tag]

def resolve_anchor(entries: list[XmlEntry], tag: str, match_index: int = 0) -> int:
    if match_index < 0:
        raise ValueError(f"Negative match_index not permitted. got {match_index}.")
    
    matches = find_tag_indices(entries, tag)
    if not matches:
        raise ValueError(f"Anchor tag {tag!r} not found.")
    
    if match_index >= len(matches):
        raise IndexError(f"Match Index {match_index} out of range for {tag!r} (found {len(matches)}).")
    
    return matches[match_index]


def main():
    xml_text = read_bfga2_text_file(get_path("langEN.xml"))
    eng_loc = parse_bfga2_xml(xml_text)

    xml_entries = eng_loc.entries

    # 1. Test a real tag from the start of the file
    sample_tag = next(e.tag for e in xml_entries if e.tag is not None)
    found = find_tag_indices(xml_entries, sample_tag)
    print(f"Sample tag {sample_tag!r} -> indices: {found}")

    for idx in found:
        print(f"   [{idx}] {xml_entries[idx]}")

    # 2. Check if any duplicate tags exist in langEN.xml and test one
    seen: set[str] = set()
    dup_tag = next(
        (e.tag for e in xml_entries if e.tag is not None and (e.tag in seen or seen.add(e.tag))),
        None,
    )
    if dup_tag:
        dup_indices = find_tag_indices(xml_entries, dup_tag)
        print(f"\nDuplicate tag {dup_tag!r} -> indices: {dup_indices}")
        for idx in dup_indices:
            print(f"   [{idx}] {xml_entries[idx]}")

    # 3. Test a non-existent tag
    missing = find_tag_indices(xml_entries, "DEFINITELY_NOT_A_REAL_TAG_123")
    print(f"\nMissing tag -> indices: {missing}")

if __name__ == "__main__":
    main()