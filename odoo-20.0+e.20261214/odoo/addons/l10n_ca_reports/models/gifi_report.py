import re

from odoo import models

GIFI_LINE_CODE_REGEX = re.compile(r'CA_GIFI_(\d{4})')


class L10nCaGifiReportHandler(models.AbstractModel):
    _name = 'l10n_ca.gifi.report.handler'
    _inherit = 'account.report.custom.handler'
    _description = 'Canadian GIFI Report Custom Handler'

    def _get_gifi_export_rows(self, report, options):
        """ The GIFI is filed with one row per GIFI code, in whole dollars."""
        # The amounts are rounded even if the rounding is disabled on screen
        options = report.get_options({**options, 'integer_rounding_enabled': True})

        if len(options['columns']) == 1:
            amount_titles = [self.env._("Amount")]
        else:
            # One column per compared period
            amount_titles = [header['name'] for header in options['column_headers'][0]]
        titles = [self.env._("GIFI Code"), self.env._("Description"), *amount_titles]

        gifi_codes = {
            report_line.id: match[1]
            for report_line in report.line_ids
            if (match := GIFI_LINE_CODE_REGEX.fullmatch(report_line.code or ''))
        }
        rows = []
        for line in report._get_lines(options):
            model, res_id = report._get_model_info_from_id(line.id)
            # The schedules, the accounts, the totals and the accounts without GIFI code don't have one
            gifi_code = model == 'account.report.line' and gifi_codes.get(res_id)
            amounts = [column.no_format or 0 for column in line.columns]
            if gifi_code and any(amounts):
                rows.append((gifi_code, line.name.removeprefix(f'{gifi_code} - '), *amounts))
        return titles, rows

    def _inject_report_into_xlsx_sheet(self, options, workbook):
        report = self.env['account.report'].browse(options['report_id'])
        titles, rows = self._get_gifi_export_rows(report, options)

        sheet = workbook.add_worksheet(report.name)
        title_format = workbook.add_format({'bold': True, 'bottom': 1})
        amount_format = workbook.add_format({'num_format': '#,##0'})
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 60)
        sheet.set_column(2, len(titles) - 1, 16)

        sheet.write_row(0, 0, titles, title_format)
        for row_index, (gifi_code, description, *amounts) in enumerate(rows, start=1):
            sheet.write_string(row_index, 0, gifi_code)
            sheet.write_string(row_index, 1, description)
            sheet.write_row(row_index, 2, amounts, amount_format)
