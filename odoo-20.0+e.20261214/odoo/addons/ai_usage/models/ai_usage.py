# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.mail.tools.discuss import Store


class AIUsage(models.Model):
    """Cost (in euros) of the AI features.

    A root AI session has a single record, cumulating the cost of its chat. AI chats are garbage
    collected (see ``discuss.channel._remove_ai_chat_channels``), taking their sessions with them:
    this record outlives the session so that the cost is kept.
    Any other IAP request (AI fields, embeddings, transcription, ...) has its own record.
    """
    _name = 'ai.usage'
    _description = "AI Usage"
    _order = 'write_date desc, id desc'

    name = fields.Char("Description", readonly=True, help="Name of the chat, or usage sent to IAP for the requests outside of a chat")
    session_id = fields.Many2one('ai.session', ondelete='set null', index='btree_not_null', readonly=True)
    agent_id = fields.Many2one('ai.agent', "Agent", ondelete='set null', readonly=True)
    user_id = fields.Many2one('res.users', "User", ondelete='set null', readonly=True)
    # Cost isn't a monetary field: rounding the costs to the cent would lose the cheap requests (e.g.
    # embeddings). The `ai_cost` widget shows them in euros.
    cost = fields.Float("Cost", readonly=True)
    has_session = fields.Boolean("Chat Available", compute='_compute_has_session')
    res_model = fields.Char("Related Model", readonly=True)
    res_id = fields.Many2oneReference("Related Record", model_field='res_model', readonly=True)

    _session_unique = models.UniqueIndex(
        "(session_id) WHERE session_id IS NOT NULL", "A session can only have one usage record.",
    )

    @api.depends('session_id.channel_id')
    def _compute_has_session(self):
        for usage in self:
            usage.has_session = bool(usage.session_id.channel_id)

    def action_open_chat(self):
        self.ensure_one()
        if not self.session_id.channel_id:
            return False
        # Not using `open_chat_window_action`: overrides may add the admin as member, but the chat
        # must be opened read-only.
        return Store().add(
            self.session_id.channel_id, "_store_open_chat_window_fields",
        ).get_client_action()

    def action_open_record(self):
        self.ensure_one()
        record = self.res_model in self.env and self.env[self.res_model].browse(self.res_id).exists()
        if not record:
            raise UserError(self.env._("The related record no longer exists."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_open(self):
        self.ensure_one()
        return self.action_open_chat() or (self.res_id and self.action_open_record()) or False
