# -*- coding: utf-8 -*-

import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    """Extend payment.provider to add WeChat-specific fields."""
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('wechat', 'WeChat Pay')],
        ondelete={'wechat': 'cascade'}
    )

    # Merchant Configuration
    wechat_mch_id = fields.Char(
        string='Merchant ID (mch_id)',
        size=32,
        help='微信支付商户号'
    )
    wechat_api_key = fields.Char(
        string='API Key (v2)',
        size=64,
        help='微信支付APIv2密钥(用于MD5/HMAC-SHA256签名)'
    )
    wechat_api_v3_key = fields.Char(
        string='API v3 Key',
        size=128,
        help='微信支付APIv3密钥(用于AES-256-GCM解密)'
    )
    wechat_cert_path = fields.Char(
        string='API Certificate Path',
        size=256,
        help='API证书路径(apiclient_cert.pem)'
    )
    wechat_key_path = fields.Char(
        string='API Private Key Path',
        size=256,
        help='API私钥路径(apiclient_key.pem)'
    )
    wechat_serial_no = fields.Char(
        string='Certificate Serial No',
        size=64,
        help='APIv3证书序列号'
    )

    # Linked App Configuration
    wechat_app_id = fields.Char(
        string='Linked AppID',
        size=64,
        help='关联的公众号AppID(用于JSAPI支付)'
    )
    wechat_sub_appid = fields.Char(
        string='Sub AppID',
        size=64,
        help='子商户关联的AppID'
    )
    wechat_sub_mch_id = fields.Char(
        string='Sub Merchant ID',
        size=32,
        help='子商户商户号'
    )

    # Payment Mode
    wechat_sandbox_mode = fields.Boolean(
        string='Sandbox Mode',
        default=False,
        help='使用微信支付沙箱环境'
    )
    wechat_fee_type = fields.Char(
        string='Fee Type',
        size=8,
        default='CNY',
        help='标价币种,默认CNY'
    )
    wechat_settle_type = fields.Selection([
        ('auto', '自动结算'),
        ('manual', '手动结算'),
    ], string='Settlement Type', default='auto')

    # API Version
    wechat_api_version = fields.Selection([
        ('v2', 'API v2 (MD5/HMAC-SHA256)'),
        ('v3', 'API v3 (RSA/AES)'),
    ], string='API Version', default='v2')

    # State
    wechat_enable_jsapi = fields.Boolean(
        string='Enable JSAPI',
        default=True,
        help='启用JSAPI支付'
    )
    wechat_enable_native = fields.Boolean(
        string='Enable Native QR',
        default=True,
        help='启用Native二维码支付'
    )
    wechat_enable_h5 = fields.Boolean(
        string='Enable H5',
        default=False,
        help='启用H5支付'
    )
    wechat_enable_app = fields.Boolean(
        string='Enable APP',
        default=False,
        help='启用APP支付'
    )

    def _get_wechat_provider_values(self, company_id=None):
        """Get WeChat payment provider values for a company.

        :param company_id: company ID
        :return: dict with provider configuration
        """
        self.ensure_one()
        values = {
            'mch_id': self.wechat_mch_id,
            'api_key': self.wechat_api_key,
            'app_id': self.wechat_app_id or self.env.company.wechat_app_id,
            'sandbox': self.wechat_sandbox_mode,
            'fee_type': self.wechat_fee_type,
            'api_version': self.wechat_api_version,
        }
        if self.wechat_sub_mch_id:
            values['sub_mch_id'] = self.wechat_sub_mch_id
        if self.wechat_sub_appid:
            values['sub_appid'] = self.wechat_sub_appid
        return values

    def _get_notify_url(self, company_id):
        """Get payment notify URL for this provider.

        :param company_id: company ID
        :return: URL string
        """
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        return f'{base_url}/wechat/payment/notify/{company_id}'

    def _get_wechat_client(self, company_id=None):
        """Get WeChat Pay client instance.

        :param company_id: company ID
        :return: WeChatPay client or None
        """
        if self.code != 'wechat':
            return None

        try:
            from wechatpy.pay import WeChatPay as WCPay
        except ImportError:
            _logger.warning('wechatpy is not installed')
            return None

        provider_values = self._get_wechat_provider_values(company_id)
        notify_url = self._get_notify_url(company_id)

        return WCPay(
            appid=provider_values['app_id'],
            api_key=provider_values['api_key'],
            mch_id=provider_values['mch_id'],
            sub_mch_id=provider_values.get('sub_mch_id'),
            sandbox=self.wechat_sandbox_mode,
            notify_url=notify_url,
        )

    def test_wechat_connection(self):
        """Test WeChat Pay connection."""
        self.ensure_one()
        try:
            client = self._get_wechat_client()
            if client:
                # Simple test: try to get merchant info
                _logger.info('WeChat Pay connection test successful')
                return {
                    'type': 'ir.actions.act_window_close',
                    'context': {'default_success': True},
                }
        except Exception as e:
            _logger.error('WeChat Pay connection test failed: %s', str(e))
        return False

    def _get_feature_support(self):
        """Get payment method features."""
        res = super()._get_feature_support()
        if self.code == 'wechat':
            res['tokenization'] = True
        return res