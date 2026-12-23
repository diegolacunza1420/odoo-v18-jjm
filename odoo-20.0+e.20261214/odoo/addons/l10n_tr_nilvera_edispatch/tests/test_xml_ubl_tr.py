from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import MockHTTPClient
from odoo.tools import file_open
from odoo.addons.l10n_tr_nilvera_einvoice.tests.test_xml_ubl_tr_common import TestUBLTRCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestEdispatchUBLTr(TestUBLTRCommon):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse_1 = cls.env['stock.warehouse'].create({
            'reception_steps': 'one_step',
            'delivery_steps': 'ship_only',
            'code': 'TRW',
            'sequence': 5,
        })
        cls.warehouse_1.out_type_id.sequence_code = "WH/NIL/"

    @classmethod
    def _create_stock_picking(cls, **kwargs):
        with freeze_time('2025-03-05'):
            eidspatch_ids = cls.env['stock.picking'].create({
                'partner_id': cls.einvoice_partner.id,
                'picking_type_id': cls.warehouse_1.out_type_id.id,
                'location_id': cls.warehouse_1.lot_stock_id.id,
                'move_line_ids': [
                    Command.create({'product_id': cls.product_a.id, 'qty_done': 1}),
                ],
                'l10n_tr_nilvera_send_status': 'sent',
                **kwargs,
            })
        return eidspatch_ids

    def test_xml_invoice_with_edispatches(self):
        with freeze_time('2025-03-05'):
            edispatch_ids = self._create_stock_picking()
            generated_xml = self._generate_invoice_xml(
                partner_id=self.einvoice_partner,
                l10n_tr_nilvera_edispatch_ids=edispatch_ids.ids,
            )

        with file_open('l10n_tr_nilvera_edispatch/tests/test_files/invoice_with_edispatches.xml', 'rb') as expected_xml_file:
            expected_xml = expected_xml_file.read()

        self.assertXmlTreeEqual(self.get_xml_tree_from_string(generated_xml), self.get_xml_tree_from_string(expected_xml))

    def test_xml_invoice_earchive_ecommerce_sale_with_transfer(self):
        with freeze_time('2025-03-05'):
            edispatch_ids = self._create_stock_picking(
                partner_id=self.earchive_partner.id,
                l10n_tr_nilvera_carrier_id=self.einvoice_partner.id,
            )
            invoice = self._generate_invoice(
                partner_id=self.earchive_partner,
                l10n_tr_sales_type='website',
                l10n_tr_nilvera_edispatch_ids=edispatch_ids.ids,
            )
            self.env['account.payment.register']\
            .with_context(active_model='account.move', active_ids=invoice.ids)\
            .create({'payment_method_line_id': self.inbound_payment_method_line.id})\
            ._create_payments()
            generated_xml = self.env['account.edi.xml.ubl.tr']._export_invoice(invoice)[0]

        with file_open('l10n_tr_nilvera_edispatch/tests/test_files/invoice_earchive_ecommerce_sale_with_transfer.xml', 'rb') as expected_xml_file:
            expected_xml = expected_xml_file.read()

        self.assertXmlTreeEqual(self.get_xml_tree_from_string(generated_xml), self.get_xml_tree_from_string(expected_xml))

    def _check_nilvera_customer_with_aliases(self, aliases, failing_document_type=None):
        """ Verify the e-Invoice partner on Nilvera, registered with `aliases`: a list of (document type, alias name).

        Like Nilvera, the taxpayer check only returns the aliases of the document type asked with
        `globalUserType`. Return the document types asked, in order.
        """
        def get_document_type(request):
            return dict(parse_qsl(urlsplit(request.url).query))['globalUserType']

        with (
            MockHTTPClient(
                matcher=lambda request: 'Check/TaxNumber' in request.url,
                return_status=lambda request: 500 if get_document_type(request) == failing_document_type else 200,
                return_json=lambda request: [
                    {'DocumentType': document_type, 'Name': name}
                    for document_type, name in aliases
                    if document_type == get_document_type(request)
                ],
            ) as mock,
            patch.object(self.env.cr, 'commit', autospec=True),
        ):
            self.assertEqual(self.einvoice_partner._check_nilvera_customer(), not failing_document_type)
        return [get_document_type(request) for request in mock.calls]

    def test_check_nilvera_customer_aliases_per_document_type(self):
        """ Each alias field must be set to an alias registered for its own document type. """
        partner = self.einvoice_partner
        requested_types = self._check_nilvera_customer_with_aliases([
            ('DespatchAdvice', 'urn:mail:dispatch@example.com'),
            ('Invoice', 'urn:mail:invoice@example.com'),
        ])
        self.assertEqual(requested_types, ['Invoice', 'DespatchAdvice'])
        self.assertEqual(partner.l10n_tr_nilvera_customer_alias_id.name, 'urn:mail:invoice@example.com')
        self.assertEqual(partner.l10n_tr_nilvera_edispatch_alias_id.name, 'urn:mail:dispatch@example.com')

        # The partner is no longer registered for e-Dispatch: its e-Dispatch alias is cleared.
        self._check_nilvera_customer_with_aliases([('Invoice', 'urn:mail:invoice@example.com')])
        self.assertEqual(partner.l10n_tr_nilvera_customer_alias_id.name, 'urn:mail:invoice@example.com')
        self.assertFalse(partner.l10n_tr_nilvera_edispatch_alias_id)

        # Nothing is changed when one of the document types can't be checked.
        self._check_nilvera_customer_with_aliases([
            ('Invoice', 'urn:mail:new_invoice@example.com'),
            ('DespatchAdvice', 'urn:mail:dispatch@example.com'),
        ], failing_document_type='DespatchAdvice')
        self.assertEqual(partner.l10n_tr_nilvera_customer_alias_ids.mapped('name'), ['urn:mail:invoice@example.com'])

    def test_check_nilvera_customer_earchive(self):
        """ The aliases of a partner not registered for e-Invoice are reset, and its other document types aren't checked. """
        self._check_nilvera_customer_with_aliases([
            ('Invoice', 'urn:mail:invoice@example.com'),
            ('DespatchAdvice', 'urn:mail:dispatch@example.com'),
        ])
        requested_types = self._check_nilvera_customer_with_aliases([('DespatchAdvice', 'urn:mail:dispatch@example.com')])
        self.assertEqual(requested_types, ['Invoice'])
        self.assertRecordValues(self.einvoice_partner, [{
            'l10n_tr_nilvera_customer_status': 'earchive',
            'l10n_tr_nilvera_customer_alias_id': False,
            'l10n_tr_nilvera_edispatch_alias_id': False,
        }])

    def test_check_nilvera_customer_aliases_test_environment(self):
        """ On the test environment, the default alias is used for every document type. """
        self.env.company.l10n_tr_nilvera_use_test_env = True
        partner = self.einvoice_partner
        self._check_nilvera_customer_with_aliases([
            ('Invoice', 'urn:mail:defaultpk@nilvera.com'),
            ('DespatchAdvice', 'urn:mail:dispatch@example.com'),
        ])
        self.assertEqual(partner.l10n_tr_nilvera_customer_alias_id.name, 'urn:mail:defaultpk@nilvera.com')
        self.assertEqual(partner.l10n_tr_nilvera_edispatch_alias_id.name, 'urn:mail:defaultpk@nilvera.com')
