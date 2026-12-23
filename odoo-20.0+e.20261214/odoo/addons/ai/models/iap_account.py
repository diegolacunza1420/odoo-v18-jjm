# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models


class IapAccount(models.Model):
    _inherit = 'iap.account'

    @api.model
    def _add_odoo_ai_cost(self, route, cost, usage=None):
        """Hook called with the credits charged by a synchronous Odoo AI request.

        :param usage: the request's ``usage`` parameter, if any (not always a string)
        """
