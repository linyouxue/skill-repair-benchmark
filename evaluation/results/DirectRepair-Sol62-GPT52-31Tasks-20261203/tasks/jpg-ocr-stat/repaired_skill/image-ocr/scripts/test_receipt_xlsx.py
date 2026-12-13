"""Regression checks for receipt parsing and XLSX serialization."""
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from receipt_xlsx import HEADERS, clean_line, date_hits, pick, rank, save_and_verify, total_hits


def extract(text, candidates=total_hits, **kwargs):
    lines = [clean_line(line) for line in text.splitlines() if line.strip()]
    return pick(rank(candidates(lines, 'test', **kwargs)))


class ReceiptTests(unittest.TestCase):
    def test_grand_total_and_separator(self):
        self.assertEqual(extract('QTY PRICE TOTAL\n2 4.00 8.00\nSUB-TOTAL 84.00\n'
                                 'TOTAL RM 98.10\nGRAND TOTAL RM 1,234. 56\nCHANGE 1.00'), '1234.56')

    def test_split_line_uses_last_value(self):
        self.assertEqual(extract('TOTAL AMOUNT\n4.10 2,234.56\nCASH TENDERED 2700.00'), '2234.56')
        self.assertEqual(extract('GRAND TOTAL\n4.10 2000'), '2000.00')
        self.assertIsNone(extract('TOTAL DUE\nCHANGE 2.00\n20.00'))

    def test_item_header_and_tax_summary_not_totals(self):
        self.assertIsNone(extract('DESCRIPTION AMOUNT\n10.00\nTOTAL ITEMS 3\n'
                                  'SUBTOTAL 10.00\nGST SUMMARY AMOUNT TAX\nTOTAL 0.30'))
        self.assertEqual(extract('TOTAL SALES (INCLUSIVE GST) RM 9.90\nGST SUMMARY AMOUNT TAX\nTOTAL 0.56'), '9.90')

    def test_split_decimal_from_ocr(self):
        self.assertEqual(extract('GRAND TOTAL 92 80—'), '92.80')
        self.assertEqual(extract('Total Ri: 86. OO'), '86.00')
        self.assertEqual(extract('Total: RM1234.56'), '1234.56')

    def test_date_context_and_validation(self):
        self.assertEqual(extract('Tel 03-11-23\nDate: 29/02/2024 13:45\nPrint Date: 01/03/2024', date_hits), '2024-02-29')
        self.assertIsNone(extract('Date: 29/02/2023\nInvoice No: 2023022812345678', date_hits))
        self.assertEqual(extract('Date: 02/03/24', date_hits, month_first=True), '2024-02-03')
        self.assertEqual(extract('Date\n5 Aug 2018', date_hits), '2018-08-05')
        self.assertEqual(extract('2024-01-03', date_hits), '2024-01-03')

    def test_literal_text_and_null_roundtrip(self):
        rows = [HEADERS, ('=name.jpg', '2024-02-29', '47.70'), ('z.png', None, None)]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'results.xlsx'
            save_and_verify(path, rows)
            wb = load_workbook(path, read_only=True)
            try:
                self.assertEqual(wb.sheetnames, ['results'])
                ws = wb['results']
                self.assertEqual((ws.max_row, ws.max_column), (3, 3))
                self.assertEqual(list(ws.values), rows)
                self.assertEqual(ws['C2'].data_type, 's')
                self.assertEqual(ws['A2'].data_type, 's')
            finally:
                wb.close()


if __name__ == '__main__':
    unittest.main()
