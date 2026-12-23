from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_vn_reports.tests.test_tax_report import TestL10nVnTaxReport


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nVnXmlExport(TestL10nVnTaxReport):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.vat = '0100109106'
        cls.handler = cls.env['l10n_vn_reports.form_01_gtgt.report.handler']
        cls.default_wizard_input = {
            'business_activity': 'ordinary',
            'business_activity_code': '00',
            'business_activity_label': 'Hoạt động sản xuất kinh doanh thông thường',
            'first_time': True,
            'adjustment_no': 0,
            'show_dependent_unit': False,
            'dependent_unit_name': '',
            'dependent_unit_tax_code': '',
            'province_code': '',
            'province_name': '',
            'ward': '',
        }

    def _export_xml(self, date_from, date_to, wizard_data=None):
        options = self._generate_options(self.tax_report, date_from, date_to)
        options['l10n_vn_xml_export'] = {**self.default_wizard_input, **(wizard_data or {})}
        return self.handler.export_tax_report_to_xml(options)['file_content'].decode()

    def test_xml_export_missing_vat_raises(self):
        self.env.company.vat = False
        options = self._generate_options(self.tax_report, '2026-05-01', '2026-05-31')
        options['l10n_vn_xml_export'] = self.default_wizard_input.copy()
        with self.assertRaises(UserError):
            self.handler.export_tax_report_to_xml(options)

    @freeze_time('2026-05-31')
    def test_xml_export_monthly_period(self):
        self.env.company.write({
            'city': 'Phường Tùng Thiện',
            'state_id': self.env.ref('base.state_vn_VN-HN').id,
        })
        tax_sale_ktpvdc = self.env.ref(f'account.{self.company_data['company'].id}_tax_sale_ktpvdc')
        self._create_invoice(
            move_type='out_invoice',
            invoice_date='2026-05-15',
            post=True,
            invoice_line_ids=[
                self._prepare_invoice_line(price_unit=1000000, tax_ids=[self.tax_sale_10.id]),
                self._prepare_invoice_line(price_unit=300000, tax_ids=[tax_sale_ktpvdc.id]),
            ],
        )
        self.env['account.report.external.value'].create({
            'name': 'Box 32b',
            'value': 250000,
            'date': '2026-05-31',
            'target_report_expression_id': self.env.ref('l10n_vn.form_01_gtgt_report_C_II_e_amount_untaxed').id,
            'company_id': self.env.company.id,
        })
        xml = self._export_xml('2026-05-01', '2026-05-31')
        # Header
        self.assertIn('<kieuKy>M</kieuKy>', xml)
        self.assertIn('<kyKKhai>05/2026</kyKKhai>', xml)
        self.assertIn(f'<mst>{self.env.company.vat}</mst>', xml)
        self.assertIn('<maTKhai>2032</maTKhai>', xml)
        self.assertIn('<pbanTKhaiXML>3.0.9</pbanTKhaiXML>', xml)
        self.assertIn('<ngayLapTKhai>2026-05-31</ngayLapTKhai>', xml)
        self.assertIn('<loaiTKhai>C</loaiTKhai>', xml)
        # Taxpayer address
        self.assertIn('<tenXaNNT>Phường Tùng Thiện</tenXaNNT>', xml)
        self.assertIn('<maTinhNNT>VN-HN</maTinhNNT>', xml)
        self.assertIn('<tenTinhNNT>Hà Nội</tenTinhNNT>', xml)
        # Boxes
        self.assertIn('<ct32b>250000</ct32b>', xml)
        self.assertIn('<ct27>750000</ct27>', xml)  # [29] + [30] + [32] + [32a] - [32b]
        self.assertIn('<ct34a>300000</ct34a>', xml)
        self.assertIn('<ct34>1050000</ct34>', xml)  # [26] + [27] + [34a]

    @freeze_time('2026-06-30')
    def test_xml_export_quarterly_period(self):
        xml = self._export_xml('2026-04-01', '2026-06-30')
        self.assertIn('<kieuKy>Q</kieuKy>', xml)
        self.assertIn('<kyKKhai>2/2026</kyKKhai>', xml)

    @freeze_time('2026-05-31')
    def test_xml_export_branch_with_own_vat(self):
        main_company = self.env.company
        branch = self._create_company(name='Branch A1', parent_id=main_company.id, vat='0100109106-001')
        for company, amount in [(main_company, 1000000), (branch, 2000000)]:
            self._create_invoice(
                move_type='out_invoice',
                invoice_date='2026-05-15',
                post=True,
                company_id=company.id,
                invoice_line_ids=[self._prepare_invoice_line(price_unit=amount, tax_ids=[self.tax_sale_10.id])],
            )

        for company, expected_vat, expected_base in [
            (main_company, '0100109106', 1000000),
            (branch, '0100109106-001', 2000000),
        ]:
            with self.subTest(company=company.name):
                report = self.env.ref('l10n_vn_reports.l10n_vn_tax_report').with_context(allowed_company_ids=company.ids)
                options = self._generate_options(report, '2026-05-01', '2026-05-31')
                xml_button = next(button for button in options['buttons'] if button.get('action') == 'print_tax_report_to_xml')
                self.assertFalse(xml_button.get('error_action'))

                options['l10n_vn_xml_export'] = self.default_wizard_input
                handler = self.handler.with_context(allowed_company_ids=company.ids)
                xml = handler.export_tax_report_to_xml(options)['file_content'].decode()
                self.assertIn(f'<mst>{expected_vat}</mst>', xml)
                self.assertIn(f'<ct32>{expected_base}</ct32>', xml)

    @freeze_time('2026-05-31')
    def test_xml_export_tax_unit_with_branches(self):
        main_company = self.env.company
        branch_1 = self._create_company(name='Branch A1', parent_id=main_company.id, vat='0100109106-001')
        branch_2 = self._create_company(name='Branch A2', parent_id=main_company.id, vat='0100109106-002')
        tax_unit = self.env['account.tax.unit'].create({
            'name': 'Tax unit A + A1',
            'country_id': self.env.ref('base.vn').id,
            'vat': '0100109113',
            'main_company_id': main_company.id,
            'company_ids': [Command.set((main_company + branch_1).ids)],
        })
        for company, amount in [(main_company, 1000000), (branch_1, 2000000), (branch_2, 4000000)]:
            self._create_invoice(
                move_type='out_invoice',
                invoice_date='2026-05-15',
                post=True,
                company_id=company.id,
                invoice_line_ids=[self._prepare_invoice_line(price_unit=amount, tax_ids=[self.tax_sale_10.id])],
            )

        for companies, tax_unit_option, expected_vat, expected_base in [
            (main_company + branch_1, tax_unit.id, '0100109113', 3000000),
            (branch_2, 'company_only', '0100109106-002', 4000000),
        ]:
            with self.subTest(companies=companies.mapped('name')):
                report = self.env.ref('l10n_vn_reports.l10n_vn_tax_report').with_context(allowed_company_ids=companies.ids)
                options = self._generate_options(report, '2026-05-01', '2026-05-31', default_options={'tax_unit': tax_unit_option})
                self.assertEqual(options['tax_unit'], tax_unit_option)
                self.assertEqual({company['id'] for company in options['companies']}, set(companies.ids))
                xml_button = next(button for button in options['buttons'] if button.get('action') == 'print_tax_report_to_xml')
                self.assertFalse(xml_button.get('error_action'))

                options['l10n_vn_xml_export'] = self.default_wizard_input
                handler = self.handler.with_context(allowed_company_ids=companies.ids)
                xml = handler.export_tax_report_to_xml(options)['file_content'].decode()
                self.assertIn(f'<mst>{expected_vat}</mst>', xml)
                self.assertIn(f'<ct32>{expected_base}</ct32>', xml)

    @freeze_time('2026-05-31')
    def test_xml_export_dependent_unit(self):
        xml = self._export_xml('2026-05-01', '2026-05-31', {
            'business_activity': 'power_generation',
            'business_activity_code': '04',
            'show_dependent_unit': True,
            'dependent_unit_name': 'Nhà máy điện',
            'dependent_unit_tax_code': '0100109106-001',
            'province_code': 'VN-HN',
            'province_name': 'Hà Nội',
            'ward': 'Phường Tùng Thiện',
        })
        self.assertIn('<ct11a_phuongXa_ten>Phường Tùng Thiện</ct11a_phuongXa_ten>', xml)
        self.assertIn('<ct11c_tinhTP_ten>Hà Nội</ct11c_tinhTP_ten>', xml)
        self.assertNotIn('ct11b_quanHuyen', xml)

    @freeze_time('2026-05-31')
    def test_xml_export_appendix_included(self):
        for move_type, tax in [
            ('in_invoice', self.tax_purchase_8),
            ('out_invoice', self.tax_sale_8),
        ]:
            self._create_invoice(
                move_type=move_type,
                invoice_date='2026-05-15',
                post=True,
                invoice_line_ids=[self._prepare_invoice_line(price_unit=1000000, tax_ids=[tax.id])],
            )
        xml = self._export_xml('2026-05-01', '2026-05-31')
        self.assertIn('<PL_NQ142_GTGT>', xml)

    @freeze_time('2026-05-31')
    def test_xml_export_appendix_absent(self):
        self._create_invoice(
            move_type='out_invoice',
            invoice_date='2026-05-15',
            post=True,
            invoice_line_ids=[self._prepare_invoice_line(price_unit=1000000, tax_ids=[self.tax_sale_10.id])],
        )
        xml = self._export_xml('2026-05-01', '2026-05-31')
        self.assertNotIn('<PL_NQ142_GTGT>', xml)
