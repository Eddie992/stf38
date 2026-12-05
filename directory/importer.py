"""Parse a branch extensions file into clean (position, extension) rows.

Pure functions, no database access, so this module is cheap to test.

Accepted formats: .xlsx/.xlsm (Excel 2007+), .xls (Excel 97-2003),
.ods (LibreOffice/OpenOffice), .csv, .tsv and .txt (comma, semicolon,
tab or pipe separated). Headers are matched loosely ("Designation",
"Ext No.", "Ground Extension" ...) and may sit below a title row.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from .ranking import parse_level

MAX_BYTES = 5 * 1024 * 1024
HEADER_SCAN_ROWS = 15
SUPPORTED_EXTENSIONS = ('.xlsx', '.xlsm', '.xls', '.ods', '.csv', '.tsv', '.txt')

# Matched as whole words (a trailing "s" is allowed), so "officer" never matches "office".
POSITION_WORDS = (
    'position', 'designation', 'title', 'job title', 'role', 'post', 'office', 'department',
    'section', 'desk', 'unit', 'description', 'function',
)
BRANCH_WORDS = ('branch', 'service centre', 'service center', 'location', 'centre', 'center')
NOTES_WORDS = ('note', 'remark', 'comment', 'officer', 'name', 'staff', 'incumbent', 'holder')
# Used for the extension only when no column says "ext"/"extension".
LEVEL_WORDS = ('level', 'category', 'group', 'rank', 'tier', 'hierarchy')
PHONE_WORDS = ('phone', 'tel', 'telephone', 'line', 'intercom', 'landline', 'number', 'no')

EXTENSION_RE = re.compile(r'^[0-9][0-9 \-/,]*$')
MAX_EXTENSION_LEN = 40


class FileFormatError(ValueError):
    """The file can't be read or has no usable Position/Extension columns."""


@dataclass
class Row:
    line: int
    position: str
    extension: str
    notes: str = ''
    level: int | None = None   # from an optional Level column


@dataclass
class ParseResult:
    rows: list[Row] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)    # {line, message}
    warnings: list[str] = field(default_factory=list)
    columns: dict = field(default_factory=dict)          # role -> header text
    sheet: str = ''

    @property
    def skipped(self) -> int:
        return len(self.errors)


# ---------------------------------------------------------------------------
# Reading raw tables
# ---------------------------------------------------------------------------

def _cell_to_str(value) -> str:
    if value is None:
        return ''
    if isinstance(value, float):
        if value != value:  # NaN
            return ''
        if value.is_integer():
            return str(int(value))
    return str(value).strip()


def _sniff_kind(data: bytes, suffix: str) -> str:
    if suffix in ('.xlsx', '.xlsm'):
        return 'xlsx'
    if suffix == '.xls':
        return 'xls'
    if suffix == '.ods':
        return 'ods'
    if suffix in ('.csv', '.tsv', '.txt'):
        return 'text'
    # Unknown or missing extension: fall back to magic bytes.
    if data[:4] == b'PK\x03\x04':
        return 'ods' if b'opendocument.spreadsheet' in data[:200] else 'xlsx'
    if data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        return 'xls'
    return 'text'


def _read_spreadsheet(data: bytes, engine: str) -> list[tuple[str, list[list[str]]]]:
    import pandas as pd

    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object, engine=engine)
    except Exception as exc:  # corrupt file, password protected, wrong format ...
        raise FileFormatError(f'Could not open the spreadsheet ({exc.__class__.__name__}). '
                              'Check the file is not password protected or damaged.') from exc
    out = []
    for name, frame in sheets.items():
        rows = [[_cell_to_str(v) for v in rec] for rec in frame.itertuples(index=False, name=None)]
        out.append((str(name), rows))
    return out


def _decode_text(data: bytes) -> str:
    for enc in ('utf-8-sig', 'utf-16', 'cp1252', 'latin-1'):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        if enc == 'utf-16' and not data.startswith((b'\xff\xfe', b'\xfe\xff')):
            continue
        return text
    raise FileFormatError('Could not read the text file encoding.')


def _read_text(data: bytes) -> list[list[str]]:
    text = _decode_text(data)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = '\t' if sample.count('\t') > sample.count(',') else ','
    return [[c.strip() for c in rec] for rec in csv.reader(io.StringIO(text), delimiter=delimiter)]


def read_tables(data: bytes, filename: str) -> list[tuple[str, list[list[str]]]]:
    """Return [(sheet_name, rows)] with every cell as a stripped string."""
    if not data:
        raise FileFormatError('The file is empty.')
    if len(data) > MAX_BYTES:
        raise FileFormatError(f'File is larger than {MAX_BYTES // (1024 * 1024)} MB.')
    suffix = Path(filename or '').suffix.lower()
    if suffix and suffix not in SUPPORTED_EXTENSIONS:
        raise FileFormatError(
            f'Unsupported file type "{suffix}". Use Excel (.xlsx, .xls), LibreOffice (.ods) or CSV.'
        )
    kind = _sniff_kind(data, suffix)
    if kind == 'xlsx':
        return _read_spreadsheet(data, 'openpyxl')
    if kind == 'xls':
        return _read_spreadsheet(data, 'xlrd')
    if kind == 'ods':
        return _read_spreadsheet(data, 'odf')
    return [('', _read_text(data))]


# ---------------------------------------------------------------------------
# Header detection
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', text.lower()).split())


