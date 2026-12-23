import base64
from unittest.mock import patch

from odoo.tests.common import TransactionCase


class TestAISources(TransactionCase):
    # tests the processing of rich spreadsheets indexed by `attachment_indexation`
    def _create_attachment(self, name, mimetype, content):
        with patch.object(self.registry['ir.attachment'], '_index', lambda self, data, _type: data.decode() or None):
            return self.env['ir.attachment'].create({
                'name': name,
                'mimetype': mimetype,
                'raw': content,
            })

    def test_multi_sheet_csv_with_headers(self):
        # Two sheets separated by blank line, both with headers
        index_content = b"Name,Age\nAlice,30\nBob,25\n\nProduct,Price\nPen,1.2\nNotebook,2.5"

        attachment = self._create_attachment('people_and_products.csv', 'text/csv', index_content)
        content = attachment._get_attachment_content()
        self.assertIsInstance(content, str)
        self.assertTrue(content)
        # Validate first sheet rows are parsed with explicit headers
        self.assertIn("{'Name': 'Alice', 'Age': '30'}", content)
        self.assertIn("{'Name': 'Bob', 'Age': '25'}", content)
        # Validate second sheet rows are parsed with explicit headers
        self.assertIn("{'Product': 'Pen', 'Price': '1.2'}", content)
        self.assertIn("{'Product': 'Notebook', 'Price': '2.5'}", content)

    def test_ragged_rows_extra_and_missing_columns(self):
        # CSV with header, rows having extra and missing columns
        # Row 2 has extra fields (captured under _extra_fields), row 3 has a missing value
        sheet = b'3,10\n1,2,3,4\n5\n6,7'

        attachment = self._create_attachment('ragged.csv', 'text/csv', sheet)
        content = attachment._get_attachment_content()
        self.assertIsInstance(content, str)
        self.assertTrue(content)
        # Extra fields captured under _extra_fields
        self.assertIn("'Column_0': '1'", content)
        self.assertIn("'Column_1': '2'", content)
        self.assertIn("'_extra_fields': ['3', '4']", content)
        # Missing column becomes None
        self.assertIn("{'Column_0': '5', 'Column_1': None}", content)
        # Normal row
        self.assertIn("{'Column_0': '6', 'Column_1': '7'}", content)

    def test_ai_read_xml_strips_embedded_attachments(self):
        """Embedded files in an XML (e.g. the PDF in a Peppol invoice) are not sent to the LLM."""
        pdf_b64 = base64.b64encode(b'%PDF-1.4 embedded invoice pdf').decode()
        # the comment in the UBL embedding node must not make it a parent node
        ubl_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV/2026/00042</cbc:ID>
    <cac:AdditionalDocumentReference>
        <cbc:ID>INV_2026_00042.pdf</cbc:ID>
        <cac:Attachment>
            <cbc:EmbeddedDocumentBinaryObject
                mimeCode="application/pdf" filename="INV_2026_00042.pdf"
            ><!-- PDF of the invoice -->{pdf_b64}</cbc:EmbeddedDocumentBinaryObject>
        </cac:Attachment>
    </cac:AdditionalDocumentReference>
</Invoice>"""
        attachment = self.env['ir.attachment'].create({
            'name': 'INV_2026_00042.xml',
            'mimetype': 'text/xml',
            'raw': ubl_xml.encode(),
        })

        _vals, files_parts, _checksums = attachment._ai_read()

        self.assertEqual(len(files_parts), 1)
        text = files_parts[0]['text']
        self.assertTrue(text.startswith("Content of file 'INV_2026_00042.xml' (text/xml): <Invoice"))
        # the XML data is kept, with its namespace prefixes
        self.assertIn('<cbc:ID>INV/2026/00042</cbc:ID>', text)
        # the embedding node is kept, its content replaced by a placeholder
        self.assertIn(
            '<cbc:EmbeddedDocumentBinaryObject mimeCode="application/pdf" filename="INV_2026_00042.pdf">'
            '[content removed]</cbc:EmbeddedDocumentBinaryObject>',
            text,
        )
        self.assertNotIn(pdf_b64, text)

    def test_ai_read_strips_data_uri(self):
        blob = 'JVBERi0x' * 5000
        # one token per line looks like base64 once indexed, it must be kept
        refs = '\n'.join(f'INV2026{i:05d}' for i in range(300))
        content = f'<p>{refs}</p><img src="data:image/png;base64,{blob}"/>'
        attachment = self._create_attachment('page.html', 'text/html', content.encode())
        text = attachment._ai_read()[1][0]['text']
        self.assertNotIn(blob[:100], text)
        self.assertIn('data:image/png;base64,[binary data]', text)
        self.assertIn(refs, text)
