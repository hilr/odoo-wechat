# -*- coding: utf-8 -*-

import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WechatPaymentController(http.Controller):
    """Main payment processing controller."""

    def _get_provider(self, company_id=None):
        """Get WeChat payment provider.

        :param company_id: optional company ID
        :return: payment.provider record or None
        """
        domain = [('code', '=', 'wechat')]
        if company_id:
            domain.append(('company_id', '=', company_id))
        return request.env['payment.provider'].sudo().search(domain, limit=1)

    @http.route('/wechat/payment/JSAPI/get_params', type='json', auth='public', csrf=False)
    def get_jsapi_params(self, transaction_id, **kwargs):
        """Get JSAPI payment parameters for WeChat browser.

        :param transaction_id: payment.transaction ID
        :return: dict with JS parameters
        """
        try:
            Transaction = request.env['payment.transaction'].sudo().browse(transaction_id)

            if not Transaction.exists():
                return {'error': 'Transaction not found'}

            provider = self._get_provider(Transaction.company_id.id)
            if not provider:
                return {'error': 'Provider not found'}

            # Get prepay_id from transaction
            prepay_id = kwargs.get('prepay_id')
            if not prepay_id:
                # Try to create new payment
                result = Transaction._init_wechat_payment(
                    provider.id,
                    Transaction.company_id.id,
                    'JSAPI',
                    openid=kwargs.get('openid'),
                )
                if result and result.get('prepay_id'):
                    prepay_id = result['prepay_id']

            if not prepay_id:
                return {'error': 'Failed to get prepay_id'}

            # Build JSAPI parameters
            params = Transaction._get_jsapi_params(prepay_id, provider.id)

            if params:
                return {
                    'appId': params.get('appId'),
                    'timeStamp': params.get('timeStamp'),
                    'nonceStr': params.get('nonceStr'),
                    'package': params.get('package'),
                    'signType': params.get('signType', 'RSA'),
                    'paySign': params.get('paySign'),
                }
            else:
                return {'error': 'Failed to build JS parameters'}

        except Exception as e:
            _logger.error('JSAPI params error: %s', str(e))
            return {'error': str(e)}

    @http.route('/wechat/payment/QR/generate', type='json', auth='public', csrf=False)
    def generate_qr_code(self, transaction_id, **kwargs):
        """Generate QR code for native payment.

        :param transaction_id: payment.transaction ID
        :return: dict with base64 QR image
        """
        try:
            Transaction = request.env['payment.transaction'].sudo().browse(transaction_id)

            if not Transaction.exists():
                return {'error': 'Transaction not found'}

            # Get or create code_url
            code_url = kwargs.get('code_url')
            if not code_url:
                provider = self._get_provider(Transaction.company_id.id)
                if not provider:
                    return {'error': 'Provider not found'}

                result = Transaction._init_wechat_payment(
                    provider.id,
                    Transaction.company_id.id,
                    'NATIVE',
                )
                if result and result.get('code_url'):
                    code_url = result['code_url']

            if not code_url:
                return {'error': 'Failed to get code_url'}

            # Generate QR image
            qr_image = Transaction._generate_qr_code_image(code_url)

            if qr_image:
                return {
                    'qr_image': f'data:image/png;base64,{qr_image}',
                    'code_url': code_url,
                }
            else:
                return {'error': 'Failed to generate QR code'}

        except Exception as e:
            _logger.error('QR code generation error: %s', str(e))
            return {'error': str(e)}

    @http.route('/wechat/payment/cancel/<string:reference>', type='http', auth='public', csrf=False)
    def cancel_payment(self, reference, **kwargs):
        """Cancel pending payment.

        :param reference: transaction reference
        """
        try:
            Transaction = request.env['payment.transaction'].sudo()
            transaction = Transaction.search([('reference', '=', reference)], limit=1)

            if transaction and transaction.state == 'pending':
                transaction.write({'state': 'cancel'})
                _logger.info('Payment cancelled: %s', reference)

        except Exception as e:
            _logger.error('Payment cancel error: %s', str(e))

        return request.redirect('/shop')

    @http.route('/wechat/payment/test/<int:company_id>', type='http', auth='public', csrf=False)
    def test_payment(self, company_id, **kwargs):
        """Test endpoint to verify WeChat Pay connectivity."""
        try:
            provider = self._get_provider(company_id)

            if not provider:
                return request.make_json_response({
                    'success': False,
                    'error': 'Provider not found',
                })

            # Simple test - try to initialize client
            try:
                from wechatpy.pay import WeChatPay
                client = WeChatPay(
                    appid=provider.wechat_app_id,
                    api_key=provider.wechat_api_key,
                    mch_id=provider.wechat_mch_id,
                    sandbox=provider.wechat_sandbox_mode,
                )
                return request.make_json_response({
                    'success': True,
                    'message': 'Connection successful',
                })
            except Exception as e:
                return request.make_json_response({
                    'success': False,
                    'error': str(e),
                })

        except Exception as e:
            return request.make_json_response({
                'success': False,
                'error': str(e),
            })