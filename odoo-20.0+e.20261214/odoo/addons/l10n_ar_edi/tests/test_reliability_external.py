# Part of Odoo. See LICENSE file for full copyright and licensing details.
from contextlib import contextmanager
from unittest import mock

from requests.exceptions import ConnectTimeout, ReadTimeout

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger
from odoo.tools.zeep import Transport

from odoo.addons.account.tests.common import skip_unless_external
from odoo.addons.l10n_ar_edi.tests.common import TestArEdiCommon


class TestArEdiReliabilityExternalCommon(TestArEdiCommon):
    """ Same cases as TestArEdiReliability, with the real ARCA (homologation): the requests are really sent to ARCA,
    only the network failures are simulated """

    def setUp(self):
        super().setUp()
        self._arca_clients = {}

        # Number the documents after the last ones authorized in ARCA, like in production: l10n_ar_edi does not ask
        # ARCA during the tests, and ARCA keeps the documents of the previous tests.
        # A function, not the bound method, so that the journal is passed when called on a record.
        def get_last_invoice_number(journal, document_type):
            return self._arca_last_number(journal, document_type)

        self.patch(self.env.registry['account.journal'], '_l10n_ar_get_afip_last_invoice_number', get_last_invoice_number)

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _arca_last_number(self, journal, document_type):
        afip_ws = journal.l10n_ar_afip_ws
        if afip_ws not in self._arca_clients:
            # Build the client once: each one downloads and parses the WSDL
            self._arca_clients[afip_ws] = journal.company_id._l10n_ar_get_connection(afip_ws)._get_client()
        last_number, errors = journal._l10n_ar_get_arca_last_number(*self._arca_clients[afip_ws], document_type)
        self.assertFalse(errors)
        return last_number

    @contextmanager
    def _arca_network(self, failures):
        """ Make the calls of the given ARCA operations fail, by operation:
            * 'lost_answer': the request reaches ARCA, but its answer is lost
            * 'not_sent': the request never reaches ARCA
        """
        original_post = Transport.post
        failed = set()

        def post(transport, address, message, headers):
            operation = headers.get('SOAPAction', '').strip('"').rsplit('/', 1)[-1]
            failure = failures.get(operation)
            if failure:
                failed.add(operation)
            if failure == 'not_sent':
                raise ConnectTimeout(f"{operation}: connection timed out (simulated)")
            response = original_post(transport, address, message, headers)
            if failure == 'lost_answer':
                raise ReadTimeout(f"{operation}: read timed out (simulated)")
            return response

        with mock.patch.object(Transport, 'post', post), mute_logger('odoo.addons.l10n_ar_edi.models.account_move'):
            yield
        self.assertEqual(failed, set(failures), "Not all the network failures have been simulated")

    def _assert_recovered(self, invoice):
        self.assertRecordValues(invoice, [{'state': 'posted', 'l10n_ar_afip_auth_mode': 'CAE'}])
        # WSBFE authorizes the documents with observations
        self.assertIn(invoice.l10n_ar_afip_result, ('A', 'O'))
        self.assertIn(
            f"The CAE {invoice.l10n_ar_afip_auth_code} has been recovered from ARCA",
            ''.join(invoice.message_ids.mapped('body')),
        )
        # Nothing else has been authorized in ARCA in the meantime
        number = invoice._l10n_ar_get_document_number_parts(
            invoice.l10n_latam_document_number, invoice.l10n_latam_document_type_id.code)['invoice_number']
        self.assertEqual(self._arca_last_number(invoice.journal_id, invoice.l10n_latam_document_type_id), number)

    def _post_first_invoice(self):
        """ Post an invoice normally: from now on Odoo takes the next numbers from its own sequence, without asking ARCA """
        self._post(self._create_invoice_ar(journal_id=self.journal))


