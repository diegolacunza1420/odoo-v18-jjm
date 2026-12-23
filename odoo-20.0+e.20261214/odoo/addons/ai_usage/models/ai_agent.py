# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class AiAgent(models.Model):
    _inherit = 'ai.agent'

    def _generate_single_response(self, message, extra_instructions=None, schema=None, **completion_options):
        # Attribute the requests of the response (e.g. RAG embedding) to this agent
        return super(AiAgent, self.with_context(ai_usage_agent_id=self.id))._generate_single_response(
            message, extra_instructions=extra_instructions, schema=schema, **completion_options,
        )
