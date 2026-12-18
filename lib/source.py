"""Find Wiremark blocks without treating examples inside other fences as source."""
import base64
from dataclasses import dataclass
import gzip
import re

MAX_SOURCE_BYTES = 100_000
MAX_DOCUMENT_CHARS = 1_000_000
MAX_BLOCKS = 24
EDITOR = "https://editor.wiremark.dev/#wm=v1."
FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})([^\r\n]*)[\r\n]*$")


@dataclass(frozen=True)
class Block:
    source: str
    start: int
    end: int
    start_line: int
    indent: int = 0

    def contains(self, point):
        return self.start <= point <= self.end


def blocks(text, markdown=False):
    if len(text) > MAX_DOCUMENT_CHARS:
        raise ValueError("Document exceeds the prototype's 1,000,000 character limit.")
    if not markdown:
        return [Block(text, 0, len(text), 1)]
    result = []
    opening = None
    body = []
    offset = 0
    for row, line in enumerate(re.findall(r"[^\n]*\n|[^\n]+$", text), 1):
        match = FENCE.match(line)
        if opening is None:
            if match:
                indentation, fence, info = match.groups()
                # Backtick fences cannot have backticks in their info string.
                if fence[0] == '`' and '`' in info:
                    offset += len(line)
                    continue
                language = info.strip().split(None, 1)[0].lower() if info.strip() else ''
                opening = (fence, language in ('wireframe', 'wiremark'),
                           offset + len(line), row + 1, len(indentation))
                body = []
        else:
            fence, wanted, start, start_line, indent = opening
            closed = (match and match.group(2)[0] == fence[0]
                      and len(match.group(2)) >= len(fence)
                      and not match.group(3).strip())
            if closed:
                if wanted:
                    result.append(Block(''.join(body), start, offset, start_line, indent))
                opening = None
            elif wanted:
                remove = min(indent, len(line) - len(line.lstrip(' ')))
                body.append(line[remove:])
        offset += len(line)
    if opening and opening[1]:
        result.append(Block(''.join(body), opening[2], len(text), opening[3], opening[4]))
    if len(result) > MAX_BLOCKS:
        raise ValueError("Preview supports up to {} Wiremark blocks per document.".format(MAX_BLOCKS))
    return result


def share_url(source):
    raw = source.encode('utf-8')
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Source exceeds 100,000 UTF-8 bytes. Open the file in Wiremark Editor instead.")
    payload = base64.urlsafe_b64encode(gzip.compress(raw, mtime=0)).decode('ascii').rstrip('=')
    url = EDITOR + payload
    if len(url) > 8000:
        raise ValueError("Share link exceeds 8,000 characters. Open the file in Wiremark Editor instead.")
    return url


def diagnostic_rows(diagnostics, block):
    rows = []
    for diagnostic in diagnostics:
        location = diagnostic.get('loc') or {}
        try:
            line = max(1, int(location.get('line', 1)))
        except (TypeError, ValueError):
            line = 1
        level = diagnostic.get('severity', 'warning')
        if level not in ('error', 'warning'):
            level = 'warning'
        rows.append((block.start_line + line - 2, level,
                     str(diagnostic.get('message') or '')))
    return rows
