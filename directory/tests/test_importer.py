from django.test import SimpleTestCase

from directory.importer import (
    FileFormatError, branch_matches, classify_header, normalize_extension, parse_extensions,
)

from . import files

ROWS = [['Position', 'Extension'], ['Service Centre Manager', '2101'], ['Teller 1', '2120']]


def pairs(result):
    return [(r.position, r.extension) for r in result.rows]


EXPECTED = [('Service Centre Manager', '2101'), ('Teller 1', '2120')]


class FormatTests(SimpleTestCase):
    def test_xlsx(self):
        self.assertEqual(pairs(parse_extensions(files.xlsx(ROWS), 'a.xlsx')), EXPECTED)

    def test_xlsx_numeric_cells_lose_trailing_zero(self):
        rows = [['Position', 'Ext'], ['Manager', 2101], ['Teller', 2120.0]]
        self.assertEqual(pairs(parse_extensions(files.xlsx(rows), 'a.xlsx')),
                         [('Manager', '2101'), ('Teller', '2120')])

    def test_xls_legacy_excel(self):
        rows = [['Designation', 'Ext No.'], ['Service Centre Manager', 2101], ['Teller 1', 2120]]
        self.assertEqual(pairs(parse_extensions(files.xls(rows), 'old.xls')), EXPECTED)

    def test_ods_libreoffice(self):
        self.assertEqual(pairs(parse_extensions(files.ods(ROWS), 'a.ods')), EXPECTED)

    def test_csv_comma(self):
        self.assertEqual(pairs(parse_extensions(files.text(ROWS), 'a.csv')), EXPECTED)

    def test_csv_semicolon_european_excel(self):
        self.assertEqual(pairs(parse_extensions(files.text(ROWS, ';'), 'a.csv')), EXPECTED)

    def test_tsv(self):
        self.assertEqual(pairs(parse_extensions(files.text(ROWS, '\t'), 'a.tsv')), EXPECTED)

    def test_csv_windows_1252_encoding(self):
        rows = [['Position', 'Extension'], ['Café Desk', '2101']]
        r = parse_extensions(files.text(rows, encoding='cp1252'), 'a.csv')
        self.assertEqual(pairs(r), [('Café Desk', '2101')])

    def test_csv_utf8_bom(self):
        data = '﻿'.encode() + files.text(ROWS)
        self.assertEqual(pairs(parse_extensions(data, 'a.csv')), EXPECTED)

    def test_unknown_extension_rejected(self):
        with self.assertRaises(FileFormatError) as ctx:
            parse_extensions(b'%PDF-1.4', 'list.pdf')
        self.assertIn('Unsupported', str(ctx.exception))

    def test_misnamed_xlsx_detected_by_content(self):
        self.assertEqual(pairs(parse_extensions(files.xlsx(ROWS), 'noextension')), EXPECTED)

    def test_corrupt_spreadsheet(self):
        with self.assertRaises(FileFormatError):
            parse_extensions(b'PK\x03\x04garbage', 'broken.xlsx')

    def test_empty_file(self):
        with self.assertRaises(FileFormatError):
            parse_extensions(b'', 'a.csv')

    def test_too_large(self):
        with self.assertRaises(FileFormatError):
            parse_extensions(b'a' * (5 * 1024 * 1024 + 1), 'a.csv')


class HeaderTests(SimpleTestCase):
    def test_header_synonyms(self):
        cases = {
            'Position': 'position', 'Designation': 'position', 'Job Title': 'position',
            'Ext': 'extension', 'Ext No.': 'extension', 'Ground Phone Extension': 'extension',
            'Extension Number': 'extension', 'Branch': 'branch', 'Service Centre': 'branch',
            'Officer Name': 'notes', 'Remarks': 'notes', 'Tel': 'phone',
        }
        for header, role in cases.items():
            self.assertEqual(classify_header(header), role, header)

    def test_header_below_title_rows(self):
        data = files.xlsx(ROWS, title_rows=[['NBM Kasungu Service Centre'], ['Extension list 2026'], []])
        self.assertEqual(pairs(parse_extensions(data, 'a.xlsx')), EXPECTED)

    def test_phone_column_used_when_no_ext_column(self):
        rows = [['Position', 'Tel'], ['Manager', '2101']]
        self.assertEqual(pairs(parse_extensions(files.text(rows), 'a.csv')), [('Manager', '2101')])

    def test_headerless_two_columns(self):
        rows = [['Manager', '2101'], ['Teller', '2120'], ['Security', '2199']]
        self.assertEqual(len(parse_extensions(files.text(rows), 'a.csv').rows), 3)

    def test_no_usable_columns(self):
        rows = [['Name', 'Email'], ['Ann', 'ann@x.com']]
        with self.assertRaises(FileFormatError) as ctx:
            parse_extensions(files.text(rows), 'a.csv')
        self.assertIn('Position', str(ctx.exception))

    def test_notes_column_captured(self):
        rows = [['Position', 'Extension', 'Officer Name'], ['Manager', '2101', 'J. Banda']]
        self.assertEqual(parse_extensions(files.text(rows), 'a.csv').rows[0].notes, 'J. Banda')


class RowTests(SimpleTestCase):
    def test_invalid_and_missing_values_reported_with_line_numbers(self):
        rows = [['Position', 'Extension'], ['Manager', '2101'], ['Teller', 'abc'], ['', '2130'], ['Clerk', ''], ['', '']]
        r = parse_extensions(files.text(rows), 'a.csv')
        self.assertEqual(pairs(r), [('Manager', '2101')])
        self.assertEqual([e['line'] for e in r.errors], [3, 4, 5])

    def test_duplicate_positions_last_wins_with_warning(self):
        rows = [['Position', 'Extension'], ['Teller', '2120'], ['teller', '2121']]
        r = parse_extensions(files.text(rows), 'a.csv')
        self.assertEqual(pairs(r), [('teller', '2121')])
        self.assertTrue(any('more than once' in w for w in r.warnings))

    def test_rows_for_other_branches_ignored(self):
        rows = [['Branch', 'Position', 'Extension'],
                ['Kasungu Service Centre', 'Manager', '2101'],
                ['Mzuzu Service Centre', 'Manager', '3101'],
                ['Kasungu', 'Teller', '2120']]
        r = parse_extensions(files.text(rows), 'a.csv', branch_name='Kasungu Service Centre')
        self.assertEqual(pairs(r), [('Manager', '2101'), ('Teller', '2120')])
        self.assertTrue(any('other branches' in w for w in r.warnings))

    def test_normalize_extension(self):
        for raw, want in [('2101', '2101'), ('Ext. 2101', '2101'), ('x2101', '2101'), ('2101.0', '2101'),
                          ('2101 / 2102', '2101 / 2102'), ('0123', '0123')]:
            self.assertEqual(normalize_extension(raw), want, raw)

    def test_branch_matches(self):
        self.assertTrue(branch_matches('Kasungu', 'Kasungu Service Centre'))
        self.assertTrue(branch_matches('KASUNGU SERVICE CENTER', 'Kasungu Service Centre'))
        self.assertFalse(branch_matches('Mzuzu', 'Kasungu Service Centre'))
