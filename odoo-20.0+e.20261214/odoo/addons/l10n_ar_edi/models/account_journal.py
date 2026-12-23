# Part of Odoo. See LICENSE file for full copyright and licensing details.
import logging

from requests.exceptions import RequestException

from odoo import _, api, fields, models, modules
from odoo.exceptions import UserError
from odoo.tools.zeep.exceptions import Error as ZeepError

_logger = logging.getLogger(__name__)


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    l10n_ar_afip_ws = fields.Selection(selection='_get_l10n_ar_afip_ws', compute='_compute_l10n_ar_afip_ws',
                                       string='ARCA WS')

    def _get_l10n_ar_afip_ws(self):
        return [('wsfe', _('Domestic market -without detail- RG2485 (WSFEv1)')),
                ('wsfex', _('Export -with detail- RG2758 (WSFEXv1)')),
                ('wsbfe', _('Fiscal Bond -with detail- RG2557 (WSBFE)'))]

    def _get_l10n_ar_afip_pos_types_selection(self):
        """ Add more options to the selection field ARCA POS System, re order options by common use """
        res = super()._get_l10n_ar_afip_pos_types_selection()
        res.insert(0, ('RAW_MAW', _('Electronic Invoice - Web Service')))
        res.insert(3, ('BFEWS', _('Electronic Fiscal Bond - Web Service')))
        res.insert(5, ('FEEWS', _('Export Voucher - Web Service')))
        return res

    @api.depends('l10n_ar_afip_pos_system')
    def _compute_l10n_ar_afip_ws(self):
        """ Depending on ARCA POS System selected set the proper ARCA WS """
        type_mapping = {'RAW_MAW': 'wsfe', 'FEEWS': 'wsfex', 'BFEWS': 'wsbfe'}
        for rec in self:
            rec.l10n_ar_afip_ws = type_mapping.get(rec.l10n_ar_afip_pos_system, False)

    def l10n_ar_check_afip_pos_number(self):
        """ Return information about the ARCA POS numbers related to the given ARCA WS """
        self.ensure_one()
        connection = self.company_id._l10n_ar_get_connection(self.l10n_ar_afip_ws)
        client, auth = connection._get_client()
        if self.company_id._get_environment_type() == 'testing':
            raise UserError(_('"Check Available ARCA PoS" is not implemented in testing mode for webservice %s', self.l10n_ar_afip_ws))
        if self.l10n_ar_afip_ws == 'wsfe':
            response = client.service.FEParamGetPtosVenta(auth)
        elif self.l10n_ar_afip_ws == 'wsfex':
            response = client.service.FEXGetPARAM_PtoVenta(auth)
        else:
            raise UserError(_('"Check Available ARCA PoS" is not implemented for webservice %s', self.l10n_ar_afip_ws))
        raise UserError(response)

    def _l10n_ar_get_afip_last_invoice_number(self, document_type):
        """ Consult via webservice the number of the last invoice register
        :return: integer with the last number register in ARCA for the given document type in this journals ARCA POS
        """
        self.ensure_one()

        # do not access to ARCA web service in test mode
        # Note:
        # test mode is enabled only when self.registry.enter_test_mode(cr) is explicitely called.
        # this is the case for upgrade tests for example, but not for l10n_ar_edi tests.
        if modules.module.current_test or self.company_id._get_environment_type() == 'testing' and not self.company_id.sudo().l10n_ar_afip_ws_crt_id:
            return 0

        afip_ws = self.l10n_ar_afip_ws
        if afip_ws not in ('wsfe', 'wsfex', 'wsbfe'):
            return (self.env._('ARCA WS %s not implemented', afip_ws))

        client, auth = self.company_id._l10n_ar_get_connection(afip_ws)._get_client()
        try:
            last, errors = self._l10n_ar_get_arca_last_number(client, auth, document_type)
        except (RequestException, ZeepError) as error:
            raise UserError(self.env._(
                "We could not get the last number authorized in ARCA (%(error)s). Please try again later.",
                error=error,
            )) from error
        if errors:
            raise UserError(self.env._(
                'We receive this error trying to consult the last invoice number to ARCA:\n%s',
                ''.join('\n* Code %s: %s' % error for error in errors),
            ))
        return last

    def _l10n_ar_get_arca_last_number(self, client, auth, document_type):
        """ Get the last number authorized in ARCA for the given document type in the ARCA POS of this journal
        :return: (number, errors) with errors the list of (code, message) returned by ARCA
        """
        self.ensure_one()
        pos_number = self.l10n_ar_afip_pos_number
        # We need to call a different method for every webservice type
        if self.l10n_ar_afip_ws == 'wsfe':
            response = client.service.FECompUltimoAutorizado(auth, pos_number, document_type.code)
            return response.CbteNro or 0, self._l10n_ar_get_arca_errors(response)
        if self.l10n_ar_afip_ws == 'wsfex':
            response = client.service.FEXGetLast_CMP(Auth=dict(auth, Cbte_Tipo=document_type.code, Pto_venta=pos_number))
            last = response.FEXResult_LastCMP
        else:
            response = client.service.BFEGetLast_CMP(Auth=dict(auth, Tipo_cbte=document_type.code, Pto_venta=pos_number))
            last = response.BFEResult_LastCMP
        return (last and last.Cbte_nro) or 0, self._l10n_ar_get_arca_errors(response)

    def _l10n_ar_consult_arca_document(self, client, auth, document_type, number):
        """ Get the document of the given type and number authorized in ARCA in the ARCA POS of this journal
        :return: (document, errors) with errors the list of (code, message) returned by ARCA
        """
        self.ensure_one()
        pos_number = self.l10n_ar_afip_pos_number
        # We need to call a different method for every webservice type
        if self.l10n_ar_afip_ws == 'wsfe':
            response = client.service.FECompConsultar(auth, {'CbteTipo': document_type.code, 'CbteNro': number, 'PtoVta': pos_number})
            document = response.ResultGet
        elif self.l10n_ar_afip_ws == 'wsfex':
            response = client.service.FEXGetCMP(auth, {'Cbte_tipo': document_type.code, 'Punto_vta': pos_number, 'Cbte_nro': number})
            document = response.FEXResultGet
        else:
            response = client.service.BFEGetCMP(auth, {'Tipo_cbte': document_type.code, 'Punto_vta': pos_number, 'Cbte_nro': number})
            document = response.BFEResultGet
        return document, self._l10n_ar_get_arca_errors(response)

    def _l10n_ar_get_arca_errors(self, response):
        """ :return: the list of (code, message) of the errors in the given ARCA response """
        if self.l10n_ar_afip_ws == 'wsfe':
            return [(err.Code, err.Msg) for err in response.Errors.Err] if response.Errors else []
        err = response.FEXErr if self.l10n_ar_afip_ws == 'wsfex' else response.BFEErr
        return [(err.ErrCode, err.ErrMsg)] if err.ErrCode != 0 or err.ErrMsg != 'OK' else []
