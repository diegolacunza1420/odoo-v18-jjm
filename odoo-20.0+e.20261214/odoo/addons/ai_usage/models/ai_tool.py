# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models


class AITool(models.AbstractModel):
    _inherit = 'ai.tool'

    @api.model
    def _generate_image_attachments(self, *args, **kwargs):
        # Outside of a chat (e.g. website builder), the completion has no other usage to describe it
        tracked_self = self
        if not self.env.context.get('ai_usage_name'):
            tracked_self = self.with_context(ai_usage_name=self.env._("Image Generation"))
        return super(AITool, tracked_self)._generate_image_attachments(*args, **kwargs)
