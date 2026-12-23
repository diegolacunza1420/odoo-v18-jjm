# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTemplates(TransactionCase):

    def test_one_time_sale_template_compiles_without_warning(self):
        """`t-key` is an OWL directive: the server-side QWeb has no such directive and logs
        "Unknown directives or unused attributes" each time the template is compiled."""
        # compiled templates are cached and the warning is only logged on compilation
        self.env.transaction.invalidate_ormcache()

        with self.assertNoLogs('odoo.addons.base.models.ir_qweb', level='WARNING'):
            self.env['ir.qweb']._compile('website_sale_subscription.subscription_one_time_sale')
