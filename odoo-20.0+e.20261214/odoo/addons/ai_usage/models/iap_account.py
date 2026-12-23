# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models

# Usage of the IAP requests without a usage parameter, as described in their IAP transaction
IAP_ROUTE_USAGES = {
    '1/get_embeddings': 'embeddings',
    '1/get_transcription': 'transcription',
    '1/report_realtime_session_usage': 'realtime_transcription',
}
USAGE_NAMES = {
    'ai_field': 'AI field update',
    'esg_metrics': 'ESG metric computation',
    'ai_action': 'AI server action',
}


class IapAccount(models.Model):
    _inherit = 'iap.account'

    ai_usage_count = fields.Integer(compute='_compute_ai_usage_count', groups='base.group_system')

    def _compute_ai_usage_count(self):
        ai_accounts = self.filtered(lambda account: account.service_name == 'odoo_ai')
        (self - ai_accounts).ai_usage_count = 0
        if ai_accounts:
            ai_accounts.ai_usage_count = self.env['ai.usage'].search_count([])

    @api.model
    def _add_odoo_ai_cost(self, route, cost, usage=None):
        super()._add_odoo_ai_cost(route, cost, usage=usage)
        # sudo: session records are system-managed
        session = self.env['ai.session'].sudo().browse(self.env.context.get('ai_usage_session_id')).exists()
        if session:
            session._add_completion_cost(cost)
            return
        agent = self.env['ai.agent'].sudo().browse(self.env.context.get('ai_usage_agent_id')).exists()
        if not isinstance(usage, str):
            # e.g. the token counts reported for a realtime transcription session
            usage = None
        if not usage or usage.startswith('agent:'):
            # Generic request (e.g. "agent:ai.ai_default_agent", RAG embedding): name it after its agent
            usage = agent.name or IAP_ROUTE_USAGES.get(route) or usage
        # The feature making the request (e.g. a composer) is more meaningful than its (shared) agent
        name = self.env.context.get('ai_usage_name') or USAGE_NAMES.get(usage, usage) or route
        # The record the request was made for (e.g. the record of an AI field), if any
        res_model = self.env.context.get('ai_usage_res_model')
        res_id = self.env.context.get('ai_usage_res_id')
        if not (res_model in self.env and res_id and isinstance(res_id, int)):
            res_model = res_id = False
        self.env['ai.usage'].sudo().create({
            'name': "Other: " + name,
            'agent_id': agent.id,
            'user_id': self.env.uid,
            'cost': cost,
            'res_model': res_model,
            'res_id': res_id,
        })
