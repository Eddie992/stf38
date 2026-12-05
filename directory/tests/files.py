"""Build extension files in every supported format, in memory."""
import io


def xlsx(rows, title_rows=()):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for r in list(title_rows) + list(rows):
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def xls(rows):
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet('Sheet1')
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            ws.write(i, j, v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ods(rows):
    import pandas as pd
    buf = io.BytesIO()
    pd.DataFrame(rows[1:], columns=rows[0]).to_excel(buf, engine='odf', index=False)
    return buf.getvalue()


def text(rows, delimiter=',', encoding='utf-8'):
    return '\n'.join(delimiter.join(str(c) for c in r) for r in rows).encode(encoding)
