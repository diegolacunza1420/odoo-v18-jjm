from odoo import models


class PricerProductTemplate(models.Model):
    _inherit = 'product.template'

    def write(self, vals):
        """
        Called whenever we update a product template price and click "save"
        We need to update all the products variants
        """
        result = super().write(vals)
        if 'list_price' in vals or 'standard_price' in vals:
            for record in self:
                for product in record.product_variant_ids:
                    product.pricer_product_to_create_or_update = True
                    if product.pricer_sale_pricelist_id:
                        computed_price = product.pricer_sale_pricelist_id._get_product_price(product, quantity=1.0)
                        if product.on_sale_price != computed_price:
                            product.on_sale_price = computed_price

        return result
