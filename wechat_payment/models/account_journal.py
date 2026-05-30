# -*- coding: utf-8 -*-

import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class AccountJournal(models.Model):
    """Extend account.journal to link payment journal to WeChat Pay provider."""
    _inherit = 'account.journal'

    wechat_payment_provider_id = fields.Many2one(
        'payment.provider',
        string='WeChat Payment Provider',
        domain=[('code', '=', 'wechat')],
        help='关联的微信支付服务商'
    )

    def _check_wechat_payment_provider(self):
        """Check if journal has WeChat payment provider configured."""
        return bool(self.wechat_payment_provider_id)

    def _get_wechat_payment_provider(self):
        """Get WeChat payment provider for this journal."""
        self.ensure_one()
        return self.wechat_payment_provider_id

    @api.onchange('wechat_payment_provider_id')
    def _onchange_wechat_payment_provider(self):
        """Update journal name when linked provider changes."""
        if self.wechat_payment_provider_id:
            self.name = f'{self.name} (微信支付)'