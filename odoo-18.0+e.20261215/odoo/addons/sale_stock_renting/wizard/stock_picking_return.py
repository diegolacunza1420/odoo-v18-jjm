# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.tools import float_compare


class StockReturnPicking(models.TransientModel):
    _inherit = "stock.return.picking"

    def _compute_moves_locations(self):
        super()._compute_moves_locations()
        for wizard in self:
            if wizard.product_return_moves:
                wizard.product_return_moves = wizard.product_return_moves.filtered(lambda r: not r.move_id.sale_line_id.is_rental)

    def _prepare_picking_default_values(self):
        vals = super()._prepare_picking_default_values()
        # a hybrid delivery has the rental location as destination, but only its non-rental moves can be returned: return them from where they were delivered
        rental_loc = self.picking_id.company_id.rental_loc_id
        if rental_loc and vals.get('location_id') == rental_loc.id:
            vals['location_id'] = self._get_delivered_location().id
        return vals

    def _get_delivered_location(self):
        self.ensure_one()
        returned_lines = self.product_return_moves.filtered(lambda line: float_compare(line.quantity, 0, precision_rounding=line.uom_id.rounding) > 0)
        delivered_locations = returned_lines.move_id.location_dest_id
        common_parent = delivered_locations[:1]
        while common_parent and not all(location._child_of(common_parent) for location in delivered_locations):
            common_parent = common_parent.location_id
        # a view location shouldn't be the source of a transfer
        if not common_parent or common_parent.usage == 'view':
            return self.picking_id.picking_type_id.default_location_dest_id
        return common_parent
