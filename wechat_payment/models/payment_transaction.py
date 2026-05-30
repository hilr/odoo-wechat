# -*- coding: utf-8 -*-

import logging
from datetime import datetime

from odoo import fields, models

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Extend payment.transaction to add WeChat-specific fields."""
    _inherit = 'payment.transaction'

    # WeChat-specific fields
    wechat_transaction_id = fields.Char(
        string='WeChat Transaction ID',
        size=64,
        index=True,
        help='微信支付订单号'
    )
    wechat_trade_type = fields.Selection([
        ('NATIVE', 'Native扫码支付'),
        ('JSAPI', 'JSAPI公众号支付'),
        ('H5', 'H5支付'),
        ('APP', 'APP支付'),
        ('MICROPAY', '付款码支付'),
    ], string='Trade Type', index=True)
    wechat_bank_type = fields.Char(
        string='Bank Type',
        size=32,
        help='银行类型'
    )
    wechat_attach = fields.Char(
        string='Attach Data',
        size=128,
        help='附加数据(自定义参数)'
    )
    wechat_out_trade_no = fields.Char(
        string='Out Trade No',
        size=64,
        index=True,
        help='商户订单号(对应Odoo的reference)'
    )
    wechat_total_fee = fields.Integer(
        string='Total Fee (fen)',
        help='总金额(单位:分)'
    )
    wechat_cash_fee = fields.Integer(
        string='Cash Fee (fen)',
        help='现金支付金额(单位:分)'
    )
    wechat_coupon_count = fields.Integer(
        string='Coupon Count',
        default=0,
        help='优惠券数量'
    )
    wechat_coupon_fee = fields.Integer(
        string='Coupon Fee (fen)',
        help='优惠券金额(单位:分)'
    )
    wechat_fee_type = fields.Char(
        string='Fee Type',
        size=8,
        default='CNY'
    )
    wechat_rate = fields.Float(
        string='Exchange Rate',
        default=1.0,
        help='汇率(外币时使用)'
    )
    wechat_trade_state = fields.Selection([
        ('TRADE_WAIT', '等待支付'),
        ('BUYER_PAYING', '用户支付中'),
        ('TRADE_PENDING', '支付处理中'),
        ('TRADE_SUCCESS', '支付成功'),
        ('REFUND', '部分退款'),
        ('REFUND_CLOSE', '退款关闭'),
        ('CLOSED', '交易关闭'),
    ], string='Trade State', index=True)
    wechat_raw_response = fields.Text(
        string='Raw Response',
        help='微信支付原始响应'
    )
    wechat_is_sandbox = fields.Boolean(
        string='Sandbox Transaction',
        default=False,
        help='是否为沙箱环境交易'
    )
    wechat_is_subscribe = fields.Char(
        string='Is Subscribe',
        size=1,
        help='用户是否关注公众号(Y/N)'
    )
    wechat_time_end = fields.Char(
        string='Payment Time',
        size=14,
        help='支付完成时间(yyyyMMddHHmmss)'
    )
    wechat_mweb_url = fields.Char(
        string='H5 Payment URL',
        size=512,
        help='H5支付跳转URL'
    )

    # Computed field for display (分->元)
    amount_wechat = fields.Monetary(
        string='WeChat Amount',
        compute='_compute_amount_wechat',
        store=True,
        currency_field='currency_id',
    )

    @api.depends('wechat_total_fee')
    def _compute_amount_wechat(self):
        """Compute amount from fen to yuan."""
        for rec in self:
            rec.amount_wechat = rec.wechat_total_fee / 100.0 if rec.wechat_total_fee else 0.0

    def _get_amount_for_wechat(self):
        """Convert wechat amount (in fen) to Odoo amount.

        :return: float amount in company's currency
        """
        self.ensure_one()
        if self.wechat_total_fee:
            return self.wechat_total_fee / 100.0
        return self.amount

    def _create_from_wechat(self, data):
        """Create payment transaction from WeChat notification data.

        :param data: dict with WeChat notification fields
        :return: new transaction record
        """
        vals = {
            'provider_id': self.env.ref('wechat_payment.payment_provider_wechat').id,
            'reference': data.get('out_trade_no', ''),
            'amount': int(data.get('total_fee', 0)) / 100.0,
            'currency_id': self.env.company.currency_id.id,
            'partner_id': self._find_partner_from_wechat(data),
            'state': 'pending',
            # WeChat fields
            'wechat_transaction_id': data.get('transaction_id'),
            'wechat_trade_type': data.get('trade_type'),
            'wechat_bank_type': data.get('bank_type'),
            'wechat_attach': data.get('attach'),
            'wechat_out_trade_no': data.get('out_trade_no'),
            'wechat_total_fee': data.get('total_fee'),
            'wechat_cash_fee': data.get('cash_fee'),
            'wechat_coupon_count': data.get('coupon_count', 0),
            'wechat_coupon_fee': data.get('coupon_fee'),
            'wechat_fee_type': data.get('fee_type', 'CNY'),
            'wechat_trade_state': data.get('trade_state', 'TRADE_WAIT'),
            'wechat_raw_response': str(data),
        }
        return self.create(vals)

    def _find_partner_from_wechat(self, data):
        """Find partner by WeChat openid.

        :param data: dict with WeChat notification data
        :return: partner_id or False
        """
        # This would be implemented in subclass with wechat.user.mixin
        return False

    def _process_wechat_notification(self, data):
        """Process WeChat payment notification.

        :param data: dict with WeChat notification data
        """
        self.ensure_one()
        self.write({
            'wechat_raw_response': str(data),
        })

        trade_state = data.get('trade_state', data.get('result_code'))

        if trade_state == 'SUCCESS':
            self._set_done()
        elif trade_state == 'TRADE_WAIT':
            self.write({'state': 'pending'})
        elif trade_state in ('PAYING', 'BUYER_PAYING'):
            self.write({'state': 'pending'})
        elif trade_state == 'REFUND':
            self._set_refunded()
        elif trade_state in ('CLOSED', 'PAY_FAILED'):
            self._cancel()
        else:
            _logger.warning('Unknown WeChat trade state: %s', trade_state)

    def _handle_wechat_state_pending(self):
        """Handle transaction in pending state."""
        pass

    def _handle_wechat_state_done(self):
        """Handle transaction in done state."""
        self._capture()

    def _handle_wechat_state_cancel(self):
        """Handle transaction cancellation."""
        self._cancel()

    def _handle_wechat_state_refund(self):
        """Handle refund notification."""
        self._set_refunded()

    def _init_wechat_payment(self, provider_id, company_id, tx_type='JSAPI', **kwargs):
        """Initialize WeChat payment.

        :param provider_id: payment.provider record
        :param company_id: company ID
        :param tx_type: trade type (JSAPI/NATIVE/H5/APP)
        :return: dict with payment parameters
        """
        self.ensure_one()

        provider = self.env['payment.provider'].browse(provider_id)

        try:
            from wechatpy.pay import WeChatPay as WCPay
            from wechatpy.exceptions import WeChatPayException
        except ImportError:
            _logger.error('wechatpy not installed')
            return None

        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        notify_url = f'{base_url}/wechat/payment/notify/{company_id}'

        # Build client
        client_kwargs = {
            'appid': provider.wechat_app_id,
            'api_key': provider.wechat_api_key,
            'mch_id': provider.wechat_mch_id,
            'sandbox': provider.wechat_sandbox_mode,
            'notify_url': notify_url,
        }
        if provider.wechat_sub_mch_id:
            client_kwargs['sub_mch_id'] = provider.wechat_sub_mch_id

        try:
            client = WCPay(**client_kwargs)

            # Prepare payment data based on trade type
            description = f'Odoo Order {self.reference}'
            total_fee = int(self.amount * 100)  # Convert to fen

            if tx_type == 'NATIVE':
                # Native QR code payment
                result = client.unified_order(
                    body=description[:64],
                    out_trade_no=self.reference,
                    total_fee=total_fee,
                    trade_type='NATIVE',
                    fee_type=provider.wechat_fee_type or 'CNY',
                )
                return {
                    'code_url': result.get('code_url'),
                    'return_code': result.get('return_code'),
                    'return_msg': result.get('return_msg'),
                }

            elif tx_type == 'JSAPI':
                # JSAPI payment (requires openid)
                openid = kwargs.get('openid')
                if not openid:
                    # Try to get from partner
                    if self.partner_id:
                        openid = self.partner_id.wechat_openid

                result = client.unified_order(
                    body=description[:64],
                    out_trade_no=self.reference,
                    total_fee=total_fee,
                    trade_type='JSAPI',
                    fee_type=provider.wechat_fee_type or 'CNY',
                    openid=openid,
                )
                return {
                    'prepay_id': result.get('prepay_id'),
                    'return_code': result.get('return_code'),
                }

            elif tx_type == 'H5':
                # H5 payment
                scene_info = kwargs.get('scene_info', {})
                result = client.unified_order(
                    body=description[:64],
                    out_trade_no=self.reference,
                    total_fee=total_fee,
                    trade_type='H5',
                    fee_type=provider.wechat_fee_type or 'CNY',
                    scene_info=scene_info,
                )
                return {
                    'mweb_url': result.get('mweb_url'),
                    'return_code': result.get('return_code'),
                }

            elif tx_type == 'APP':
                # APP payment
                result = client.unified_order(
                    body=description[:64],
                    out_trade_no=self.reference,
                    total_fee=total_fee,
                    trade_type='APP',
                    fee_type=provider.wechat_fee_type or 'CNY',
                )
                return {
                    'prepay_id': result.get('prepay_id'),
                    'return_code': result.get('return_code'),
                }

        except Exception as e:
            _logger.error('WeChat payment init failed: %s', str(e))
            return None

    def _generate_qr_code_image(self, code_url):
        """Generate QR code image from code_url.

        :param code_url: WeChat native pay code_url
        :return: base64 encoded PNG image
        """
        try:
            import qrcode
            import io
            import base64

            qr = qrcode.QRCode(version=1, box_size=10, border=4)
            qr.add_data(code_url)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")

            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            buffer.seek(0)

            return base64.b64encode(buffer.getvalue()).decode()

        except ImportError:
            _logger.error('qrcode library not installed. Install with: pip install qrcode')
            return None
        except Exception as e:
            _logger.error('QR code generation failed: %s', str(e))
            return None

    def _get_jsapi_params(self, prepay_id, provider_id):
        """Get JSAPI payment parameters for WeChat browser.

        :param prepay_id: prepay_id from unified order
        :param provider_id: payment provider ID
        :return: dict with JS parameters
        """
        provider = self.env['payment.provider'].browse(provider_id)

        try:
            from wechatpy.pay import WeChatPay as WCPay
        except ImportError:
            return None

        client_kwargs = {
            'appid': provider.wechat_app_id,
            'api_key': provider.wechat_api_key,
            'mch_id': provider.wechat_mch_id,
            'sandbox': provider.wechat_sandbox_mode,
        }
        if provider.wechat_sub_mch_id:
            client_kwargs['sub_mch_id'] = provider.wechat_sub_mch_id

        client = WCPay(**client_kwargs)

        # Build JSAPI params
        timestamp = str(int(datetime.now().timestamp()))
        nonce_str = provider._generate_nonce_string(32)

        jsapi = client.jsapi
        params = jsapi.get_jsapi_params(prepay_id, timestamp, nonce_str, 'Sign=WXPay')

        return params

    def _generate_nonce_string(self, length=32):
        """Generate random nonce string.

        :param length: length of nonce string
        :return: str nonce string
        """
        import random
        import string
        chars = string.ascii_letters + string.digits
        return ''.join(random.choice(chars) for _ in range(length))