def _has(h: str, phrases) -> bool:
    padded = f' {h} '
    return any(f' {p} ' in padded or f' {p}s ' in padded for p in phrases)


def classify_header(text: str) -> str | None:
    h = _norm(text)
    if not h:
        return None
    words = h.split()
    if any(w in ('ext', 'extn', 'exts') or w.startswith('extension') for w in words):
        return 'extension'
    if _has(h, POSITION_WORDS):
        return 'position'
    if _has(h, BRANCH_WORDS):
        return 'branch'
    if _has(h, LEVEL_WORDS):
        return 'level'
    if _has(h, NOTES_WORDS):
        return 'notes'
    if _has(h, PHONE_WORDS):
        return 'phone'
    return None


def find_header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    for idx, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        cols: dict[str, int] = {}
        for col, cell in enumerate(row):
            role = classify_header(cell)
            if role and role not in cols:
                cols[role] = col
        if 'extension' not in cols and 'phone' in cols:
            cols['extension'] = cols['phone']
        cols.pop('phone', None)
        if 'position' in cols and 'extension' in cols:
            return idx, cols
    return None


# ---------------------------------------------------------------------------
# Row cleaning
# ---------------------------------------------------------------------------

def normalize_extension(raw: str) -> str:
    value = raw.strip()
    value = re.sub(r'^(ext(ension)?|extn|x|#)\.?\s*[:.]?\s*', '', value, flags=re.I)
    value = re.sub(r'\s+', ' ', value).strip()
    if re.fullmatch(r'\d+\.0+', value):  # 2101.0 from Excel number cells
        value = value.split('.')[0]
    return value


def branch_matches(cell: str, branch_name: str) -> bool:
    strip = lambda s: _norm(s).replace('service centre', '').replace('service center', '').strip()
    a, b = strip(cell), strip(branch_name)
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def _looks_headerless(rows: list[list[str]]) -> bool:
    data = [[c for c in r if c] for r in rows if any(r)]
    if not data:
        return False
    two_col = [r for r in data if len(r) == 2]
    if len(two_col) < max(1, int(len(data) * 0.8)):
        return False
    hits = sum(bool(EXTENSION_RE.match(normalize_extension(r[1]))) for r in two_col)
    return hits >= max(1, int(len(two_col) * 0.8))


def parse_extensions(data: bytes, filename: str, branch_name: str | None = None) -> ParseResult:
    tables = read_tables(data, filename)
    chosen = None
    for sheet, rows in tables:
        found = find_header(rows)
        if found:
            chosen = (sheet, rows, found[0], found[1])
            break
    if chosen is None:
        for sheet, rows in tables:
            if _looks_headerless(rows):
                chosen = (sheet, [['Position', 'Extension']] + [[c for c in r if c] for r in rows if any(r)], 0,
                          {'position': 0, 'extension': 1})
                break
    if chosen is None:
        first = next((r for _s, rows in tables for r in rows if any(r)), [])
        raise FileFormatError(
            'Could not find a Position column and an Extension column. '
            'Add a header row such as "Position | Extension". '
            f'First row in the file: {" | ".join(c for c in first if c)[:200] or "(empty)"}'
        )

    sheet, rows, header_idx, cols = chosen
    header = rows[header_idx]
    result = ParseResult(sheet=sheet, columns={k: header[v] for k, v in cols.items()})
    if len(tables) > 1 and sheet:
        result.warnings.append(f'Read sheet "{sheet}".')

    seen: dict[str, int] = {}
    other_branch = 0
    get = lambda r, role: r[cols[role]].strip() if role in cols and cols[role] < len(r) else ''

    for offset, raw in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        position = re.sub(r'\s+', ' ', get(raw, 'position'))
        ext_raw = get(raw, 'extension')
        if not position and not ext_raw:
            continue
        if branch_name and 'branch' in cols:
            cell = get(raw, 'branch')
            if cell and not branch_matches(cell, branch_name):
                other_branch += 1
                continue
        if not position:
            result.errors.append({'line': offset, 'message': f'Extension "{ext_raw}" has no position.'})
            continue
        if not ext_raw:
            result.errors.append({'line': offset, 'message': f'"{position}" has no extension.'})
            continue
        ext = normalize_extension(ext_raw)
        if not EXTENSION_RE.match(ext) or len(ext) > MAX_EXTENSION_LEN:
            result.errors.append({'line': offset, 'message': f'"{ext_raw}" is not a valid extension for "{position}".'})
            continue
        if len(position) > 255:
            result.errors.append({'line': offset, 'message': 'Position name is longer than 255 characters.'})
            continue
        key = position.lower()
        level_raw = get(raw, 'level')
        level = parse_level(level_raw) if level_raw else None
        if level_raw and level is None:
            result.warnings.append(
                f'Line {offset}: level "{level_raw}" not recognised; it will be worked out from the title.'
            )
        row = Row(line=offset, position=position, extension=ext, notes=get(raw, 'notes')[:255], level=level)
        if key in seen:
            result.warnings.append(
                f'"{position}" appears more than once (lines {result.rows[seen[key]].line} and {offset}); '
                'the last one is used.'
            )
            result.rows[seen[key]] = row
        else:
            seen[key] = len(result.rows)
            result.rows.append(row)

    if other_branch:
        result.warnings.append(f'Ignored {other_branch} row(s) that belong to other branches.')
    if not result.rows and not result.errors:
        raise FileFormatError('The file has headers but no extension rows.')
    return result