@tagged('post_install', 'post_install_l10n', '-at_install', *TestArEdiCommon.extra_tags)
class TestArEdiReliabilityExternal(TestArEdiReliabilityExternalCommon):

    @classmethod
    @TestArEdiCommon.setup_afip_ws('wsfe')
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.res_partner_adhoc
        cls.journal = cls._create_journal('wsfe')

    # -------------------------------------------------------------------------
    # Tests
    # -------------------------------------------------------------------------

    @skip_unless_external
    def test_wsfe_lost_answer_authorized(self):
        """ ARCA authorized the document but its answer is lost: the CAE is recovered for every kind of document, the
        document consulted in ARCA must match the one sent.
        """
        self._prepare_multicurrency_values()
        perception = self._search_tax('percepcion_iibb_ba')
        perception.active = True

        def assert_recovered_lost_answer(document):
            with self._arca_network({'FECAESolicitar': 'lost_answer'}):
                self._post(document)
            self._assert_recovered(document)

        for name, invoice_args in (
            ('invoice A, product', {}),
            ('invoice A, service', {
                'invoice_line_ids': [self._prepare_invoice_line(price_unit=100, product_id=self.service_iva_27)],
            }),
            ('invoice A, several VAT rates', {'invoice_line_ids': [
                self._prepare_invoice_line(price_unit=100, product_id=self.product_iva_21),
                self._prepare_invoice_line(price_unit=100, product_id=self.service_iva_27),
                self._prepare_invoice_line(price_unit=50, product_id=self.product_iva_exento),
                self._prepare_invoice_line(price_unit=30, product_id=self.product_no_gravado),
            ]}),
            ('invoice A, USD', {'currency_id': self.env.ref('base.USD')}),
            ('invoice A, perception', {'invoice_line_ids': [self._prepare_invoice_line(
                price_unit=100, product_id=self.product_iva_21, tax_ids=self._search_tax('iva_21') + perception,
            )]}),
            ('invoice B, anonymous final consumer', {'partner_id': self.partner_cf}),
        ):
            with self.subTest(document=name):
                assert_recovered_lost_answer(self._create_invoice_ar(journal_id=self.journal, **invoice_args))

        with self.subTest(document='credit note A'):
            invoice = self._create_invoice_ar(journal_id=self.journal)
            self._post(invoice)
            assert_recovered_lost_answer(self._reverse_invoice(invoice, reason='Mercadería defectuosa'))

    @skip_unless_external
    def test_wsfe_lost_answer_resend(self):
        """ The answer is lost and ARCA cannot be checked: sending the same document again gets the error 10016, then
        the CAE is recovered.
        """
        self._post_first_invoice()
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({'FECAESolicitar': 'lost_answer', 'FECompUltimoAutorizado': 'not_sent'}), \
                self.assertRaisesRegex(UserError, 'We could not check whether the document has been authorized'), \
                self.env.cr.savepoint():
            self._post(invoice)
        self.assertEqual(invoice.state, 'draft')

        self._post(invoice)
        self._assert_recovered(invoice)

    @skip_unless_external
    def test_wsfe_lost_answer_resend_changed(self):
        """ Same, but the document is changed before sending it again: never take the CAE of the document in ARCA """
        self._post_first_invoice()
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({'FECAESolicitar': 'lost_answer', 'FECompUltimoAutorizado': 'not_sent'}), \
                self.assertRaises(UserError), self.env.cr.savepoint():
            self._post(invoice)

        invoice.invoice_line_ids.price_unit = 200
        with self.assertRaisesRegex(UserError, r'is already authorized in ARCA \(CAE \d+\) for another document:\n\* ImpTotal'), \
                self.env.cr.savepoint():
            self._post(invoice)
        self.assertRecordValues(invoice, [{'state': 'draft', 'l10n_ar_afip_auth_code': False}])

    @skip_unless_external
    def test_wsfe_request_not_sent(self):
        """ The request never reached ARCA: nothing to check in ARCA, sending it again authorizes it """
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({'FECAESolicitar': 'not_sent'}), \
                self.assertRaisesRegex(UserError, 'the document has not been sent'), \
                self.env.cr.savepoint():
            self._post(invoice)

        self._post(invoice)
        self.assertRecordValues(invoice, [{'state': 'posted', 'l10n_ar_afip_auth_mode': 'CAE', 'l10n_ar_afip_result': 'A'}])
        self.assertNotIn('has been recovered from ARCA', ''.join(invoice.message_ids.mapped('body')))


