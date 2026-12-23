# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _get_subscription_period_moves(self):
        """ Return the moves of self created for a period of a subscription of goods.
        Their deadline is the end of that period (see sale.order.line._prepare_procurement_values).
        """
        return self.filtered(
            lambda m: m.sale_line_id
            and m.sale_line_id.sudo().order_id.subscription_state != '7_upsell'
            and m.sale_line_id.sudo()._get_stock_subscription_lines()
        )

    def _get_subscription_period_date(self):
        """ Return the date used to know to which subscription period the move belongs, if any.
        A return belongs to the period of the move it returns.
        """
        self.ensure_one()
        if not self._get_subscription_period_moves():
            return False
        deadline = self.date_deadline or self.origin_returned_move_id.date_deadline
        return deadline and deadline.date()

    def _prepare_merge_moves_distinct_fields(self):
        fields = super()._prepare_merge_moves_distinct_fields()
        # Never merge moves of different subscription periods, even when stock.merge_ignore_date_deadline is set
        if 'date_deadline' not in fields and self._get_subscription_period_moves():
            fields.append('date_deadline')
        return fields
