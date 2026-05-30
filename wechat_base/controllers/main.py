# -*- coding: utf-8 -*-

import logging
import time
from datetime import datetime

from odoo import http
from odoo.http import Request

try:
    from wechatpy import parse_message
    from wechatpy.exceptions import InvalidSignatureException
    from wechatpy.crypto import BaseCrypto
except ImportError:
    parse_message = None
    InvalidSignatureException = None
    BaseCrypto = None

_logger = logging.getLogger(__name__)


class WechatWebhookController(http.Controller):
    """Controller for handling WeChat webhook callbacks.

    This controller handles:
    - URL verification (GET request with signature validation)
    - Message receiving (POST request with possible AES encryption)
    """

    def _get_company(self, company_id):
        """Get company record by ID.

        :param company_id: int company ID
        :return: res.company record or None
        """
        try:
            company = http.request.env['res.company'].sudo().browse(int(company_id))
            if company.exists():
                return company
        except Exception:
            pass
        return None

    def _verify_signature(self, company, signature, timestamp, nonce, echostr=None):
        """Verify WeChat server signature.

        :param company: res.company record
        :param signature: signature from WeChat
        :param timestamp: timestamp from WeChat
        :param nonce: nonce from WeChat
        :param echostr: optional encrypted string to return
        :return: tuple (success, response_data)
        """
        if parse_message is None:
            _logger.error('wechatpy is not installed')
            return False, http.Response('wechatpy not installed', status=503)

        try:
            import hashlib
            from urllib.parse import sortedd

            # Build signature with token
            token = company.wechat_token
            if not token:
                _logger.warning('Company %s has no WeChat token configured', company.id)
                return False, http.Response('Token not configured', status=400)

            # Verify signature
            data = sorted([token, timestamp, nonce])
            sign = hashlib.sha1(''.join(data).encode()).hexdigest()

            if sign != signature:
                _logger.warning('Invalid signature for company %s', company.id)
                return False, http.Response('Invalid signature', status=403)

            # Return echostr if provided (URL verification)
            if echostr:
                # Echostr is already decoded from base64 by WeChat
                return True, echostr

            return True, None

        except Exception as e:
            _logger.error('Signature verification error: %s', str(e))
            return False, http.Response(str(e), status=500)

    def _decrypt_message(self, company, post_data, msg_signature, timestamp, nonce):
        """Decrypt WeChat message with AES.

        :param company: res.company record
        :param post_data: dict from XML request
        :param msg_signature: signature from WeChat
        :param timestamp: timestamp from WeChat
        :param nonce: nonce from WeChat
        :return: dict decrypted message data
        """
        if BaseCrypto is None:
            _logger.error('wechatpy crypto not available')
            return None

        try:
            from wechatpy.crypto import WeChatCrypto

            crypto = WeChatCrypto(
                company.wechat_token,
                company.wechat_aes_key,
                company.wechat_app_id
            )

            # Get encrypted message from post_data
            encrypt = post_data.get('Encrypt', '')
            if not encrypt:
                return None

            # Decrypt
            decrypted_xml = crypto.decrypt(
                encrypt,
                msg_signature,
                timestamp,
                nonce
            )

            return decrypted_xml

        except Exception as e:
            _logger.error('Message decryption error: %s', str(e))
            return None

    def _store_message(self, company_id, msg_data, direction='inbound'):
        """Store inbound message to wechat.message model.

        :param company_id: int company ID
        :param msg_data: dict message data
        :param direction: 'inbound' or 'outbound'
        :return: wechat.message record
        """
        try:
            Message = http.request.env['wechat.message'].sudo()

            # Map message type
            msg_type = msg_data.get('MsgType', 'text')
            event_type = msg_data.get('Event', '')

            # Handle event messages
            if msg_type == 'event':
                if event_type:
                    msg_type = f'event_{event_type}'

            vals = {
                'company_id': company_id,
                'msgid': str(msg_data.get('MsgId', '')),
                'from_user': msg_data.get('FromUserName', ''),
                'to_user': msg_data.get('ToUserName', ''),
                'msg_type': msg_type if msg_type.startswith('event_') else msg_type,
                'content': msg_data.get('Content', ''),
                'direction': direction,
                'event_type': event_type,
                'event_key': msg_data.get('EventKey', ''),
                'media_id': msg_data.get('MediaId', ''),
                'pic_url': msg_data.get('PicUrl', ''),
                'format': msg_data.get('Format', ''),
                'recognition': msg_data.get('Recognition', ''),
                'location_x': msg_data.get('Location_X', 0.0),
                'location_y': msg_data.get('Location_Y', 0.0),
                'scale': msg_data.get('Scale', 0),
                'label': msg_data.get('Label', ''),
                'title': msg_data.get('Title', ''),
                'description': msg_data.get('Description', ''),
                'url': msg_data.get('Url', ''),
                'state': 'pending',
            }

            return Message.create(vals)

        except Exception as e:
            _logger.error('Failed to store message: %s', str(e))
            return None

    def _dispatch_message(self, company_id, msg_data):
        """Dispatch message to appropriate handler method.

        Template methods that subclasses can override.

        :param company_id: int company ID
        :param msg_data: dict message data
        """
        msg_type = msg_data.get('MsgType')
        event_type = msg_data.get('Event', '')

        if msg_type == 'text':
            self._on_text(company_id, msg_data)
        elif msg_type == 'image':
            self._on_image(company_id, msg_data)
        elif msg_type == 'voice':
            self._on_voice(company_id, msg_data)
        elif msg_type == 'video':
            self._on_video(company_id, msg_data)
        elif msg_type == 'shortvideo':
            self._on_shortvideo(company_id, msg_data)
        elif msg_type == 'location':
            self._on_location(company_id, msg_data)
        elif msg_type == 'link':
            self._on_link(company_id, msg_data)
        elif msg_type == 'event':
            if event_type == 'subscribe':
                self._on_subscribe(company_id, msg_data)
            elif event_type == 'unsubscribe':
                self._on_unsubscribe(company_id, msg_data)
            elif event_type == 'CLICK':
                self._on_click(company_id, msg_data)
            elif event_type == 'VIEW':
                self._on_view(company_id, msg_data)
            elif event_type == 'scancode_push':
                self._on_scan(company_id, msg_data)
            elif event_type == 'LOCATION':
                self._on_location_event(company_id, msg_data)
            elif event_type == 'kf_create_session':
                self._on_kf_create(company_id, msg_data)
            elif event_type == 'kf_close_session':
                self._on_kf_close(company_id, msg_data)
            else:
                self._on_event(company_id, msg_data)
        else:
            _logger.warning('Unknown message type: %s', msg_type)

    def _on_text(self, company_id, msg_data):
        """Handle text message. Override in subclasses."""
        _logger.info('Text message received for company %s', company_id)

    def _on_image(self, company_id, msg_data):
        """Handle image message. Override in subclasses."""
        _logger.info('Image message received for company %s', company_id)

    def _on_voice(self, company_id, msg_data):
        """Handle voice message. Override in subclasses."""
        _logger.info('Voice message received for company %s', company_id)

    def _on_video(self, company_id, msg_data):
        """Handle video message. Override in subclasses."""
        _logger.info('Video message received for company %s', company_id)

    def _on_shortvideo(self, company_id, msg_data):
        """Handle short video message. Override in subclasses."""
        _logger.info('Short video message received for company %s', company_id)

    def _on_location(self, company_id, msg_data):
        """Handle location message. Override in subclasses."""
        _logger.info('Location message received for company %s', company_id)

    def _on_link(self, company_id, msg_data):
        """Handle link message. Override in subclasses."""
        _logger.info('Link message received for company %s', company_id)

    def _on_subscribe(self, company_id, msg_data):
        """Handle subscribe event. Override in subclasses."""
        _logger.info('Subscribe event for company %s', company_id)

    def _on_unsubscribe(self, company_id, msg_data):
        """Handle unsubscribe event. Override in subclasses."""
        _logger.info('Unsubscribe event for company %s', company_id)

    def _on_click(self, company_id, msg_data):
        """Handle menu click event. Override in subclasses."""
        _logger.info('Menu click event for company %s', company_id)

    def _on_view(self, company_id, msg_data):
        """Handle view event (click menu with URL). Override in subclasses."""
        _logger.info('View event for company %s', company_id)

    def _on_scan(self, company_id, msg_data):
        """Handle scan event. Override in subclasses."""
        _logger.info('Scan event for company %s', company_id)

    def _on_location_event(self, company_id, msg_data):
        """Handle location event. Override in subclasses."""
        _logger.info('Location event for company %s', company_id)

    def _on_kf_create(self, company_id, msg_data):
        """Handle customer service session create. Override in subclasses."""
        _logger.info('Customer service session create for company %s', company_id)

    def _on_kf_close(self, company_id, msg_data):
        """Handle customer service session close. Override in subclasses."""
        _logger.info('Customer service session close for company %s', company_id)

    def _on_event(self, company_id, msg_data):
        """Handle generic event. Override in subclasses."""
        _logger.info('Generic event for company %s', company_id)
        event_type = msg_data.get('Event', '')
        _logger.debug('Event data: %s', msg_data)

    @http.route('/wechat/webhook/<int:company_id>', type='http', auth='public', csrf=False, methods=['GET', 'POST'])
    def webhook(self, company_id, **kwargs):
        """Main webhook endpoint for WeChat server callbacks.

        GET: URL verification (signature check, return echostr)
        POST: Receive messages (XML with optional AES encryption)
        """
        # Get company
        company = self._get_company(company_id)
        if not company:
            return http.Response('Company not found', status=404)

        if http.request.httprequest.method == 'GET':
            # URL verification request
            signature = kwargs.get('signature', '')
            timestamp = kwargs.get('timestamp', '')
            nonce = kwargs.get('nonce', '')
            echostr = kwargs.get('echostr', '')

            success, response = self._verify_signature(company, signature, timestamp, nonce, echostr)
            if success:
                if response:
                    return http.Response(response, content_type='text/plain')
                return http.Response('ok', content_type='text/plain')
            return http.Response(response if response else 'Verification failed', status=403)

        else:
            # POST - Receive message
            try:
                # Parse XML body
                post_data = http.request.httprequest.get_data(as_text=True)

                # Check encryption mode
                encrypt_type = kwargs.get('encrypt_type', 'raw')

                if encrypt_type == 'aes':
                    # Encrypted mode
                    msg_signature = kwargs.get('msg_signature', '')
                    timestamp = kwargs.get('timestamp', '')
                    nonce = kwargs.get('nonce', '')

                    # Parse XML to get Encrypt field
                    from xml.etree import ElementTree as ET
                    xml_root = ET.fromstring(post_data)

                    # Check if this is an encrypted message (no Encrypt means compatibility mode)
                    encrypt_node = xml_root.find('Encrypt')
                    if encrypt_node is not None:
                        decrypted_xml = self._decrypt_message(
                            company, {'Encrypt': encrypt_node.text},
                            msg_signature, timestamp, nonce
                        )
                        if decrypted_xml:
                            post_data = decrypted_xml

                # Parse message using wechatpy
                if parse_message:
                    try:
                        msg = parse_message(post_data)
                        msg_data = {
                            'MsgType': msg.type if hasattr(msg, 'type') else str(msg),
                            'MsgId': msg.id if hasattr(msg, 'id') else '',
                            'FromUserName': msg.source if hasattr(msg, 'source') else '',
                            'ToUserName': msg.target if hasattr(msg, 'target') else '',
                            'Content': msg.content if hasattr(msg, 'content') else '',
                            'Event': msg.event if hasattr(msg, 'event') else '',
                            'EventKey': msg.key if hasattr(msg, 'key') else '',
                            'MediaId': msg.media_id if hasattr(msg, 'media_id') else '',
                            'PicUrl': msg.image if hasattr(msg, 'image') else '',
                        }
                    except Exception:
                        # Fallback: parse raw XML
                        from xml.etree import ElementTree as ET
                        xml_root = ET.fromstring(post_data)
                        msg_data = {child.tag: child.text for child in xml_root}

                # Store message
                self._store_message(company_id, msg_data, direction='inbound')

                # Dispatch to handler methods
                self._dispatch_message(company_id, msg_data)

                # Return success
                return http.Response('success', content_type='text/plain')

            except Exception as e:
                _logger.error('Webhook processing error: %s', str(e))
                return http.Response('error', status=500)

    @http.route('/wechat/callback/<int:company_id>', type='http', auth='public', csrf=False, methods=['GET', 'POST'])
    def callback(self, company_id, **kwargs):
        """Alias for webhook endpoint for backward compatibility."""
        return self.webhook(company_id, **kwargs)

    @http.route('/wechat/health', type='http', auth='public', csrf=False)
    def health(self):
        """Health check endpoint."""
        return http.Response('ok', content_type='text/plain')