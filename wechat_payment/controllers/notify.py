# -*- coding: utf-8 -*-

import logging
import hashlib
import hmac
import time
from datetime import datetime

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

try:
    from wechatpy.pay import WeChatPay
    from wechatpy.exceptions import WeChatPayException
except ImportError:
    WeChatPay = None
    WeChatPayException = None


class WechatPaymentNotifyController(http.Controller):
    """Handle WeChat Pay notification callbacks."""

    def _get_provider(self, company_id):
        """Get WeChat payment provider for company.

        :param company_id: company ID
        :return: payment.provider record or None
        """
        return request.env['payment.provider'].sudo().search([
            ('code', '=', 'wechat'),
            ('company_id', '=', company_id),
        ], limit=1)

    def _verify_signature_v2(self, provider, data):
        """Verify WeChat Pay v2 notification signature.

        WeChat Pay v2 uses MD5 or HMAC-SHA256 signatures.

        :param provider: payment.provider record
        :param data: dict with notification data
        :return: bool
        """
        if not provider.wechat_api_key:
            return False

        # Build sign string
        sign_keys = ['appid', 'mch_id', 'nonce_str', 'transaction_id', 'out_trade_no']
        sign_data = {k: v for k, v in data.items() if k in sign_keys and v}

        # Add other fields if present
        other_keys = ['return_code', 'return_msg', 'result_code', 'err_code', 'err_code_des']
        for key in other_keys:
            if key in data and data[key]:
                sign_data[key] = data[key]

        # Sort and join
        sorted_keys = sorted(sign_data.keys())
        sign_string = '&'.join([f'{k}={v}' for k, v in sign_data.items()])
        sign_string += f'&key={provider.wechat_api_key}'

        # Calculate signature
        if data.get('sign_type') == 'HMAC-SHA256':
            calculated = hmac.new(
                provider.wechat_api_key.encode(),
                sign_string.encode(),
                hashlib.sha256
            ).hexdigest().upper()
        else:
            calculated = hashlib.md5(sign_string.encode()).hexdigest().upper()

        return calculated == data.get('sign', '').upper()

    def _verify_signature_v3(self, provider, headers, body):
        """Verify WeChat Pay v3 notification signature.

        V3 uses RSA-SHA256 with platform certificate.

        :param provider: payment.provider record
        :param headers: dict with WeChatPay-Signature, WeChatPay-Nonce, WeChatPay-Timestamp
        :param body: raw request body
        :return: bool
        """
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.backends import default_backend
            import base64

            # Get WeChat Pay platform certificate
            # In production, this should be cached and refreshed
            cert_response = self._get_platform_cert_v3(provider)
            if not cert_response:
                return False

            # Build signature string
            timestamp = headers.get('WeChatPay-Timestamp', '')
            nonce = headers.get('WeChatPay-Nonce', '')
            sign_string = f'{timestamp}\n{nonce}\n{body}\n'

            # Get certificate from response
            cert_pem = cert_response.get('data', [{}])[0].get('ciphertext', '')
            if not cert_pem:
                return False

            # Load certificate and verify signature
            cert = x509.load_pem_x509_certificate(
                cert_pem.encode(),
                default_backend()
            )

            # Verify signature using certificate
            signature = base64.b64decode(headers.get('WeChatPay-Signature', ''))
            public_key = cert.public_key()

            try:
                public_key.verify(
                    signature,
                    sign_string.encode(),
                    hashes.SHA256()
                )
                return True
            except Exception:
                return False

        except Exception as e:
            _logger.error('V3 signature verification error: %s', str(e))
            return False

    def _get_platform_cert_v3(self, provider):
        """Get WeChat Pay platform certificate for v3 API.

        :param provider: payment.provider record
        :return: dict with certificate data
        """
        # This would call the WeChat Pay v3 certificates endpoint
        # For simplicity, return None (should be implemented with proper v3 client)
        return None

    def _parse_xml_notification(self, xml_data):
        """Parse XML notification from WeChat Pay.

        :param xml_data: raw XML string
        :return: dict with notification data
        """
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(xml_data)

            data = {}
            for child in root:
                data[child.tag] = child.text

            return data
        except Exception as e:
            _logger.error('XML parsing error: %s', str(e))
            return None

    def _build_xml_response(self, return_code, return_msg=''):
        """Build XML response for WeChat Pay.

        :param return_code: SUCCESS or FAIL
        :param return_msg: optional message
        :return: XML string
        """
        return f'''<xml>
<return_code><![CDATA[{return_code}]]></return_code>
<return_msg><![CDATA[{return_msg}]]></return_msg>
</xml>'''

    def _handle_payment_notification(self, provider, data):
        """Handle payment success notification.

        :param provider: payment.provider record
        :param data: dict with notification data
        """
        try:
            Transaction = request.env['payment.transaction'].sudo()

            # Find transaction by out_trade_no (Odoo's reference)
            out_trade_no = data.get('out_trade_no', '')
            transaction = Transaction.search([
                ('reference', '=', out_trade_no),
                ('provider_id', '=', provider.id),
            ], limit=1)

            if not transaction:
                _logger.warning('Transaction not found for out_trade_no: %s', out_trade_no)
                return False

            # Update transaction with WeChat data
            transaction.write({
                'wechat_transaction_id': data.get('transaction_id'),
                'wechat_trade_type': data.get('trade_type'),
                'wechat_bank_type': data.get('bank_type'),
                'wechat_attach': data.get('attach'),
                'wechat_total_fee': data.get('total_fee'),
                'wechat_cash_fee': data.get('cash_fee'),
                'wechat_coupon_count': data.get('coupon_count', 0),
                'wechat_coupon_fee': data.get('coupon_fee'),
                'wechat_fee_type': data.get('fee_type', 'CNY'),
                'wechat_trade_state': data.get('trade_state', 'SUCCESS'),
                'wechat_raw_response': str(data),
            })

            # Process based on result
            if data.get('return_code') == 'SUCCESS' and data.get('result_code') == 'SUCCESS':
                if data.get('trade_state') == 'SUCCESS':
                    transaction._set_done()
                    _logger.info('Payment successful: %s', out_trade_no)
                elif data.get('trade_state') == 'PAYING':
                    transaction.write({'state': 'pending'})
                    _logger.info('Payment processing: %s', out_trade_no)
            else:
                error_msg = data.get('err_code_des', data.get('return_msg', 'Unknown error'))
                transaction.write({
                    'state_message': error_msg,
                    'wechat_trade_state': 'CLOSED',
                })
                transaction._cancel()
                _logger.warning('Payment failed: %s - %s', out_trade_no, error_msg)

            return True

        except Exception as e:
            _logger.error('Payment notification handling error: %s', str(e))
            return False

    def _handle_refund_notification(self, provider, data):
        """Handle refund notification.

        :param provider: payment.provider record
        :param data: dict with refund notification data
        """
        try:
            Transaction = request.env['payment.transaction'].sudo()

            out_trade_no = data.get('out_trade_no', '')
            transaction = Transaction.search([
                ('reference', '=', out_trade_no),
                ('provider_id', '=', provider.id),
            ], limit=1)

            if not transaction:
                _logger.warning('Transaction not found for refund: %s', out_trade_no)
                return False

            # Update with refund info
            refund_fee = data.get('refund_fee', 0)
            transaction.write({
                'wechat_raw_response': str(data),
            })

            # Mark as refunded
            transaction._set_refunded()

            _logger.info('Refund processed: %s, amount: %s', out_trade_no, refund_fee)
            return True

        except Exception as e:
            _logger.error('Refund notification handling error: %s', str(e))
            return False

    @http.route('/wechat/payment/notify/<int:company_id>', type='http', auth='public', csrf=False, methods=['GET', 'POST'])
    def payment_notify(self, company_id, notify_type=None, **kwargs):
        """Handle WeChat Pay payment notification.

        GET: Return success to keep connection
        POST: Process notification
        """
        if WeChatPay is None:
            _logger.error('wechatpy not installed')
            return self._build_xml_response('FAIL', 'Service unavailable')

        # Get provider
        provider = self._get_provider(company_id)
        if not provider:
            _logger.warning('No WeChat Pay provider for company %s', company_id)
            return self._build_xml_response('FAIL', 'Provider not found')

        if request.httprequest.method == 'GET':
            # Return success for connection test
            return self._build_xml_response('SUCCESS', 'OK')

        # POST - Process notification
        try:
            # Get raw XML data
            xml_data = request.httprequest.get_data(as_text=True)

            if not xml_data:
                _logger.warning('Empty notification received')
                return self._build_xml_response('FAIL', 'Empty data')

            # Parse XML
            data = self._parse_xml_notification(xml_data)
            if not data:
                return self._build_xml_response('FAIL', 'Parse error')

            # Verify signature
            if provider.wechat_api_version == 'v3':
                headers = {
                    'WeChatPay-Signature': request.httprequest.headers.get('Wechatpay-Signature', ''),
                    'WeChatPay-Nonce': request.httprequest.headers.get('Wechatpay-Nonce', ''),
                    'WeChatPay-Timestamp': request.httprequest.headers.get('Wechatpay-Timestamp', ''),
                }
                if not self._verify_signature_v3(provider, headers, xml_data):
                    _logger.warning('Invalid v3 signature')
                    return self._build_xml_response('FAIL', 'Signature verification failed')
            else:
                if not self._verify_signature_v2(provider, data):
                    _logger.warning('Invalid v2 signature')
                    return self._build_xml_response('FAIL', 'Signature verification failed')

            # Check return code
            if data.get('return_code') != 'SUCCESS':
                _logger.warning('WeChat returned error: %s', data.get('return_msg'))
                return self._build_xml_response('FAIL', data.get('return_msg', ''))

            # Handle based on notify_type
            if notify_type == 'refund':
                success = self._handle_refund_notification(provider, data)
            else:
                success = self._handle_payment_notification(provider, data)

            if success:
                return self._build_xml_response('SUCCESS', 'OK')
            else:
                return self._build_xml_response('FAIL', 'Processing failed')

        except Exception as e:
            _logger.error('Notification processing error: %s', str(e))
            return self._build_xml_response('FAIL', str(e))