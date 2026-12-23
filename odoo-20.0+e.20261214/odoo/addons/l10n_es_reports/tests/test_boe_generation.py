# -*- coding: utf-8 -*-

from freezegun import freeze_time

from odoo.addons.l10n_es_reports.tests.common import TestEsAccountReportsCommon
from odoo import Command, fields
from odoo.tests import tagged
from odoo.tests.common import new_test_user
from odoo.tools import file_open, mute_logger


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestBOEGeneration(TestEsAccountReportsCommon):
    """ Basic tests checking the generation of BOE files is still possible.
    """
    _test_user_groups = None  # FIXME list needed groups

    def _check_boe_111_to_303(self, modelo_number):
        self.init_invoice('out_invoice', partner=self.spanish_partner, amounts=[10000], invoice_date=fields.Date.today(), taxes=self.spanish_test_tax, post=True)
        self._check_boe_export(modelo_number)

    @freeze_time('2020-12-22')
    def test_boe_mod_111(self):
        self._check_boe_111_to_303('111')

    @freeze_time('2020-12-22')
    def test_boe_mod_115(self):
        self._check_boe_111_to_303('115')

    @freeze_time('2020-12-22')
    def test_boe_mod_130(self):
        self.init_invoice('out_invoice', partner=self.spanish_partner, amounts=[10000], invoice_date=fields.Date.today(), taxes=self.spanish_test_tax, post=True)
        report = self.env.ref('l10n_es.mod_130')
        options = self._generate_options(report, fields.Date.from_string('2020-12-01'), fields.Date.from_string('2020-12-31'))
        boe_file = self._get_report_boe(report, 130, options)
        with file_open('l10n_es_reports/tests/data/mod_130_boe.txt', 'rb') as f:
            expected_content = f.read().replace(b'\n', b'')
        self.assertEqual(expected_content, boe_file['file_content'])

    @freeze_time('2020-12-22')
    def test_boe_mod_115_no_company_write_access_required(self):
        """
        Generating a mod 115 BOE file should not require write access on res.company.
        """
        self._create_invoice(
            partner_id=self.spanish_partner,
            invoice_date=fields.Date.today(),
            invoice_line_ids=[self._prepare_invoice_line(price_unit=10000, tax_ids=self.spanish_test_tax)],
            post=True,
        )

        accountant = new_test_user(self.env, login='accountant_no_settings_access', groups='account.group_account_user')
        self.assertFalse(accountant.has_group('base.group_erp_manager'), "Test user should not have write access on res.company")

        account_return = self.env['account.return'].with_user(accountant).create({
            'name': 'Tax Return',
            'type_id': self.env.ref('l10n_es_reports.es_mod115_tax_return_type').id,
            'company_id': self.env.company.id,
            'date_from': '2020-01-01',
            'date_to': '2020-12-31',
        })
        wizard = self.env['l10n_es_reports.mod115.submission.wizard'].with_user(accountant).create({
            'return_id': account_return.id,
            # Mimics the value the web client sends back on save, since the field is
            # present (albeit invisible) in the wizard view.
            'company_partner_id': self.env.company.partner_id.id,
        })
        with self.allow_pdf_render():
            account_return.with_user(accountant).action_submit()
            wizard.with_user(accountant).action_proceed_with_submission()

        boe_file = account_return.attachment_ids.filtered(lambda a: a.name.endswith(".txt"))
        self.assertTrue(boe_file.raw.size, "Empty BOE")

    @freeze_time('2020-12-22')
    def test_boe_mod_303(self):
        self._check_boe_111_to_303('303')

    @freeze_time('2020-12-22')
    def test_boe_mod_347(self):
        invoice = self.init_invoice('out_invoice', partner=self.spanish_partner, amounts=[10000], invoice_date=fields.Date.today())
        invoice.l10n_es_reports_mod347_invoice_type = 'regular'
        invoice._post()
        spanish_partner_2 = self.env['res.partner'].create({
            # ES Partner with vat not starting with 'ES', should still be included in 347
            'name': 'Partner 2',
            'street': "Avenida de los Informes Financieros, 43",
            'zip': 4242,
            'city': "Madrid",
            'country_id': self.env.ref('base.es').id,
            'state_id': self.env.ref('base.state_es_m').id,
            'vat': '74280274A',
        })
        invoice_2 = self.init_invoice('out_invoice', partner=spanish_partner_2, amounts=[5000], invoice_date=fields.Date.today())
        invoice_2.action_post()
        invoice_3 = self.init_invoice('out_invoice', partner=spanish_partner_2, amounts=[4000], invoice_date=fields.Date.today())
        invoice_3.l10n_es_reports_mod347_invoice_type = 'insurance'
        invoice_3._post()
        boe_file = self._check_boe_export(347)

        # Check file content
        expected = [
            # For information about data position, see page 7 & 16 of
            # https://sede.agenciatributaria.gob.es/static_files/Sede/Disenyo_registro/DR_300_399/archivos/347.pdf
            # 1,347,year,company vat
            "13472020A12345674COMPANY_1_DATA                          T         BECAUSE I AM ACCOUNTMAN!                3470000000001  0000000000000000000002 000000001900000000000000 000000000000000                                                                                                                                                                                                                                                                                                                           ",
            # 2,347,year,company vat,partner vat
            "23472020A1234567474280274A         PARTNER 2                               D28   B 000000000400000X 000000000000000 0000000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000400000 000000000000000                     000000000000000000000                                                                                                                                                                                                   ",
            "23472020A12345674A12345674         BERNARDO GANADOR                        D28   B 000000001000000  000000000000000 0000000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000001000000 000000000000000                     000000000000000000000                                                                                                                                                                                                   ",
            "23472020A1234567474280274A         PARTNER 2                               D28   B 000000000500000  000000000000000 0000000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000000000 000000000500000 000000000000000                     000000000000000000000                                                                                                                                                                                                   ",
        ]
        for generated_line, expected_line in zip(boe_file.raw.decode('iso-8859-1').splitlines(), expected):
            self.assertEqual(generated_line, expected_line)

        boe_file = self._check_boe_export(
            347,
            wizard_values={
                'complementary_declaration': True,
                'substitutive_declaration': True,
            }
        )
        header_line = boe_file.raw.decode('iso-8859-1').splitlines()[0]
        self.assertEqual('C', header_line[120], "Complementary declaration should use 'C'")
        self.assertEqual('S', header_line[121], "Substitutive declaration should use 'S'")

    @freeze_time('2020-12-22')
    def test_boe_mod_347_manual_partner_without_operations(self):
        """ A partner entered in the cash basis data without any operation in its
        section still gets a record, with no amount per quarter.
        """
        boe_file = self._check_boe_export(347, wizard_values={
            'cash_basis_mod347_data': [Command.create({
                'partner_id': self.spanish_partner.id,
                'perceived_amount': 50000,
                'operation_key': 'A',
                'operation_class': 'otras',
            })],
        })
        _header, record = boe_file.raw.decode('utf-8').splitlines()
        self.assertEqual(record[81], 'A')

    @freeze_time('2020-12-22')
    def test_boe_mod_349(self):
        self.partner_a.write({
            'country_id': self.env.ref('base.be').id,
            'vat': "BE0477472701",
        })
        tax_eu_sale_e = self.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        invoice = self.init_invoice('out_invoice', partner=self.partner_a, amounts=[10000], taxes=tax_eu_sale_e, invoice_date=fields.Date.today())
        invoice._post()
        self._check_boe_export(349)

    @freeze_time('2020-12-22')
    def test_boe_mod_390(self):
        self._check_boe_export(390, additional_context={
            'default_physical_person_name': "Bernard Gagnant",
            'default_principal_activity': "Selling",
            'default_principal_iae_epigrafe': "EAAA",
            'default_principal_code_activity': "AAA",
            'default_judicial_person_name': "Bebert",
            'default_judicial_person_nif': "123",
            'default_judicial_person_procuration_date': '2020-01-01',
            'default_judicial_person_notary': "Maître Gagnant",
        })

    @freeze_time('2020-12-22')
    def test_boe_mod_347_with_cash_payment(self):
        cash_journal = self.env['account.journal'].create({
            'name': 'Cash Journal Test',
            'type': 'cash',
            'company_id': self.company_data['company'].id,
            'code': 'CASHBOE',
        })
        invoice = self.init_invoice('out_invoice', partner=self.spanish_partner, amounts=[1000], invoice_date=fields.Date.today())
        invoice.l10n_es_reports_mod347_invoice_type = 'regular'
        invoice._post()
        self.env['account.payment.register'].with_context(active_ids=invoice.ids, active_model='account.move').create({
            'amount': 1000,
            'payment_date': invoice.date,
            'journal_id': cash_journal.id,
        })._create_payments()

        other_spanish_partner = self.env['res.partner'].create({
            'name': "Other Partner",
            'state_id': self.env.ref('base.state_es_m').id,
            'country_id': self.env.ref('base.es').id,
            'vat': "ESA12345674",
        })
        other_invoice = self.init_invoice('out_invoice', partner=other_spanish_partner, amounts=[4000], invoice_date=fields.Date.today())
        other_invoice.l10n_es_reports_mod347_invoice_type = 'regular'
        other_invoice._post()
        self.env['account.payment.register'].with_context(active_ids=other_invoice.ids, active_model='account.move').create({
            'amount': 4000,
            'payment_date': other_invoice.date,
            'journal_id': cash_journal.id,
        })._create_payments()

        report = self.env.ref('l10n_es_reports.mod_347')
        options = self._generate_options(report, '2020-01-01', '2020-12-31')
        boe_file = self._get_report_boe(report, 347, options)
        boe_file_content = boe_file['file_content'].decode('iso-8859-1')

        self.assertTrue(self.spanish_partner.name.upper() not in boe_file_content)
        # Only the other partner is above the 3 005,06 € threshold must be reported
        self.assertIn(other_spanish_partner.name.upper(), boe_file_content)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_boe_includes_null_lines_mod_349(self):
        """
        Test that the mod 349 boe report contains the rectification lines even when the total rectification sum to 0
        """
        partner = self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'country_id': self.env['res.country'].search([('code', '=', 'BE')]).id,
            'vat': 'ESV77577963',
        })
        tax_eu_0_sale = self.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        invoice = self.init_invoice('out_invoice', partner=partner, amounts=[999999], invoice_date='2025-03-15', taxes=tax_eu_0_sale)
        invoice.action_post()

        credit_note_wizard = self.env['account.move.reversal'].with_context({
            'active_ids': invoice.id,
            'active_id': invoice.id,
            'active_model': 'account.move',
        }).create({
            'reason': 'modify',  # 'reason' can still be used to indicate purpose
            'journal_id': invoice.journal_id.id,
        })
        credit_note_wizard.modify_moves()

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-05-01', '2025-05-31')
        boe_file = self._get_report_boe(report, 349, options)
        #  The original amount should be in the BOE file, even though it has been entirely refunded.
        self.assertIn('99999', boe_file['file_content'].decode('iso-8859-1'))

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_only_include_credit_note_in_rectification_mod_349(self):
        """
        Test that in model 349 only the credit notes are included in the computation of the rectification line
        """
        partner = self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'country_id': self.env['res.country'].search([('code', '=', 'BE')]).id,
            'vat': 'ESV77577963',
        })
        tax_eu_0_sale = self.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        invoice = self.init_invoice('out_invoice', partner=partner, amounts=[99999], invoice_date='2025-03-15', taxes=tax_eu_0_sale)
        invoice.action_post()

        reversal_wizard = self.env['account.move.reversal'].with_context({
            'active_ids': invoice.id,
            'active_model': 'account.move',
        }).create({
            'reason': 'refund',
            'date': '2025-03-31',
            'journal_id': invoice.journal_id.id,
        })
        reversal = reversal_wizard.reverse_moves()
        refund = self.env['account.move'].browse(reversal.get('res_id'))
        refund.line_ids.write({'price_unit': 11111.0})
        refund.action_post()

        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'amount': 22222.0,
        })._create_payments()

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-03-01', '2025-03-31')
        boe_file = self._get_report_boe(report, 349, options)
        boe_file_content = boe_file['file_content'].decode('iso-8859-1')

        # The rectiffied value should be in the BOE file
        self.assertIn('88888', boe_file_content)
        # The non-rectified value should not be there
        self.assertNotIn('99999', boe_file_content)
        # Neither should the original value - the payment
        self.assertNotIn('77777', boe_file_content)
        # Nor the corrected value - the payment
        self.assertNotIn('66666', boe_file_content)

    @freeze_time('2025-05-20')
    def test_mod349_rectifications_commercial_partner(self):
        """ Test that rectifications group operators by commercial partner
        """
        partner = self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'country_id': self.env['res.country'].search([('code', '=', 'BE')]).id,
            'vat': 'ESV77577963',
        })
        contact = self.env['res.partner'].create({'name': 'Contact', 'parent_id': partner.id})
        tax_eu_0_sale = self.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        # March: 1500.00 declared
        self.init_invoice('out_invoice', partner=partner, amounts=[1000], invoice_date='2025-03-10', taxes=tax_eu_0_sale, post=True)
        invoice = self.init_invoice('out_invoice', partner=contact, amounts=[500], invoice_date='2025-03-20', taxes=tax_eu_0_sale, post=True)
        # May
        self.init_invoice('out_invoice', partner=partner, amounts=[200], invoice_date='2025-05-05', taxes=tax_eu_0_sale, post=True)
        self.init_invoice('out_invoice', partner=contact, amounts=[300], invoice_date='2025-05-10', taxes=tax_eu_0_sale, post=True)
        reversal = self.env['account.move.reversal'].with_context(active_ids=invoice.ids, active_model='account.move').create({
            'reason': 'refund',
            'date': '2025-05-15',
            'journal_id': invoice.journal_id.id,
        }).reverse_moves()
        refund = self.env['account.move'].browse(reversal['res_id'])
        refund.invoice_line_ids.price_unit = 100.0
        refund.action_post()

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-05-01', '2025-05-31')
        content = self._get_report_boe(report, 349, options)['file_content'].decode('iso-8859-1')
        # Rectification of March: 1400.00 instead of the 1500.00 declared for the operator
        self.assertIn('20250300000001400000000000150000', content)
        # Header: 1 operator for 500.00, 1 rectification of 1400.00
        self.assertEqual(content[137:185], '000000001000000000050000000000001000000000140000')

    def _create_mod349_partner(self):
        return self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'is_company': True,
            'country_id': self.env.ref('base.be').id,
            'vat': 'BE0477472701',
        })

    def _create_mod349_invoice(self, partner, amount, date, move_type='out_invoice'):
        tax_eu_0_sale = self.env['account.tax'].search([
            ('name', '=', '0% EU G'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        return self.init_invoice(move_type, partner=partner, amounts=[amount], invoice_date=date, taxes=tax_eu_0_sale, post=True)

    def _reverse_mod349_move(self, move, amount, date):
        reversal = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=move.ids).create({
            'reason': 'rectification',
            'date': date,
            'journal_id': move.journal_id.id,
        }).reverse_moves()
        reversed_move = self.env['account.move'].browse(reversal['res_id'])
        reversed_move.invoice_line_ids.price_unit = amount
        reversed_move.action_post()
        return reversed_move

    def _get_mod349_boe(self, date_from, date_to):
        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, date_from, date_to)
        return self._get_report_boe(report, 349, options)['file_content'].decode('iso-8859-1')

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_rectification_header_unaffected_by_payment(self):
        """ Fully paying the original invoice does not change the mod 349 rectification """
        invoice = self._create_mod349_invoice(self._create_mod349_partner(), 1000, '2025-03-15')
        self._reverse_mod349_move(invoice, 200.0, '2025-05-15')
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'amount': 800.0,
        })._create_payments()

        boe = self._get_mod349_boe('2025-05-01', '2025-05-31')
        # Header: 1 rectification of 800.00; content: 1000.00 declared in March, rectified to 800.00
        self.assertEqual(boe[137:185], '000000000000000000000000000000001000000000080000')
        self.assertIn('20250300000000800000000000100000', boe)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_rectification_of_paid_invoice(self):
        """ A credit note on an already paid invoice is not reconciled with it, but still rectifies its period """
        invoice = self._create_mod349_invoice(self._create_mod349_partner(), 1000, '2025-03-15')
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'payment_date': '2025-03-20',
        })._create_payments()
        credit_note = self._reverse_mod349_move(invoice, 200.0, '2025-05-15')
        self.assertFalse(credit_note._get_reconciled_invoices())

        boe = self._get_mod349_boe('2025-05-01', '2025-05-31')
        self.assertEqual(boe[137:185], '000000000000000000000000000000001000000000080000')
        self.assertIn('20250300000000800000000000100000', boe)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_full_refund_boe_header(self):
        """ An invoice fully refunded in a later period is rectified to 0 """
        invoice = self._create_mod349_invoice(self._create_mod349_partner(), 1000, '2025-03-15')
        self._reverse_mod349_move(invoice, 1000.0, '2025-05-15')

        boe = self._get_mod349_boe('2025-05-01', '2025-05-31')
        self.assertEqual(boe[137:185], '000000000000000000000000000000001000000000000000')
        self.assertIn('20250300000000000000000000100000', boe)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_rectification_restates_whole_period(self):
        """ A rectification includes all the operations made with the operator in the rectified period """
        partner = self._create_mod349_partner()
        invoice_a = self._create_mod349_invoice(partner, 1000, '2025-03-10')
        invoice_b = self._create_mod349_invoice(partner, 500, '2025-03-20')
        self._reverse_mod349_move(invoice_a, 100.0, '2025-04-15')
        self._reverse_mod349_move(invoice_b, 200.0, '2025-05-15')

        # 1500.00 declared in March, 1400.00 after the credit note of April on invoice A
        april = self._get_mod349_boe('2025-04-01', '2025-04-30')
        self.assertEqual(april[137:185], '000000000000000000000000000000001000000000140000')
        self.assertIn('20250300000001400000000000150000', april)

        # 1400.00 declared in April, 1200.00 after the credit note of May on invoice B
        may = self._get_mod349_boe('2025-05-01', '2025-05-31')
        self.assertEqual(may[137:185], '000000000000000000000000000000001000000000120000')
        self.assertIn('20250300000001200000000000140000', may)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_credit_notes_check(self):
        """ The return check lists the credit notes without original invoice """
        partner = self._create_mod349_partner()
        # Rectification of March: 1000.00 -> 800.00
        self._reverse_mod349_move(self._create_mod349_invoice(partner, 1000, '2025-03-15'), 200.0, '2025-05-05')
        # Operations of May: 1000.00 - 50.00, without original invoice
        self._create_mod349_invoice(partner, 1000, '2025-05-05')
        unattributed = self._create_mod349_invoice(partner, 50, '2025-05-10', move_type='out_refund')

        account_return = self.env['account.return'].create({
            'name': 'Tax Return',
            'type_id': self.env.ref('l10n_es_reports.es_mod349_tax_return_type').id,
            'company_id': self.env.company.id,
            'date_from': '2025-05-01',
            'date_to': '2025-05-31',
        })
        account_return.refresh_checks()
        check = account_return.check_ids.filtered(lambda check: check.code == 'mod349_credit_notes')
        self.assertEqual(check.result, 'anomaly')
        self.assertEqual(check.action['res_id'], unattributed.id)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_unattributed_credit_note_boe(self):
        """ A credit note without original invoice is netted with the operations of its period in the BOE """
        partner = self._create_mod349_partner()
        self._create_mod349_invoice(partner, 1000, '2025-05-05')
        self._create_mod349_invoice(partner, 300, '2025-05-10', move_type='out_refund')

        content = self._get_mod349_boe('2025-05-01', '2025-05-31')
        # Header: 1 operator for 700.00, no rectification
        self.assertEqual(content[137:185], '000000001000000000070000000000000000000000000000')

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_operators_count_excludes_fully_refunded_partner(self):
        """ A partner whose operations of the period are entirely refunded in the same period is not declared """
        partner = self._create_mod349_partner()
        other_partner = partner.copy({'name': 'Test 2'})
        invoice = self._create_mod349_invoice(partner, 1000, '2025-05-05')
        self._reverse_mod349_move(invoice, 1000.0, '2025-05-10')
        self._create_mod349_invoice(other_partner, 500, '2025-05-05')

        content = self._get_mod349_boe('2025-05-01', '2025-05-31')
        # Header: 1 operator for 500.00, no rectification
        self.assertEqual(content[137:185], '000000001000000000050000000000000000000000000000')

    @freeze_time('2025-06-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_rectification_reversed_credit_note(self):
        """ Reversing a credit note is a new operation of its period, it does not rectify the original invoice """
        invoice = self._create_mod349_invoice(self._create_mod349_partner(), 1000, '2025-03-15')
        credit_note = self._reverse_mod349_move(invoice, 200.0, '2025-04-15')
        self._reverse_mod349_move(credit_note, 50.0, '2025-05-15')
        self._reverse_mod349_move(invoice, 100.0, '2025-06-10')

        # 1000.00 declared in March, 800.00 after the credit note
        april = self._get_mod349_boe('2025-04-01', '2025-04-30')
        self.assertEqual(april[137:185], '000000000000000000000000000000001000000000080000')
        self.assertIn('20250300000000800000000000100000', april)

        # The partial reversal of the credit note is an operation of May
        may = self._get_mod349_boe('2025-05-01', '2025-05-31')
        self.assertEqual(may[137:185], '000000001000000000005000000000000000000000000000')
        self.assertIn('E0000000005000', may)

        # 800.00 declared in April, 700.00 after the second credit note
        june = self._get_mod349_boe('2025-06-01', '2025-06-30')
        self.assertEqual(june[137:185], '000000000000000000000000000000001000000000070000')
        self.assertIn('20250300000000700000000000080000', june)

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_boe_mod_349_header_matches_type2_records(self):
        """
        The totals of the header must be the number and the sum of the type 2 records of the file:
        the rectification total is the sum of the rectified bases, not of the credit notes.
        """
        partner = self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'country_id': self.env['res.country'].search([('code', '=', 'BE')]).id,
            'vat': 'ESV77577963',
        })
        tax_eu_0_sale = self.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        march_invoice = self.init_invoice('out_invoice', partner=partner, amounts=[1000], invoice_date='2025-03-15', taxes=tax_eu_0_sale, post=True)
        self.init_invoice('out_invoice', partner=partner, amounts=[500], invoice_date='2025-05-10', taxes=tax_eu_0_sale, post=True)
        refund = march_invoice._reverse_moves([{'date': '2025-05-15', 'invoice_date': '2025-05-15'}])
        refund.invoice_line_ids.write({'price_unit': 100})
        refund.action_post()

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-05-01', '2025-05-31')
        header, *records = self._get_report_boe(report, 349, options)['file_content'].decode('iso-8859-1').splitlines()
        rectifications = [record for record in records if record[146:152].strip()]
        operations = [record for record in records if not record[146:152].strip()]

        self.assertEqual(len(operations), 1)
        self.assertEqual(len(rectifications), 1)
        self.assertEqual(int(header[137:146]), 1)
        self.assertEqual(int(header[146:161]), 50000)  # the 500.00 of the May invoice
        self.assertEqual(int(header[161:170]), 1)
        self.assertEqual(int(header[170:185]), 90000)  # the rectified base: 1000.00 - 100.00

        # The report displays the same rectifications as the BOE
        handler = self.env['l10n_es.mod349.tax.report.handler']
        self.assertEqual(handler._retrieve_report_expression(options, 'l10n_es_reports.mod_349_statistics_refunds_partners_count_balance'), 1)
        self.assertEqual(handler._retrieve_report_expression(options, 'l10n_es_reports.mod_349_statistics_refunds_total_amount_balance'), 900)

    @freeze_time('2025-07-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_mod349_report_previous_base_column(self):
        """ The rectifications show the base declared before (per operator) next to the corrected base """
        invoice = self._create_mod349_invoice(self._create_mod349_partner(), 1000, '2025-05-05')
        self._reverse_mod349_move(invoice, 500.0, '2025-07-10')

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-07-01', '2025-07-31', default_options={'unfold_all': True})
        lines = report._get_lines(options)
        index = next(i for i, line in enumerate(lines) if line.name == 'E. Intra-community sales refunds')

        self.assertLinesValues(
            lines[index:index + 2],
            [0,                                         1,    2],
            [
                # The previous base is only displayed per operator, not in the total of the key
                ('E. Intra-community sales refunds',    '',   500),
                ('Test',                                1000, 500),
            ],
            options,
        )

    @freeze_time('2025-05-15')
    @mute_logger('odoo.addons.account.models.partner')
    def test_boe_excludes_current_period_rectification_lines(self):
        """
        Test that moves from the current period are not included as rectification lines in the boe report
        """
        partner = self.env['res.partner'].create({
            'name': 'Test',
            'company_id': self.company_data['company'].id,
            'country_id': self.env['res.country'].search([('code', '=', 'BE')]).id,
            'vat': 'ESV77577963',
        })
        previous_period_invoice = self.init_invoice('out_invoice', partner=partner, amounts=[1000], invoice_date='2025-03-15')
        previous_period_invoice.action_post()

        credit_note_wizard_previous = self.env['account.move.reversal'].with_context({
            'active_ids': previous_period_invoice.id,
            'active_id': previous_period_invoice.id,
            'active_model': 'account.move',
        }).create({
            'reason': 'modify',
            'journal_id': previous_period_invoice.journal_id.id,
        })
        credit_note_wizard_previous.reverse_moves()

        current_period_invoice = self.init_invoice('out_invoice', partner=partner, amounts=[1000], invoice_date='2025-05-15')
        current_period_invoice.action_post()

        credit_note_wizard_current = self.env['account.move.reversal'].with_context({
            'active_ids': current_period_invoice.id,
            'active_id': current_period_invoice.id,
            'active_model': 'account.move',
        }).create({
            'reason': 'modify',
            'journal_id': current_period_invoice.journal_id.id,
        })
        credit_note_wizard_current.reverse_moves()

        report = self.env.ref('l10n_es_reports.mod_349')
        options = self._generate_options(report, '2025-05-01', '2025-05-31')
        boe_file = self._get_report_boe(report, 349, options)

        # This string represents a rectification record included in the BOE export.
        # It contains:
        # - the year (2025),
        # - the period (here 5 which is the current period),
        # - the rectified tax base (0.00),
        # - and the previously declared tax base (1000.00).
        # Under REGISTRO DE RECTIFICACIONES https://www.boe.es/buscar/doc.php?id=BOE-A-2010-5098
        self.assertNotIn('20250500000000000000000000100000', boe_file['file_content'].decode('iso-8859-1'))
