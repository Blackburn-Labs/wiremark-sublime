"""Registry-driven, tolerant completion for partially written Wiremark."""
import json
from pathlib import Path
import re

METADATA = json.loads((Path(__file__).parent / 'metadata.json').read_text(encoding='utf-8'))
COMPONENTS = METADATA['components']


def tokens(line):
    """Return tokens outside comments, retaining quoted strings as single tokens."""
    result, current, quote, escaped = [], '', None, False
    for index, char in enumerate(line):
        if quote:
            current += char
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == quote:
                quote = None
        elif char in ('"', "'"):
            current += char
            quote = char
        elif char == '/' and line[index:index + 2] == '//':
            if current:
                result.append(current)
            return result, False, True
        elif char.isspace():
            if current:
                result.append(current)
                current = ''
        else:
            current += char
    if current:
        result.append(current)
    return result, bool(quote), False


def declared_ids(source, components=('Wireframe',)):
    found = []
    for line in source.split('\n'):
        parts, _, _ = tokens(line)
        if parts and parts[0] in components:
            for token in parts[1:]:
                match = re.fullmatch(r'(?:id=)?["\']?(#[\w-]+)["\']?', token)
                if match and match[1] not in found:
                    found.append(match[1])
    return found


def candidates(line, source):
    """Return (replacement token, [(text, annotation), ...])."""
    parts, quoted, comment = tokens(line)
    if quoted or comment:
        return '', []
    current = parts[-1] if parts and not line[-1:].isspace() else ''
    if not parts or (len(parts) == 1 and current):
        names = list(COMPONENTS)
        if not line[:1].isspace():
            names += ['Flow', 'Font', 'Icons']
        return current, [(n, 'container' if COMPONENTS.get(n, {}).get('container') else 'component')
                         for n in sorted(names) if n.lower().startswith(current.lower())]
    component = parts[0]
    if component == 'Flow':
        return current, [(v, 'flow direction') for v in ('TD', 'LR') if v.startswith(current.upper())]
    definition = COMPONENTS.get(component)
    if not definition:
        return current, []
    props = definition['props']
    aliases = definition['aliases']
    if '=' in current:
        key, value = current.split('=', 1)
        prop = props.get(aliases.get(key, key), {})
        if prop.get('type') == 'ref':
            prefix, separator, fragment = value.rpartition(',')
            # Preserve all earlier branching targets; Sublime only replaces the last word.
            pool = declared_ids(source, ('Anchor',) if key in ('anchor', 'at') else ('Wireframe',))
            used = set(prefix.split(',')) if separator else set()
            return fragment, [(target, 'reference') for target in pool
                              if target not in used and target.lower().startswith(fragment.lower())]
        values = prop.get('values', [])
        if prop.get('type') == 'boolean':
            values = ['true', 'false']
        return value, [(str(v), key) for v in values if str(v).lower().startswith(value.lower())]
    if current.startswith('#') and component == 'Wireframe':
        return current, []  # A declaration, never a target reference.
    used = {aliases.get(p.split('=', 1)[0], p.split('=', 1)[0]) for p in parts[1:-1 if current else None] if '=' in p}
    values = []
    for slot in definition.get('keyless', []):
        prop = props.get(slot.get('to'), {})
        values.extend((str(v), slot['to']) for v in prop.get('values', []))
    values.extend((key, 'flag') for key, prop in props.items() if prop['type'] == 'boolean' and key not in used)
    values.extend((key + '=', prop['type']) for key, prop in props.items() if key not in used)
    values.extend((alias + '=', 'alias for ' + key) for alias, key in aliases.items() if key not in used)
    return current, sorted(set((v, note) for v, note in values if v.lower().startswith(current.lower())))


def sublime_replacements(line, source, prefix):
    """Adapt our token boundaries to Sublime's word-only replacement boundaries."""
    token, values = candidates(line, source)
    retained = token[:-len(prefix)] if prefix else token
    # '=' belongs to the assignment, not to the replacement value token.
    return [(text[len(retained):], note) for text, note in values if text.startswith(retained)]
