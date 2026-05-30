# -*- coding: utf-8 -*-

import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class PaymentToken(models.Model):
    """Extend payment.token to add WeChat-specific fields for recurring payments."""
    _inherit = 'payment.token'

    wechat_openid = fields.Char(
        string='WeChat OpenID',
        size=64,
        index=True,
        help='微信用户OpenID(用于JSAPI支付)'
    )
    wechat_bank_type = fields.Char(
        string='Bank Type',
        size=32,
        help='银行类型'
    )
    wechat_card_type = fields.Char(
        string='Card Type',
        size=32,
        help='卡类型'
    )
    wechat_last_use = fields.Datetime(
        string='Last Used',
        help='最后使用时间'
    )

    def _wechat_create_token(self, partner_id, openid, provider_id, **kwargs):
        """Create payment token from WeChat openid.

        :param partner_id: partner ID
        :param openid: WeChat openid
        :param provider_id: payment provider ID
        :param kwargs: additional token data
        :return: new token record
        """
        vals = {
            'partner_id': partner_id,
            'provider_id': provider_id,
            'wechat_openid': openid,
            'wechat_bank_type': kwargs.get('bank_type'),
            'wechat_card_type': kwargs.get('card_type'),
            'last_use': fields.Datetime.now(),
        }

        # Check if token already exists
        existing = self.search([
            ('partner_id', '=', partner_id),
            ('provider_id', '=', provider_id),
            ('wechat_openid', '=', openid),
        ], limit=1)

        if existing:
            existing.write({
                'wechat_last_use': fields.Datetime.now(),
            })
            return existing

        return self.create(vals)

    def _get_wechat_jsapi_token(self):
        """Get token suitable for WeChat JSAPI payment.

        :return: dict with openid and provider info
        """
        self.ensure_one()
        return {
            'openid': self.wechat_openid,
            'provider_id': self.provider_id.id,
        }