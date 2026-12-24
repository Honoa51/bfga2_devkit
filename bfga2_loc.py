"""
Battlefleet Gothic Armada 2 modkit module.

Processes Localization Files
"""
from dataclasses import dataclass, field

@dataclass
class XmlEntry:
    """Single parsed entry from a BFGA2 Lang<CODE>/xml file"""
    tag: str | None
    text: str

@dataclass
class LocalizationDocument:
    """Parsed BFGA2 localization XML document with language code and ordered entries"""
    lang: str
    entries: list[XmlEntry] = field(default_factory=list)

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

def _validate_index(entries: list[XmlEntry], index: int) -> None:
    if not isinstance(index, int):
        raise TypeError(f"Index must be an int, got {type(index).__name__}.")
    if not (0 <= index < len(entries)):
        raise IndexError(f"Target index {index} out of range for {len(entries)} entries")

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

def _resolve_anchor(entries: list[XmlEntry], anchor_tag: str, match_index: int = 0) -> int:
    if match_index < 0:
        raise ValueError(f"Negative match_index not permitted. got {match_index}.")
    
    matches = find_tag_indices(entries, anchor_tag)
    if not matches:
        raise ValueError(f"Anchor tag {anchor_tag!r} not found.")
    
    if match_index >= len(matches):
        raise IndexError(f"Match Index {match_index} out of range for {anchor_tag!r} (found {len(matches)}).")
    
    return matches[match_index]
# ==============================
# Core Functions
# ==============================

def parse_bfga2_xml(xml_text: str) -> LocalizationDocument:
    """
    Parse BFGA2 localization xml into an ordered list of entries.

    Each entry is represented by an XmlEntry containing:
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

    xml_text = _CRLF.join((
        _XML_HEADER,
        language_line,
        *lines,
        _XML_FOOTER
    ))

    _validate_xml_wrapper(xml_text)

    return xml_text

# ==============================
# Localization Entry Editing
# ==============================

def find_tag_indices(entries: list[XmlEntry], tag: str) -> list[int]:
    return [i for i, entry in enumerate(entries) if entry.tag == tag]

def get_patch_index(entries: list[XmlEntry], anchor_tag: str, match_index: int = 0, offset: int = 0) -> int:
    anchor_index = _resolve_anchor(entries, anchor_tag, match_index)
    target_index = anchor_index + offset
    _validate_index(entries, target_index)
    return target_index

def get_entry(entries: list[XmlEntry], anchor_tag: str, match_index: int = 0, offset: int = 0) -> XmlEntry:
    target_index = get_patch_index(entries, anchor_tag, match_index, offset)
    return entries[target_index]

def modify_entry(entries: list[XmlEntry], index: int, new_text: str) -> None:
    """Update the text of the XmlEntry at index."""
    _validate_index(entries, index)
    target = entries[index]
    if target.tag is None:
        raise ValueError(f"Refusing to overwrite XML comment at index {index}.")        
    target.text = new_text

def insert_entry(entries: list[XmlEntry], index: int, new_entry: XmlEntry, *, after: bool = True) -> None:
    """Insert new_entry immediately after (or before) index"""
    _validate_index(entries, index)
    insert_pos = index + 1 if after else index
    entries.insert(insert_pos, new_entry)

def remove_entry(entries: list[XmlEntry], index: int) -> XmlEntry:
    """Remove and return the XmlEntry at index."""
    _validate_index(entries, index)
    return entries.pop(index)

# Todo: 
#   Add Patch Types for bundling: Add, Remove, or Edit

def main():
    raise NotImplementedError


if __name__ == "__main__":
    main()