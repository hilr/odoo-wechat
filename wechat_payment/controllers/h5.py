# -*- coding: utf-8 -*-

import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WechatPaymentH5Controller(http.Controller):
    """Handle H5 payment flow."""

    def _get_provider(self, company_id):
        """Get WeChat payment provider for company.

        :param company_id: company ID
        :return: payment.provider record or None
        """
        return request.env['payment.provider'].sudo().search([
            ('code', '=', 'wechat'),
            ('company_id', '=', company_id),
        ], limit=1)

    @http.route('/wechat/payment/h5/<int:company_id>/<string:reference>', type='http', auth='public', csrf=False)
    def h5_payment(self, company_id, reference, **kwargs):
        """Redirect to WeChat H5 payment page.

        The flow:
        1. Odoo creates order and calls WeChat to get mweb_url
        2. User is redirected to mweb_url (WeChat middle page)
        3. After payment, WeChat redirects to return_url
        """
        try:
            Transaction = request.env['payment.transaction'].sudo()

            # Find transaction
            transaction = Transaction.search([
                ('reference', '=', reference),
            ], limit=1)

            if not transaction:
                _logger.warning('Transaction not found: %s', reference)
                return request.redirect('/shop')

            provider = self._get_provider(company_id)
            if not provider:
                _logger.warning('No WeChat Pay provider for company %s', company_id)
                return request.redirect('/shop')

            # Get return URL
            return_url = kwargs.get('return_url', '/wechat/payment/return')
            base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
            redirect_url = f'{base_url}{return_url}?tx_ref={reference}'

            # Build H5 payment URL
            mweb_url = transaction.wechat_mweb_url or ''
            if mweb_url:
                # Add redirect URL
                separator = '&' if '?' in mweb_url else '?'
                payment_url = f'{mweb_url}{separator}redirect_url={redirect_url}'
                _logger.info('Redirecting to H5 payment: %s', payment_url)
                return request.redirect(payment_url)

            _logger.warning('No H5 payment URL available for transaction: %s', reference)
            return request.redirect('/shop')

        except Exception as e:
            _logger.error('H5 payment redirect error: %s', str(e))
            return request.redirect('/shop')

    @http.route('/wechat/payment/return', type='http', auth='public', csrf=False)
    def payment_return(self, **kwargs):
        """Handle payment return (redirect after H5 payment)."""
        reference = kwargs.get('tx_ref')

        if reference:
            Transaction = request.env['payment.transaction'].sudo()
            transaction = Transaction.search([('reference', '=', reference)], limit=1)

            if transaction:
                # Show success page
                return request.render('wechat_payment.payment_return', {
                    'transaction': transaction,
                    'success': transaction.state == 'done',
                })

        return request.redirect('/shop/confirmation')

    @http.route('/wechat/payment/check/<string:reference>', type='json', auth='public', csrf=False)
    def check_payment_status(self, reference, **kwargs):
        """Check payment status via AJAX.

        :param reference: transaction reference
        :return: dict with status
        """
        try:
            Transaction = request.env['payment.transaction'].sudo()
            transaction = Transaction.search([('reference', '=', reference)], limit=1)

            if not transaction:
                return {'status': 'not_found'}

            return {
                'status': transaction.state,
                'reference': transaction.reference,
                'amount': transaction.amount,
            }

        except Exception as e:
            _logger.error('Payment status check error: %s', str(e))
            return {'status': 'error', 'message': str(e)}