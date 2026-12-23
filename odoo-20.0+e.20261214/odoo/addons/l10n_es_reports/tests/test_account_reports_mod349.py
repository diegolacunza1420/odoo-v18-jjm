from types import SimpleNamespace

from odoo.tests import tagged
from odoo.addons.account_reports.tests.common import TestAccountReportsCommon
from odoo import fields, Command
from odoo.tools import frozendict

# A practical example from the AEAT can be found here:
# https://sede.agenciatributaria.gob.es/Sede/en_gb/ayuda/manuales-videos-folletos/manuales-practicos/manual-iva-2023/capitulo-09-declaraciones-informativas-iva-349/declaracion-recapitulativa-operac-intracomunitarias-modelo-349/supuesto-practico-modelo-349.html
# This test follows the described operations and asserts the expected values from this example.


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nEsMod349Report(TestAccountReportsCommon):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    @TestAccountReportsCommon.setup_country('es')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.vat = 'ESA12345674'
        # Partners
        cls.partner_nl = cls.env['res.partner'].create({
            'name': 'Dutch Biz',
            'vat': 'NL123456782B90',
            'country_id': cls.env.ref('base.nl').id,
        })
        cls.partner_pt = cls.env['res.partner'].create({
            'name': 'Portuguese Biz',
            'vat': 'PT123456789',
            'country_id': cls.env.ref('base.pt').id,
        })

        # Taxes
        cls.mod349_a = cls.env['account.tax'].search([
            ('name', '=', '0% EU G'),
            ('type_tax_use', '=', 'purchase'),
            ('company_id', '=', cls.env.company.id)
        ], limit=1)
        cls.mod349_e = cls.env['account.tax'].search([
            ('name', '=', '0% EU G'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', cls.env.company.id)
        ], limit=1)
        cls.mod349_t = cls.env['account.tax'].search([
            ('name', '=', '0% EU EXEMPT T'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', cls.env.company.id)
        ], limit=1)
        cls.mod349_s = cls.env['account.tax'].search([
            ('name', '=', '0% EU S'),
            ('type_tax_use', '=', 'sale'),
            ('company_id', '=', cls.env.company.id)
        ], limit=1)

        cls.handler = cls.env['l10n_es.mod349.tax.report.handler']
        cls.report = cls.env.ref('l10n_es_reports.mod_349')

    def _create_mod349_move(self, move_type, partner, date, amount, tax, currency=None):
        """ Helper to create and post moves with proper tax tags """
        move = self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': partner.id,
            'currency_id': (currency or self.env.company.currency_id).id,
            'invoice_date': date,
            'date': date,
            'line_ids': [Command.create({
                'price_unit': amount,
                'quantity': 1,
                'tax_ids': [Command.set(tax.ids)],
            })]
        })
        move.action_post()
        return move

    def _reconcile_mod349_moves(self, moves):
        moves.line_ids.filtered(lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')).reconcile()

    def _create_mod349_refund(self, invoice, date, amount, tax, reconcile=False):
        refund = self._create_mod349_move(
            'out_refund' if invoice.move_type == 'out_invoice' else 'in_refund',
            invoice.partner_id, date, amount, tax,
        )
        refund.reversed_entry_id = invoice
        if reconcile:
            self._reconcile_mod349_moves(invoice | refund)
        return refund

    def _pay_mod349_refund(self, refund, date):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=refund.ids,
        ).create({'payment_date': date})._create_payments()

    def _get_mod349_amounts(self, date_from, date_to, key):
        options = self._generate_options(self.report, date_from, date_to)
        res = self.handler._custom_modelo349_query(frozendict(options), 'partner_id')
        # 'invoice': the operations of the period, 'refund': the rectified bases of previous periods, as in the BOE
        return {
            section: round(dict(res[section, key]).get(self.partner_pt.id, 0.0), 2)
            for section in ('invoice', 'refund')
        }

    def _get_mod349_unattributed_credit_notes(self, date_from, date_to):
        options = self._generate_options(self.report, date_from, date_to)
        warnings = {}
        self.handler._customize_warnings(self.report, options, {}, warnings)
        warning = warnings.get('l10n_es_reports.mod349_unattributed_credit_notes_warning')
        return warning and warning['credit_notes']

    def _assert_mod349_refund_records(self, date_from, date_to, key, expected, periodicity='monthly'):
        """ expected: [(original year, original period, base declared before, base once rectified)] """
        options = self._generate_options(self.report, date_from, date_to)
        options['return_periodicity']['periodicity'] = periodicity
        line = SimpleNamespace(id=self.report._get_generic_line_id('res.partner', self.partner_pt.id))
        period, year = self.handler._get_mod_period_and_year(options)
        content = self.handler._write_type2_refund_records(
            options, {'line_data': line}, self.env.company, key,
            'l10n_es_reports.mod_349_supplies', period, year,
        )
        records = sorted(content.splitlines(), key=lambda record: record[146:152])
        actual = [
            (record[146:150], record[150:152], int(record[165:178]) / 100, int(record[152:165]) / 100)
            for record in records
        ]
        self.assertEqual(actual, expected)

    def test_mod349_refund_records_include_original_and_intermediate_operations(self):
        # January: 10,000 in invoices, less a same-period refund of 300 = 9,700 declared, rectified to 9,500 in February.
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        intermediate_invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-11', 2000, self.mod349_e)
        same_period_invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-12', 3000, self.mod349_e)
        self._create_mod349_refund(same_period_invoice, '2023-01-20', 300, self.mod349_e, reconcile=True)
        # This untouched invoice must also contribute to both correction bases.
        self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-13', 4000, self.mod349_e)
        self._create_mod349_refund(intermediate_invoice, '2023-02-10', 200, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-03-10', 100, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-03-11', 50, self.mod349_e)
        # Future and draft refunds must not affect the March correction.
        self._create_mod349_refund(invoice, '2023-04-10', 400, self.mod349_e)
        draft = self._create_mod349_refund(invoice, '2023-03-12', 500, self.mod349_e)
        draft.button_draft()
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'E', [('2023', '01', 9500, 9350)])

    def test_mod349_successive_rectifications(self):
        # The previous base of a rectification is the last one declared for the period, as required by the AEAT
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-05-10', 3000, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-07-10', 500, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-10-10', 500, self.mod349_e)
        self._assert_mod349_refund_records('2023-07-01', '2023-07-31', 'E', [('2023', '05', 3000, 2500)])
        self._assert_mod349_refund_records('2023-10-01', '2023-10-31', 'E', [('2023', '05', 2500, 2000)])

    def test_mod349_successive_rectifications_reconciled_credit_note(self):
        # The July credit note has no original invoice, it is only reconciled with the May one
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-05-10', 3000, self.mod349_e)
        credit_note = self._create_mod349_move('out_refund', self.partner_pt, '2023-07-10', 500, self.mod349_e)
        self._reconcile_mod349_moves(invoice | credit_note)
        self._create_mod349_refund(invoice, '2023-10-10', 500, self.mod349_e)
        self._assert_mod349_refund_records('2023-10-01', '2023-10-31', 'E', [('2023', '05', 2500, 2000)])

    def test_mod349_successive_rectifications_credit_notes_in_rectified_period(self):
        # In May, a credit note of April rectifies April, and one without origin is netted with the May operations
        april = self._create_mod349_move('out_invoice', self.partner_pt, '2023-04-10', 1000, self.mod349_e)
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-05-10', 3000, self.mod349_e)
        self._create_mod349_refund(april, '2023-05-20', 100, self.mod349_e)
        self._create_mod349_move('out_refund', self.partner_pt, '2023-05-25', 50, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-10-10', 500, self.mod349_e)
        self._assert_mod349_refund_records('2023-10-01', '2023-10-31', 'E', [('2023', '05', 2950, 2450)])

    def test_mod349_refund_records_split_original_periods_and_operation_keys(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        invoice.button_draft()
        invoice.invoice_line_ids = [Command.create({
            'price_unit': 2000, 'quantity': 1, 'tax_ids': [Command.set(self.mod349_s.ids)],
        })]
        invoice.action_post()
        self._create_mod349_refund(invoice, '2023-03-10', 100, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-02-10', 200, self.mod349_s)
        self._create_mod349_refund(invoice, '2023-03-10', 300, self.mod349_s)
        february = self._create_mod349_move('out_invoice', self.partner_pt, '2023-02-10', 4000, self.mod349_e)
        self._create_mod349_refund(february, '2023-03-10', 400, self.mod349_e)
        march = self._create_mod349_move('out_invoice', self.partner_pt, '2023-03-10', 5000, self.mod349_e)
        self._create_mod349_refund(march, '2023-03-11', 500, self.mod349_e, reconcile=True)
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'E', [
            ('2023', '01', 1000, 900), ('2023', '02', 4000, 3600),
        ])
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'S', [('2023', '01', 1800, 1500)])

    def test_mod349_rectifications_per_period(self):
        january = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        february = self._create_mod349_move('out_invoice', self.partner_pt, '2023-02-10', 4000, self.mod349_e)
        self._create_mod349_refund(january, '2023-03-10', 100, self.mod349_e)
        self._create_mod349_refund(february, '2023-03-10', 400, self.mod349_e)
        options = self._generate_options(self.report, '2023-03-01', '2023-03-31', default_options={'unfold_all': True})
        lines = self.report._get_lines(options)
        refunds_e = next(index for index, line in enumerate(lines) if line.name == 'E. Intra-community sales refunds')
        # The line of the operator is split per rectified period, as in the BOE
        self.assertLinesValues(
            lines[refunds_e:refunds_e + 4],
            [0,                                   1,    2],
            [
                ('E. Intra-community sales refunds', '', 4500),
                ('Portuguese Biz',                 5000, 4500),
                ('2023/01',                        1000,  900),
                ('2023/02',                        4000, 3600),
            ],
            options,
        )

    def test_mod349_rectification_to_zero_per_period(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-03-10', 1000, self.mod349_e)
        options = self._generate_options(self.report, '2023-03-01', '2023-03-31', default_options={'unfold_all': True})
        lines = self.report._get_lines(options)
        refunds_e = next(index for index, line in enumerate(lines) if line.name == 'E. Intra-community sales refunds')
        # A full credit note leaves the new base at 0, but the rectification still unfolds
        self.assertLinesValues(
            lines[refunds_e:refunds_e + 3],
            [0,                                   1,    2],
            [
                ('E. Intra-community sales refunds', '',   0),
                ('Portuguese Biz',                 1000,   0),
                ('2023/01',                        1000,   0),
            ],
            options,
        )

    def test_mod349_refund_of_one_key_of_mixed_invoice(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        invoice.button_draft()
        invoice.invoice_line_ids = [Command.create({'price_unit': 500, 'quantity': 1, 'tax_ids': [Command.set(self.mod349_s.ids)]})]
        invoice.action_post()
        self._create_mod349_refund(invoice, '2023-03-10', 100, self.mod349_s)
        # Only the refunded key is rectified, the other one keeps its base
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'S', [('2023', '01', 500, 400)])
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'E', [])

    def test_mod349_refund_records_quarterly_acquisitions(self):
        january = self._create_mod349_move('in_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_a)
        february = self._create_mod349_move('in_invoice', self.partner_pt, '2023-02-10', 2000, self.mod349_a)
        self._create_mod349_refund(january, '2023-03-10', 100, self.mod349_a, reconcile=True)
        self._create_mod349_refund(february, '2023-04-10', 200, self.mod349_a)
        self._create_mod349_refund(january, '2023-07-10', 50, self.mod349_a)
        self._assert_mod349_refund_records(
            '2023-07-01', '2023-09-30', 'A', [('2023', '1T', 2700, 2650)], periodicity='trimester',
        )

    def test_mod349_same_period_refund_without_reconciliation(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        self._create_mod349_refund(invoice, '2023-01-20', 100, self.mod349_e)
        # The refund is linked to its invoice by the reversed entry, even if they are not reconciled together
        self.assertEqual(self._get_mod349_amounts('2023-01-01', '2023-01-31', 'E'), {'invoice': 900, 'refund': 0})
        # ... so there is nothing to rectify in the following periods
        self._assert_mod349_refund_records('2023-02-01', '2023-02-28', 'E', [])

    def test_mod349_previous_period_refund_paid_from_bank(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        refund = self._create_mod349_refund(invoice, '2023-03-10', 100, self.mod349_e)
        self._pay_mod349_refund(refund, '2023-03-15')
        # Being paid does not cancel the refund: it rectifies the January invoice
        self.assertEqual(self._get_mod349_amounts('2023-03-01', '2023-03-31', 'E'), {'invoice': 0, 'refund': 900})
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'E', [('2023', '01', 1000, 900)])

    def test_mod349_previous_period_refund_reconciled_with_current_invoice(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 1000, self.mod349_e)
        march_invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-03-05', 500, self.mod349_e)
        refund = self._create_mod349_refund(invoice, '2023-03-10', 100, self.mod349_e)
        self._reconcile_mod349_moves(march_invoice | refund)
        # The refund is not netted with the March invoice, it rectifies the January one
        self.assertEqual(self._get_mod349_amounts('2023-03-01', '2023-03-31', 'E'), {'invoice': 500, 'refund': 900})
        self._assert_mod349_refund_records('2023-03-01', '2023-03-31', 'E', [('2023', '01', 1000, 900)])

    def test_mod349_credit_note_without_link_not_reconciled(self):
        self._create_mod349_move('in_invoice', self.partner_pt, '2023-05-01', 100, self.mod349_a)
        refund = self._create_mod349_move('in_refund', self.partner_pt, '2023-05-10', 50, self.mod349_a)
        self._pay_mod349_refund(refund, '2023-05-15')
        # The invoice the credit note corrects is unknown: it is netted in its period and the report warns about it
        self.assertEqual(self._get_mod349_amounts('2023-05-01', '2023-05-31', 'A'), {'invoice': 50, 'refund': 0})
        self.assertEqual(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'), refund.display_name)

    def test_mod349_credit_note_without_link_reconciled_with_previous_invoice(self):
        invoice = self._create_mod349_move('in_invoice', self.partner_pt, '2023-04-01', 1000, self.mod349_a)
        refund = self._create_mod349_move('in_refund', self.partner_pt, '2023-05-01', 100, self.mod349_a)
        self._reconcile_mod349_moves(invoice | refund)
        # The reconciliation links the credit note to the invoice it corrects
        self.assertEqual(self._get_mod349_amounts('2023-05-01', '2023-05-31', 'A'), {'invoice': 0, 'refund': 900})
        self._assert_mod349_refund_records('2023-05-01', '2023-05-31', 'A', [('2023', '04', 1000, 900)])
        self.assertFalse(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'))

    def test_mod349_credit_note_without_link_partially_reconciled(self):
        invoice = self._create_mod349_move('in_invoice', self.partner_pt, '2023-04-01', 100, self.mod349_a)
        refund = self._create_mod349_move('in_refund', self.partner_pt, '2023-05-01', 150, self.mod349_a)
        self._reconcile_mod349_moves(invoice | refund)
        # Only 100 are reconciled with the invoice: the invoice the other 50 correct is unknown
        self.assertEqual(self._get_mod349_amounts('2023-05-01', '2023-05-31', 'A'), {'invoice': -50, 'refund': 0})
        self._assert_mod349_refund_records('2023-05-01', '2023-05-31', 'A', [('2023', '04', 100, 0)])
        self.assertEqual(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'), refund.display_name)

    def test_mod349_credit_note_without_link_several_keys(self):
        invoice = self._create_mod349_move('out_invoice', self.partner_pt, '2023-04-01', 1000, self.mod349_e)
        refund = self._create_mod349_move('out_refund', self.partner_pt, '2023-05-01', 100, self.mod349_e)
        for move, amount in ((invoice, 500), (refund, 200)):
            move.button_draft()
            move.invoice_line_ids = [Command.create({'price_unit': amount, 'quantity': 1, 'tax_ids': [Command.set(self.mod349_s.ids)]})]
            move.action_post()
        self._reconcile_mod349_moves(invoice | refund)
        # The invoice gives the rectified period, the credit note its amounts per key
        self._assert_mod349_refund_records('2023-05-01', '2023-05-31', 'E', [('2023', '04', 1000, 900)])
        self._assert_mod349_refund_records('2023-05-01', '2023-05-31', 'S', [('2023', '04', 500, 300)])
        self.assertFalse(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'))

    def test_mod349_credit_note_without_link_reconciled_with_several_invoices(self):
        march = self._create_mod349_move('in_invoice', self.partner_pt, '2023-03-01', 100, self.mod349_a)
        april = self._create_mod349_move('in_invoice', self.partner_pt, '2023-04-15', 300, self.mod349_a)
        refund = self._create_mod349_move('in_refund', self.partner_pt, '2023-05-01', 250, self.mod349_a)
        self._reconcile_mod349_moves(march | refund)
        self._reconcile_mod349_moves(april | refund)
        # The credit note is split by the amounts reconciled with each invoice: 100 for March, 150 for April
        self._assert_mod349_refund_records('2023-05-01', '2023-05-31', 'A', [
            ('2023', '03', 100, 0), ('2023', '04', 300, 150),
        ])
        self.assertFalse(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'))

    def test_mod349_credit_note_split_in_foreign_currency(self):
        usd = self.setup_other_currency('USD', rates=[('2023-01-01', 2.0), ('2023-04-01', 4.0)])
        january = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 100, self.mod349_e, usd)
        february = self._create_mod349_move('out_invoice', self.partner_pt, '2023-02-10', 100, self.mod349_e, usd)
        refund = self._create_mod349_move('out_refund', self.partner_pt, '2023-04-10', 200, self.mod349_e, usd)
        self._reconcile_mod349_moves(january | refund)
        self._reconcile_mod349_moves(february | refund)
        # Each invoice takes the amount reconciled in the company currency: 100 USD at the rate of the credit note
        self._assert_mod349_refund_records('2023-04-01', '2023-04-30', 'E', [
            ('2023', '01', 50, 25), ('2023', '02', 50, 25),
        ])

    def test_mod349_credit_note_with_line_out_of_mod349_split(self):
        january = self._create_mod349_move('out_invoice', self.partner_pt, '2023-01-10', 100, self.mod349_e)
        february = self._create_mod349_move('out_invoice', self.partner_pt, '2023-02-10', 100, self.mod349_e)
        refund = self._create_mod349_move('out_refund', self.partner_pt, '2023-04-10', 100, self.mod349_e)
        refund.button_draft()
        refund.invoice_line_ids = [Command.create({'price_unit': 200, 'quantity': 1, 'tax_ids': False})]
        refund.action_post()
        self._reconcile_mod349_moves(january | refund)
        self._reconcile_mod349_moves(february | refund)
        # Its total is not its base: the reconciled amounts do not tell which base is corrected
        self.assertEqual(self._get_mod349_amounts('2023-04-01', '2023-04-30', 'E'), {'invoice': -100, 'refund': 0})
        self.assertEqual(self._get_mod349_unattributed_credit_notes('2023-04-01', '2023-04-30'), refund.display_name)

    def test_mod349_credit_note_without_link_reconciled_with_several_invoices_and_keys(self):
        march = self._create_mod349_move('out_invoice', self.partner_pt, '2023-03-01', 100, self.mod349_e)
        april = self._create_mod349_move('out_invoice', self.partner_pt, '2023-04-15', 300, self.mod349_s)
        refund = self._create_mod349_move('out_refund', self.partner_pt, '2023-05-01', 100, self.mod349_e)
        refund.button_draft()
        refund.invoice_line_ids = [Command.create({'price_unit': 150, 'quantity': 1, 'tax_ids': [Command.set(self.mod349_s.ids)]})]
        refund.action_post()
        self._reconcile_mod349_moves(march | refund)
        self._reconcile_mod349_moves(april | refund)
        # Which key corrects which invoice is unknown: the credit note is netted in its period
        self.assertEqual(self._get_mod349_amounts('2023-05-01', '2023-05-31', 'E'), {'invoice': -100, 'refund': 0})
        self.assertEqual(self._get_mod349_unattributed_credit_notes('2023-05-01', '2023-05-31'), refund.display_name)

    def test_modelo_349_aeat_example(self):
        # 1. Purchases two batches of goods from the Dutch businessman NL123456789100, one on 12 May for an amount of 3,455.25 euros
        #    and another on 15 May for an amount of 2,841.91 euros  (tag A)
        inv_nl_1 = self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-12', 3455.25, self.mod349_a)
        self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-15', 2841.91, self.mod349_a)

        # 2. Makes a delivery of machines to the Portuguese businessman PT123456789, valued at 3,344.55 euros (tag E)
        self._create_mod349_move('out_invoice', self.partner_pt, '2023-05-20', 3344.55, self.mod349_e)

        # 3. Makes a triangular Operation (Tag T): purchase from Greece, delivered to Portugal
        self._create_mod349_move('out_invoice', self.partner_pt, '2023-05-22', 10609.31, self.mod349_t)

        # 4. Does an appraisal for a Portuguese businessman PT123456789 for an amount of 5,000 euros (tag S)
        self._create_mod349_move('in_invoice', self.partner_pt, '2023-05-25', 5000.00, self.mod349_s)

        # 5. Cancellation of first Dutch transaction in September
        refund_wizard = self.env['account.move.reversal'].with_context(
            active_ids=inv_nl_1.ids, active_model='account.move'
        ).create({
            'date': fields.Date.to_date('2023-09-01'),
            'journal_id': inv_nl_1.journal_id.id,
        })
        refund_res = refund_wizard.refund_moves()
        refund_nl = self.env['account.move'].browse(refund_res['res_id'])
        refund_nl.action_post()

        # --- TESTS ---
        options_may = self._generate_options(self.report, '2023-05-01', '2023-05-31')
        self.assertLinesValues(
            self.report._get_lines(options_may),
            [0,                                                                                                                                   2],
            [
                ('Summary',                                                                                                                      ''),
                ('Total number of intra-community operators',                                                                                     4),  # Grouped by partners
                ('Total amount of intra-community operations',                                                                             25251.02),
                ('Total number of intra-community refund operators',                                                                       0),
                ('Amount of intra-community refund operations',                                                                            0),
                ('Invoices',                                                                                                                     ''),
                ('E. Intra-community sales',                                                                                                3344.55),
                ('A. Intra-community purchases subject to taxes',                                                                           6297.16),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                     10609.31),
                ('S. Intra-community sales of services carried out by the declarant',                                                       5000.00),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Transfers of goods made under consignment sales contracts.',                                                                 0),
                ('D. Returns of goods previously sent from the TAI',                                                                              0),
                ('C. Replacements of goods',                                                                                                      0),
                ('Refunds',                                                                                                               ''),
                ('E. Intra-community sales refunds',                                                                                       0),
                ('A. Intra-community purchases subject to taxes',                                                                                 0),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Rectifications of transfers of goods made under consignment sale contracts.',                                                0),
                ('D. Rectifications of returned goods previously sent from the TAI',                                                              0),
                ('C. Rectifications for replacement of goods',                                                                                    0),
            ],
            options_may
        )

        options_sept = self._generate_options(self.report, '2023-09-01', '2023-09-30')
        self.assertLinesValues(
            self.report._get_lines(options_sept),
            [0,                                                                                                                                   2],
            [
                ('Summary',                                                                                                                      ''),
                ('Total number of intra-community operators',                                                                                     0),
                ('Total amount of intra-community operations',                                                                                    0),
                ('Total number of intra-community refund operators',                                                                       1),
                ('Amount of intra-community refund operations',                                                                      2841.91),
                ('Invoices',                                                                                                                     ''),
                ('E. Intra-community sales',                                                                                                      0),
                ('A. Intra-community purchases subject to taxes',                                                                                 0),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Transfers of goods made under consignment sales contracts.',                                                                 0),
                ('D. Returns of goods previously sent from the TAI',                                                                              0),
                ('C. Replacements of goods',                                                                                                      0),
                ('Refunds',                                                                                                               ''),
                ('E. Intra-community sales refunds',                                                                                       0),
                ('A. Intra-community purchases subject to taxes',                                                                           2841.91),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Rectifications of transfers of goods made under consignment sale contracts.',                                                0),
                ('D. Rectifications of returned goods previously sent from the TAI',                                                              0),
                ('C. Rectifications for replacement of goods',                                                                                    0),
            ],
            options_sept
        )

    def test_modelo_349_credit_notes(self):
        # 1. Purchases two batches of goods from the Dutch businessman NL123456789100, one on 1st May for an amount of 300 euros
        #    and another on 15 May for an amount of 1000 euros  (tag A)
        inv_1 = self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-01', 300, self.mod349_a)
        inv_2 = self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-15', 1000, self.mod349_a)

        # 2. Makes a refund for 500€, fully cancelling the invoice of 300€. Without original invoice, the remaining
        #    200€ correct the other operations of the period: 1300 - 500 = 800
        refund_1 = self._create_mod349_move('in_refund', self.partner_nl, '2023-05-015', 500, self.mod349_a)

        to_reconcile = (refund_1 | inv_1).line_ids.filtered(lambda l: l.account_id.reconcile)
        to_reconcile.reconcile()
        self.assertEqual(inv_1.line_ids.filtered(lambda l: l.account_id.reconcile).amount_residual, 0.0)

        # --- TESTS ---
        options_may = self._generate_options(self.report, '2023-05-01', '2023-05-31')
        self.assertLinesValues(
            self.report._get_lines(options_may),
            [0,                                                                                                                                   2],
            [
                ('Summary',                                                                                                                      ''),
                ('Total number of intra-community operators',                                                                                     1),  # Grouped by partners
                ('Total amount of intra-community operations',                                                                                  800),
                ('Total number of intra-community refund operators',                                                                       0),
                ('Amount of intra-community refund operations',                                                                            0),
                ('Invoices',                                                                                                                     ''),
                ('E. Intra-community sales',                                                                                                      0),
                ('A. Intra-community purchases subject to taxes',                                                                               800),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Transfers of goods made under consignment sales contracts.',                                                                 0),
                ('D. Returns of goods previously sent from the TAI',                                                                              0),
                ('C. Replacements of goods',                                                                                                      0),
                ('Refunds',                                                                                                               ''),
                ('E. Intra-community sales refunds',                                                                                       0),
                ('A. Intra-community purchases subject to taxes',                                                                                 0),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Rectifications of transfers of goods made under consignment sale contracts.',                                                0),
                ('D. Rectifications of returned goods previously sent from the TAI',                                                              0),
                ('C. Rectifications for replacement of goods',                                                                                    0),
            ],
            options_may
        )

        # reconcile the refund and inv_2, partially refunding the invoice of 1000€
        to_reconcile = (refund_1 | inv_2).line_ids.filtered(lambda l: l.account_id.reconcile)
        to_reconcile.reconcile()
        self.assertEqual(refund_1.line_ids.filtered(lambda l: l.account_id.reconcile).amount_residual, 0.0)

        # need to clear the cache dedicated to the report, as the test is run in a single transaction
        del self.env.cr.cache['_get_modelo349_data']

        self.assertLinesValues(
            self.report._get_lines(options_may),
            [0,                                                                                                                                   2],
            [
                ('Summary',                                                                                                                      ''),
                ('Total number of intra-community operators',                                                                                     1),
                ('Total amount of intra-community operations',                                                                                  800),
                ('Total number of intra-community refund operators',                                                                       0),
                ('Amount of intra-community refund operations',                                                                            0),
                ('Invoices',                                                                                                                     ''),
                ('E. Intra-community sales',                                                                                                      0),
                ('A. Intra-community purchases subject to taxes',                                                                               800),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Transfers of goods made under consignment sales contracts.',                                                                 0),
                ('D. Returns of goods previously sent from the TAI',                                                                              0),
                ('C. Replacements of goods',                                                                                                      0),
                ('Refunds',                                                                                                               ''),
                ('E. Intra-community sales refunds',                                                                                       0),
                ('A. Intra-community purchases subject to taxes',                                                                                 0),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Rectifications of transfers of goods made under consignment sale contracts.',                                                0),
                ('D. Rectifications of returned goods previously sent from the TAI',                                                              0),
                ('C. Rectifications for replacement of goods',                                                                                    0),
            ],
            options_may
        )

    def test_modelo_349_payments(self):
        # Ensure invoices paid during the report's period are not removed as the ones with a credit note
        inv_1 = self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-01', 300, self.mod349_a)
        inv_2 = self._create_mod349_move('in_invoice', self.partner_nl, '2023-05-15', 1000, self.mod349_a)

        refund_1 = self._create_mod349_move('in_refund', self.partner_nl, '2023-05-15', 500, self.mod349_a)

        to_reconcile = (refund_1 | inv_1).line_ids.filtered(lambda l: l.account_id.reconcile)
        to_reconcile.reconcile()
        self.assertEqual(inv_1.line_ids.filtered(lambda l: l.account_id.reconcile).amount_residual, 0.0)

        payment_wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=inv_2.id
        ).create({
            'journal_id': self.company_data['default_journal_bank'].id,
            'payment_method_line_id': self.inbound_payment_method_line.id,
            'payment_date': '2023-05-20',
        })
        payment_wizard.action_create_payments()
        self.assertEqual(inv_2.line_ids.filtered(lambda l: l.account_id.reconcile).amount_residual, 0.0)

        # --- TESTS ---
        options_may = self._generate_options(self.report, '2023-05-01', '2023-05-31')
        self.assertLinesValues(
            self.report._get_lines(options_may),
            [0,                                                                                                                                   2],
            [
                ('Summary',                                                                                                                      ''),
                ('Total number of intra-community operators',                                                                                     1),
                ('Total amount of intra-community operations',                                                                                  800),
                ('Total number of intra-community refund operators',                                                                       0),
                ('Amount of intra-community refund operations',                                                                            0),
                ('Invoices',                                                                                                                     ''),
                ('E. Intra-community sales',                                                                                                      0),
                ('A. Intra-community purchases subject to taxes',                                                                               800),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Transfers of goods made under consignment sales contracts.',                                                                 0),
                ('D. Returns of goods previously sent from the TAI',                                                                              0),
                ('C. Replacements of goods',                                                                                                      0),
                ('Refunds',                                                                                                               ''),
                ('E. Intra-community sales refunds',                                                                                       0),
                ('A. Intra-community purchases subject to taxes',                                                                                 0),
                ('T. Sales to other member states exempted of intra-community taxes in case of triangular operations',                            0),
                ('S. Intra-community sales of services carried out by the declarant',                                                             0),
                ('I. Intra-community purchases of services',                                                                                      0),
                ('M. Intra-community sales of goods after an importation exempted of taxes',                                                      0),
                ('H. Intra-community sales of goods after an import exempted of taxes made for the fiscal representative',                        0),
                ('R. Rectifications of transfers of goods made under consignment sale contracts.',                                                0),
                ('D. Rectifications of returned goods previously sent from the TAI',                                                              0),
                ('C. Rectifications for replacement of goods',                                                                                    0),
            ],
            options_may
        )
