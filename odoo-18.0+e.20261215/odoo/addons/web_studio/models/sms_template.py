from odoo import models


class SmsTemplate(models.Model):
    _name = 'sms.template'
    _description = 'SMS Templates'
    _inherit = ['studio.mixin', 'sms.template']
