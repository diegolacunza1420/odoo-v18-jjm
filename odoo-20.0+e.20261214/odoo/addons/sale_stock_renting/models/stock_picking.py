from odoo import api, models
from odoo.fields import Command


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _should_ignore_backorders(self):
        return super()._should_ignore_backorders() and not any(
            move.sale_line_id.is_rental for move in self.move_ids
        )

    def _create_return(self):
        return_picking = super()._create_return()
        return_picking.move_ids = [Command.delete(m.id) for m in return_picking.move_ids.filtered(lambda m: m.sale_line_id.is_rental)]
        return return_picking

    def _prepare_return_picking_default_values(self):
        vals = super()._prepare_return_picking_default_values()
        # a hybrid delivery has the rental location as destination, but only its non-rental moves can be returned: return them from where they were delivered
        rental_loc = self.company_id.rental_loc_id
        if rental_loc and vals.get('location_id') == rental_loc.id:
            vals['location_id'] = self._get_delivered_location().id
        return vals

    def _get_delivered_location(self):
        self.ensure_one()
        returned_moves = self.move_ids.filtered(lambda move: not move.sale_line_id.is_rental and move.uom_id.compare(move.quantity, 0) > 0)
        delivered_locations = returned_moves.location_dest_id
        common_parent = delivered_locations[:1]
        while common_parent and not all(location._child_of(common_parent) for location in delivered_locations):
            common_parent = common_parent.location_id
        # a view location shouldn't be the source of a transfer
        if not common_parent or common_parent.usage == 'view':
            return self.picking_type_id.default_location_dest_id
        return common_parent

    def _compute_location_dest_id(self):
        super()._compute_location_dest_id()

        if not self.move_ids.sale_line_id._are_rental_pickings_enabled():
            return

        for picking in self:
            if picking.picking_type_id.code == 'outgoing' \
                and any(move.sale_line_id.is_rental for move in picking.move_ids):
                picking.location_dest_id = picking.company_id.rental_loc_id

    @api.depends('location_id')
    def _compute_show_lots_text(self):
        super()._compute_show_lots_text()
        for picking in self:
            # A serial leaving the Rental location already exists
            if picking.show_lots_text and picking.location_id == picking.company_id.rental_loc_id:
                picking.show_lots_text = False
