"""Versioned pronunciation stage: preserve display text and trace every edit."""
from __future__ import annotations

import copy
import re

from .config import ConfigurationError, digest

CONTRACT = 'sigabem.pronunciation/1'
METHOD = 'pronunciation-dictionary/1'


def validate_dictionary(dictionary):
    """Return an isolated validated list, including entries not yet approved."""
    if not isinstance(dictionary, list):
        raise ConfigurationError('dictionary: lista obrigatória')
    seen = set()
    for entry in dictionary:
        if not isinstance(entry, dict) or set(entry) != {'written', 'spoken', 'approved'}:
            raise ConfigurationError('dictionary: entrada exige written, spoken e approved')
        if any(not isinstance(entry[key], str) or not entry[key].strip() for key in ('written', 'spoken')):
            raise ConfigurationError('dictionary: written e spoken devem ser textos não vazios')
        if type(entry['approved']) is not bool:
            raise ConfigurationError('dictionary.approved: booleano obrigatório')
        key = entry['written'].casefold()
        if key in seen:
            raise ConfigurationError('dictionary: written duplicado sem distinguir maiúsculas')
        seen.add(key)
    return copy.deepcopy(dictionary)


def apply_dictionary(text, dictionary):
    """Single pass over original text; prefer longest phrase at each position.

    Unicode casefold matching maps offsets back to the original string, so
    untouched characters, spelling, whitespace and punctuation remain exact.
    This stage does not convert numbers or claim a complete synthesis pipeline.
    """
    if not isinstance(text, str) or not text.strip():
        raise ConfigurationError('Texto de síntese obrigatório')
    entries = validate_dictionary(dictionary)
    approved = {entry['written'].casefold(): entry for entry in entries if entry['approved']}
    replacements = []
    if approved:
        folded = []
        boundary = {0: 0}
        offset = 0
        for index, character in enumerate(text):
            part = character.casefold()
            folded.append(part)
            offset += len(part)
            boundary[offset] = index + 1
        pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(key)
            for key in sorted(approved, key=lambda key: (-len(key), key))) + r')(?!\w)')
        for match in pattern.finditer(''.join(folded)):
            # Never replace just part of one original character after casefold.
            if match.start() not in boundary or match.end() not in boundary:
                continue
            start, end = boundary[match.start()], boundary[match.end()]
            entry = approved[match.group()]
            replacements.append({'source_start': start, 'source_end': end,
                'written': entry['written'], 'matched_text': text[start:end], 'spoken': entry['spoken']})
    pieces = []
    cursor = 0
    for replacement in replacements:
        start, end = replacement['source_start'], replacement['source_end']
        pieces.extend((text[cursor:start], replacement['spoken']))
        cursor = end
    pieces.append(text[cursor:])
    return {'format': CONTRACT, 'method_version': METHOD, 'display_text': text,
        'synthesis_text': ''.join(pieces), 'dictionary_sha256': digest(entries),
        'replacements': replacements, 'numbers_processed': False, 'stage_only': True}