class ExternalWithDetailTests:
    """ Recovery with the webservices with detail (lines), authorize_operation being their authorization operation """

    def _test_lost_answer_authorized(self):
        """ ARCA authorized the document but its answer is lost: the CAE is recovered, the document consulted in ARCA
        matches the one sent """
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({self.authorize_operation: 'lost_answer'}):
            self._post(invoice)
        self._assert_recovered(invoice)

    def _test_lost_answer_resend(self):
        """ The answer is lost and ARCA cannot be checked: sending the same document again, ARCA refuses its number,
        then the CAE is recovered """
        self._post_first_invoice()
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({self.authorize_operation: 'lost_answer', self.last_number_operation: 'not_sent'}), \
                self.assertRaisesRegex(UserError, 'We could not check whether the document has been authorized'), \
                self.env.cr.savepoint():
            self._post(invoice)
        self.assertEqual(invoice.state, 'draft')

        self._post(invoice)
        self._assert_recovered(invoice)

    def _test_lost_answer_resend_changed(self):
        """ Same, but the document is changed before sending it again: never take the CAE of the document in ARCA """
        self._post_first_invoice()
        invoice = self._create_invoice_ar(journal_id=self.journal)
        with self._arca_network({self.authorize_operation: 'lost_answer', self.last_number_operation: 'not_sent'}), \
                self.assertRaises(UserError), self.env.cr.savepoint():
            self._post(invoice)

        invoice.invoice_line_ids.price_unit = 200
        with self.assertRaisesRegex(UserError, r'is already authorized in ARCA \(CAE \d+\) for another document:\n\* Imp_total'), \
                self.env.cr.savepoint():
            self._post(invoice)
        self.assertRecordValues(invoice, [{'state': 'draft', 'l10n_ar_afip_auth_code': False}])


@tagged('post_install', 'post_install_l10n', '-at_install', *TestArEdiCommon.extra_tags)
class TestArEdiReliabilityExternalWsfex(ExternalWithDetailTests, TestArEdiReliabilityExternalCommon):
    authorize_operation = 'FEXAuthorize'
    last_number_operation = 'FEXGetLast_CMP'

    @classmethod
    @TestArEdiCommon.setup_afip_ws('wsfex')
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.res_partner_barcelona_food
        cls.journal = cls._create_journal('wsfex')

    @classmethod
    def _create_invoice_ar(cls, **invoice_args):
        invoice_args.setdefault('invoice_incoterm_id', cls.env.ref('account.incoterm_EXW'))
        return super()._create_invoice_ar(**invoice_args)

    @skip_unless_external
    def test_wsfex_lost_answer_authorized(self):
        self._test_lost_answer_authorized()

    @skip_unless_external
    def test_wsfex_lost_answer_resend(self):
        self._test_lost_answer_resend()

    @skip_unless_external
    def test_wsfex_lost_answer_resend_changed(self):
        self._test_lost_answer_resend_changed()


@tagged('post_install', 'post_install_l10n', '-at_install', *TestArEdiCommon.extra_tags)
class TestArEdiReliabilityExternalWsbfe(ExternalWithDetailTests, TestArEdiReliabilityExternalCommon):
    authorize_operation = 'BFEAuthorize'
    last_number_operation = 'BFEGetLast_CMP'

    @classmethod
    @TestArEdiCommon.setup_afip_ws('wsbfe')
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.res_partner_adhoc
        cls.journal = cls._create_journal('wsbfe')
        if 'external' in cls.test_tags:
            # ARCA only authorizes fiscal bonds for the products of its list
            client, auth = cls.company_ri._l10n_ar_get_connection('wsbfe')._get_client()
            today = fields.Date.today().strftime('%Y%m%d')
            cls.product_iva_21.l10n_ar_ncm_code = next(
                ncm.NCM_Codigo
                for ncm in client.service.BFEGetPARAM_NCM(auth).BFEResultGet.ClsBFEResponse_NCM
                if (ncm.NCM_vig_desde or '') <= today and (not ncm.NCM_vig_hasta or ncm.NCM_vig_hasta >= today)
            )

    @skip_unless_external
    def test_wsbfe_lost_answer_authorized(self):
        self._test_lost_answer_authorized()

    @skip_unless_external
    def test_wsbfe_lost_answer_resend(self):
        self._test_lost_answer_resend()

    @skip_unless_external
    def test_wsbfe_lost_answer_resend_changed(self):
        self._test_lost_answer_resend_changed()
