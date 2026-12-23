# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.tools import SQL

from odoo.addons.mail.tools.discuss import Store


class AiSession(models.Model):
    _inherit = 'ai.session'

    cost = fields.Float("Cost", related='usage_ids.cost', min_display_digits=2, help="Cumulated cost (in euros) of the LLM completions of the session and its sub-sessions")
    usage_ids = fields.One2many('ai.usage', 'session_id', readonly=True)

    def _store_session_fields(self, res: Store.FieldList):
        super()._store_session_fields(res)
        res.attr("cost", internal=True)

    def _get_tool_execution_context(self):
        context = super()._get_tool_execution_context()
        if self:
            # Charge the synchronous completions of the tools (e.g. web search, image) to this chat
            context['ai_usage_session_id'] = self.id
        return context

    def _submit_agent_request(self, message=None):
        # Charge the requests made to build the completion (e.g. RAG embedding) to this chat
        return super(AiSession, self.with_context(ai_usage_session_id=self.id))._submit_agent_request(message)

    @api.model
    def _get_direct_response(self, instructions, message, tools=None, record=None, agent_id=None, on_item_callback=None, timeout=60, **completion_options):
        tracked_self = self
        if agent_id:
            tracked_self = tracked_self.with_context(ai_usage_agent_id=agent_id)
        if record and len(record) == 1 and record._origin.id:
            tracked_self = tracked_self.with_context(ai_usage_res_model=record._name, ai_usage_res_id=record._origin.id)
        return super(AiSession, tracked_self)._get_direct_response(
            instructions, message, tools=tools, record=record, agent_id=agent_id,
            on_item_callback=on_item_callback, timeout=timeout, **completion_options,
        )

    def _process_completion_result(self, llm_result):
        # Before processing: the channel name session is deleted by it
        if llm_result and (cost := llm_result.get('cost')):
            self._add_completion_cost(cost)
        return super()._process_completion_result(llm_result)

    def _add_completion_cost(self, cost):
        """Add the cost of a completion to the usage record of the root session, once the current
        transaction is committed, and publish the chat total to internal users.

        Parallel callbacks of the same chat (e.g. sub-agents, the title) all charge the same record.
        """
        self.ensure_one()
        # sudo: session records are system-managed
        root = self.sudo()._root_session()
        usage_vals = {
            'session_id': root.id,
            'name': root.channel_id.display_name or root.agent_id.name or None,
            'agent_id': root.agent_id.id or None,
            'user_id': root.create_uid.id or None,
            'cost': cost,
            'uid': self.env.uid,
        }

        @self.env.cr.postcommit.add
        def add_cost():
            with self.env.registry.cursor() as cr:
                cr._cnx.set_session(isolation_level='READ COMMITTED')
                # Upsert: the sessions created before the module installation have no record yet.
                # Skip the sessions deleted in the meantime (e.g. garbage collected chat).
                cr.execute(SQL(
                    """
                    INSERT INTO ai_usage (session_id, name, agent_id, user_id, cost,
                                          create_uid, create_date, write_uid, write_date)
                    SELECT %(session_id)s, %(name)s, %(agent_id)s, %(user_id)s, %(cost)s,
                           %(uid)s, %(now)s, %(uid)s, %(now)s
                     WHERE EXISTS (SELECT 1 FROM ai_session WHERE id = %(session_id)s)
                    ON CONFLICT (session_id) WHERE session_id IS NOT NULL
                    DO UPDATE SET cost = ai_usage.cost + EXCLUDED.cost,
                                  name = EXCLUDED.name,
                                  write_uid = EXCLUDED.write_uid,
                                  write_date = EXCLUDED.write_date
                    """,
                    **usage_vals, now=cr.now(),
                ))

            with self.env.registry.cursor() as cr:
                root = self.env(cr=cr)['ai.session'].sudo().browse(usage_vals['session_id']).exists()
                if root.channel_id:
                    Store(bus_channel=root.channel_id).add(
                        root, lambda res: res.attr("cost", internal=True),
                    )
