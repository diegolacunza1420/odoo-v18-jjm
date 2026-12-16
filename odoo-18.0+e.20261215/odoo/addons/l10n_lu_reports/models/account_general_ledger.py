# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from itertools import groupby

from odoo.tools import SQL, float_compare

from odoo import api, models, _

PCN_ACCOUNT_MAPPING = {
    '513': ('5131', '5132'),
    '517': ('5171', '5172'),
    '484': ('484', '485'),
    '485': ('484', '485'),
}


class AccountGeneralLedger(models.AbstractModel):
    _inherit = 'account.general.ledger.report.handler'

    def _custom_options_initializer(self, report, options, previous_options):
        super()._custom_options_initializer(report, options, previous_options)
        if self.env.company.account_fiscal_country_id.code == 'LU':
            options.setdefault('buttons', []).append({
                'name': _('FAIA'),
                'sequence': 50,
                'action': 'export_file',
                'action_param': 'l10n_lu_export_saft_to_xml',
                'file_export_type': _('XML')
            })

    def _check_l10n_lu_saft_report_expense_income_lines(self, options, values):
        """
        Check that enough expense (class 6) and income (class 7) accounts
        have partners assigned.
        """
        def get_lines_action(message, line_ids, level='warning'):
            return {
                'message': message,
                'action_text': _('View Journal Items'),
                'action': self.env['account.move.line'].browse(line_ids)._get_records_action(name=_("Journal Items without Partners")),
                'level': level,
            }
        charges_produits_groups = self.env['account.move.line']._read_group(
            domain=[
                ('date', '<=', options['date']['date_to']),
                ('date', '>=', options['date']['date_from']),
                ('company_id', '=', self.env.company.id),
                ('parent_state', 'in', ['posted', 'draft'] if options['all_entries'] else ['posted']),
                '|', ('account_id.code', '=like', '6%'), ('account_id.code', '=like', '7%'),
            ],
            groupby=[
                'account_root_id',
                'partner_id',
                'move_id'
            ],
            aggregates=[
                'id:array_agg',
            ]
        )

        results_dict = {
            class_code: {
                'total': 0,
                'without_partner_ids': [],
            } for class_code in ('6', '7')
        }

        for root_id, line_partner_id, move_id, line_ids in charges_produits_groups:
            class_code = root_id.name[0]
            if not line_partner_id and not move_id.partner_id:
                results_dict[class_code]['without_partner_ids'].extend(line_ids)
            results_dict[class_code]['total'] += len(line_ids)

        for class_code in ('6', '7'):
            percent_missing_partner = (
                len(results_dict[class_code]['without_partner_ids']) / results_dict[class_code]['total']
                if results_dict[class_code]['total']
                else 0
            )
            if round(percent_missing_partner, 2) >= 0.3:
                values['errors'][f'missing_code_{class_code}_partners'] = get_lines_action(
                    _("%(percent)s percent of class %(code)s lines are missing a partner.",
                        percent=int(percent_missing_partner * 100),
                        code=class_code,
                    ),
                    results_dict[class_code]['without_partner_ids'],
                )

    def _saft_fill_report_general_ledger_line_post_hook(self, move_vals, line_vals):
        """
        Overwritten to comply with expectations for lines with charges
        accounts (class 7) and produits (class 7) accounts.
        lines.

        If there is only one partner value on these lines, then the partner
        is removed from the Transaction Line element and added to the
        Transaction element.

        If there are multiple partner values (including None) on these lines,
        then the partner is removed from the Transaction element.
        """
        super()._saft_fill_report_general_ledger_line_post_hook(move_vals, line_vals)
        if ('multi_6_7_partner' not in move_vals
            and self.env.company.account_fiscal_country_id.code == 'LU'
            and line_vals['account_code'][0] in {'6', '7'}
        ):
            move_vals['6_7_partners'] = move_vals.setdefault('6_7_partners', {}) | {
                line_vals['id']: line_vals['partner_id'],
            }
            if len(set(move_vals['6_7_partners'].values())) == 1:
                move_vals['partner_id'] = line_vals['partner_id']
                line_vals['partner_id'] = None
            else:
                move_vals.update({
                    'partner_id': None,
                    'multi_6_7_partner': True,
                })
                for line in move_vals['line_vals_list']:
                    if line['id'] in move_vals['6_7_partners']:
                        line['partner_id'] = move_vals['6_7_partners'][line['id']]

    @api.model
    def _fill_l10n_lu_saft_report_invoices_values(self, options, values):
        def get_product_action(message, product_ids, level='warning'):
            return {
                'message': message,
                'action_text': _('View Products'),
                'action': self.env['product.product'].browse(product_ids)._get_records_action(name=_("Invalid Products")),
                'level': level,
            }

        def _get_product_vals_list(values, encountered_product_ids):
            product_template_name = self.env['product.template']._field_to_sql('product_template', 'name')
            uom_name = self.env['uom.uom']._field_to_sql('uom', 'name')
            base_uom_name = self.env['uom.uom']._field_to_sql('base_uom', 'name')
            self._cr.execute(SQL(
                '''
                SELECT
                    product.id,
                    product.barcode,
                    %(product_template_name)s             AS name,
                    product.product_tmpl_id,
                    product.default_code,
                    product_category.name               AS product_category,
                    %(uom_name)s                        AS standard_uom,
                    uom.uom_type                        AS uom_type,
                    TRUNC(uom.factor, 8)                AS uom_ratio,
                    CASE
                        WHEN uom.factor != 0
                        THEN TRUNC((1.0 / uom.factor), 8)
                        ELSE 0
                    END                                 AS ratio,
                    %(base_uom_name)s                   AS base_uom
                FROM product_product product
                    LEFT JOIN product_template          ON product_template.id = product.product_tmpl_id
                    LEFT JOIN product_category          ON product_category.id = product_template.categ_id
                    LEFT JOIN uom_uom uom               ON uom.id = product_template.uom_id
                    LEFT JOIN uom_uom base_uom          ON base_uom.category_id = uom.category_id AND base_uom.uom_type='reference'
                WHERE product.id in %(encountered_product_ids)s
                ORDER BY default_code
                ''',
                product_template_name=product_template_name,
                uom_name=uom_name,
                base_uom_name=base_uom_name,
                encountered_product_ids=tuple(encountered_product_ids)
            ))

            product_vals_list = self._cr.dictfetchall()
            duplicate_product_ids = set()
            empty_product_ids = set()
            for product_code, grouped_products in groupby(product_vals_list, key=lambda product: product['default_code']):
                product_list = list(grouped_products)
                if not product_code:
                    empty_product_ids.update(product_list_item['id'] for product_list_item in product_list)
                elif len(product_list) > 1:
                    for product in product_list:
                        duplicate_product_ids.add(product['id'])
            if duplicate_product_ids:
                values['errors']['product_duplicate_ref'] = get_product_action(
                    _("Some products have duplicate 'Internal Reference', please make them unique."),
                    list(duplicate_product_ids),
                    level='danger'
                )
            if empty_product_ids:
                values['errors']['product_missing_ref'] = get_product_action(
                    _("Some products are missing `Internal Reference`, please define them."),
                    list(empty_product_ids),
                    level='danger'
                )
            return product_vals_list

        res = {
            'total_invoices_debit': 0.0,
            'total_invoices_credit': 0.0,
            'total_bills_debit': 0.0,
            'total_bills_credit': 0.0,
            'invoice_vals_list': [],
            'uoms': [],
            'product_vals_list': [],
        }

        # Fill 'total_invoices_debit', 'total_invoices_credit', 'total_bills_debit', 'total_bills_credit', 'invoice_vals_list'.
        encountered_product_ids = set()
        encountered_product_uom_ids = set()

        # TODO: to remove in master, do not include the in_invoice if the template was not updated
        template_tree = self.env['ir.qweb']._load('l10n_lu_reports.saft_template_inherit_l10n_lu_saft')[0]
        missing_tree_node = template_tree.findall('.//PurchaseInvoices')

        # previously used values['move_vals_list'], iterating over all entries.
        # faster to use the journal-specific lists and skip non-invoice journals
        for journal_vals in values['journal_vals_list']:
            if journal_vals['type'] not in {'sale', 'purchase'}:
                continue
            for move_vals in journal_vals['move_vals_list']:
                # TODO: to remove in master, do not include the in_invoice if
                # the template was not updated
                if (not missing_tree_node
                    and move_vals['type'] not in {'out_invoice', 'out_refund'}
                    ) or move_vals['type'] not in {
                    'out_invoice', 'out_refund', 'in_invoice', 'in_refund',
                }:
                    continue

                move_vals.update({
                    'invoice_line_vals_list': [],
                    'tax_detail_vals_list': [],
                    'total_invoice_untaxed_balance': 0.0,
                    'total_invoice_tax_balance': 0.0,
                })
                tax_factors = dict()

                for line_vals in move_vals['line_vals_list']:
                    if (tax_id := line_vals['tax_line_id']):
                        # Each tax should appear only once in the tax table
                        if tax_id not in tax_factors:
                            tax_factors[tax_id] = {
                                'currency_id': line_vals['currency_id'],
                                'currency_code': line_vals['currency_code'],
                                'tax_id': line_vals['tax_line_id'],
                                'tax_name': line_vals['tax_name'],
                                'tax_amount': line_vals['tax_amount'],
                                'tax_base_amount': line_vals['tax_base_amount'],
                                'tax_amount_type': line_vals['tax_amount_type'],
                                'amount': line_vals['balance'],
                                'amount_currency': line_vals['amount_currency'],
                                'rate': line_vals['rate'],
                            }
                        # only sum amounts if same sign as first repartition line
                        elif line_vals['balance'] * tax_factors[tax_id]['amount'] > 0:
                            tax_factors[tax_id]['amount'] += line_vals['balance']
                            tax_factors[tax_id]['amount_currency'] += line_vals['amount_currency']
                        move_vals['total_invoice_tax_balance'] -= line_vals['balance']
                    elif not line_vals['account_type'] in ('asset_receivable', 'liability_payable') and line_vals['display_type'] == 'product':
                        move_vals['total_invoice_untaxed_balance'] -= line_vals['balance']
                        if line_vals['balance'] > 0.0:
                            total_debit_key = 'total_invoices_debit' if move_vals['type'] in ('out_invoice', 'out_refund') else 'total_bills_debit'
                            res[total_debit_key] += line_vals['balance']
                        else:
                            total_credit_key = 'total_invoices_credit' if move_vals['type'] in ('out_invoice', 'out_refund') else 'total_bills_credit'
                            res[total_credit_key] -= line_vals['balance']
                        if line_vals['product_id']:
                            encountered_product_ids.add(line_vals['product_id'])
                        if line_vals['product_uom_id']:
                            encountered_product_uom_ids.add(line_vals['product_uom_id'])
                        move_vals['invoice_line_vals_list'].append(line_vals)

                move_vals['tax_detail_vals_list'] = list(tax_factors.values())
                res['invoice_vals_list'].append(move_vals)
                move_vals['total_invoice_balance'] = move_vals['total_invoice_untaxed_balance'] + move_vals['total_invoice_tax_balance']

        # Fill 'uoms'.
        uoms = self.env['uom.uom'].browse(list(encountered_product_uom_ids))
        non_ref_uoms = uoms.filtered(lambda uom: uom.uom_type != 'reference')
        if non_ref_uoms:
            # search base UoM for UoM master table
            uoms |= self.env['uom.uom'].search([('category_id', 'in', non_ref_uoms.category_id.ids), ('uom_type', '=', 'reference')])
        res['uoms'] = uoms

        # Fill 'product_vals_list'.
        if len(encountered_product_ids) > 0:
            res['product_vals_list'] = _get_product_vals_list(values, encountered_product_ids)
        values.update(res)

    @api.model
    def _fill_l10n_lu_saft_report_account_values(self, options, values):
        currency_precision = values['company'].currency_id.decimal_places

        # add standard account id
        for account_vals in values['account_vals_list']:
            group_code = account_vals['account'].group_id.code_prefix_start
            if not group_code:
                account_vals['standard_account'] = account_vals['account'].code
            elif group_code[:3] in PCN_ACCOUNT_MAPPING:
                account_vals['standard_account'] = (
                    PCN_ACCOUNT_MAPPING[group_code[:3]][0]
                    if float_compare(account_vals['closing_balance'], 0, precision_digits=currency_precision) > 0
                    else PCN_ACCOUNT_MAPPING[group_code[:3]][1]
                )
            else:
                account_vals['standard_account'] = group_code

    @api.model
    def _l10n_lu_prepare_saft_report_values(self, report, options):
        template_vals = self._saft_prepare_report_values(report, options)

        template_vals.update({
            'xmlns': 'urn:OECD:StandardAuditFile-Taxation/2.00',
            'file_version': '2.01',
            'accounting_basis': 'Invoice Accounting',
        })
        self._fill_l10n_lu_saft_report_invoices_values(options, template_vals)
        self._fill_l10n_lu_saft_report_account_values(options, template_vals)
        self._check_l10n_lu_saft_report_expense_income_lines(options, template_vals)
        return template_vals

    @api.model
    def l10n_lu_export_saft_to_xml(self, options):
        report = self.env['account.report'].browse(options['report_id'])
        template_vals = self._l10n_lu_prepare_saft_report_values(report, options)
        file_data = report._generate_file_data_with_error_check(
            options,
            self.env['ir.qweb']._render,
            {'values': template_vals, 'template': 'l10n_lu_reports.saft_template_inherit_l10n_lu_saft', 'file_type': 'xml'},
            template_vals['errors'],
        )
        return file_data
