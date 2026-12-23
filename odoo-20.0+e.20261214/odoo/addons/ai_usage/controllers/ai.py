# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import http
from odoo.http import request

from odoo.addons.ai.controllers.ai import AIController


class AIUsageController(AIController):
    # Name the usage after the composer: its agent (e.g. the default one) is shared by many features.
    # The parameters are forwarded as is: other overrides of these routes may add their own.

    @http.route()
    def get_direct_response(self, prompt, interface_key=None, record_model=None, **kwargs):
        composer = self.env["ai.composer"]._get_composer_from_key_and_model(interface_key, record_model)
        request.update_context(ai_usage_name=composer.name)
        return super().get_direct_response(prompt, interface_key=interface_key, record_model=record_model, **kwargs)

    @http.route()
    def get_transcription_summary(self, composer_id, *args, **kwargs):
        request.update_context(ai_usage_name=self.env['ai.composer'].browse(composer_id).exists().name)
        return super().get_transcription_summary(composer_id, *args, **kwargs)
