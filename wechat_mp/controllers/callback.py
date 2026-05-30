# -*- coding: utf-8 -*-

import logging
import time
from datetime import datetime

from odoo import http
from odoo.http import Request

try:
    from wechatpy import parse_message
    from wechatpy.utils import check_signature
except ImportError:
    parse_message = None
    check_signature = None

_logger = logging.getLogger(__name__)


class WechatMpCallback(http.Controller):
    """Controller for handling WeChat public account callbacks.

    Extends the base wechat_base controller with MP-specific message handling.
    """

    @http.route('/wechat/mp/webhook/<int:company_id>', type='http', auth='public', csrf=False, methods=['GET', 'POST'])
    def webhook(self, company_id, **kwargs):
        """Webhook endpoint for WeChat public account.

        GET: URL verification from WeChat
        POST: Receive messages and events
        """
        company = self._get_company(company_id)
        if not company:
            return http.Response('Company not found', status=404)

        if http.request.httprequest.method == 'GET':
            return self._handle_verification(company, kwargs)
        else:
            return self._handle_message(company_id, company, kwargs)

    def _get_company(self, company_id):
        """Get company record."""
        try:
            company = http.request.env['res.company'].sudo().browse(int(company_id))
            if company.exists() and company.wechat_app_id:
                return company
        except Exception:
            pass
        return None

    def _handle_verification(self, company, kwargs):
        """Handle URL verification GET request."""
        signature = kwargs.get('signature', '')
        timestamp = kwargs.get('timestamp', '')
        nonce = kwargs.get('nonce', '')
        echostr = kwargs.get('echostr', '')

        token = company.wechat_token
        if not token:
            _logger.warning('No token configured for company %s', company.id)
            return http.Response('Token not configured', status=400)

        # Verify signature
        if check_signature:
            try:
                if check_signature(token, signature, timestamp, nonce):
                    if echostr:
                        import base64
                        try:
                            decrypted = base64.b64decode(echostr.encode()).decode('utf-8')
                            return http.Response(decrypted, content_type='text/plain')
                        except Exception:
                            return http.Response(echostr, content_type='text/plain')
                    return http.Response('ok', content_type='text/plain')
            except Exception:
                pass

        # Fallback manual verification
        import hashlib
        data = sorted([token, timestamp, nonce])
        sign = hashlib.sha1(''.join(data).encode()).hexdigest()

        if sign == signature:
            if echostr:
                return http.Response(echostr, content_type='text/plain')
            return http.Response('ok', content_type='text/plain')

        _logger.warning('Signature verification failed for company %s', company.id)
        return http.Response('Invalid signature', status=403)

    def _handle_message(self, company_id, company, kwargs):
        """Handle incoming message POST request."""
        try:
            # Get raw POST data
            post_data = http.request.httprequest.get_data(as_text=True)

            if not post_data:
                return http.Response('No data', status=400)

            # Check encryption
            encrypt_type = kwargs.get('encrypt_type', 'raw')

            if encrypt_type == 'aes':
                # Handle encrypted message
                msg_signature = kwargs.get('msg_signature', '')
                timestamp = kwargs.get('timestamp', '')
                nonce = kwargs.get('nonce', '')

                from xml.etree import ElementTree as ET
                xml_root = ET.fromstring(post_data)
                encrypt_node = xml_root.find('Encrypt')

                if encrypt_node is not None:
                    decrypted_xml = self._decrypt_message(
                        company, encrypt_node.text,
                        msg_signature, timestamp, nonce
                    )
                    if decrypted_xml:
                        post_data = decrypted_xml

            # Parse message using wechatpy
            if parse_message:
                try:
                    msg = parse_message(post_data)
                    msg_data = self._extract_msg_data(msg)
                except Exception as e:
                    _logger.warning('Failed to parse message: %s', e)
                    from xml.etree import ElementTree as ET
                    xml_root = ET.fromstring(post_data)
                    msg_data = {child.tag: child.text for child in xml_root}
            else:
                from xml.etree import ElementTree as ET
                xml_root = ET.fromstring(post_data)
                msg_data = {child.tag: child.text for child in xml_root}

            # Store message
            self._store_message(company_id, msg_data)

            # Dispatch to handlers
            self._dispatch_message(company_id, company, msg_data)

            return http.Response('success', content_type='text/plain')

        except Exception as e:
            _logger.error('Message handling error: %s', e)
            return http.Response('error', status=500)

    def _decrypt_message(self, company, encrypt, msg_signature, timestamp, nonce):
        """Decrypt encrypted message."""
        try:
            from wechatpy.crypto import WeChatCrypto

            crypto = WeChatCrypto(
                company.wechat_token,
                company.wechat_aes_key,
                company.wechat_app_id
            )

            decrypted_xml = crypto.decrypt(
                encrypt,
                msg_signature,
                timestamp,
                nonce
            )

            return decrypted_xml

        except Exception as e:
            _logger.error('Message decryption error: %s', e)
            return None

    def _extract_msg_data(self, msg):
        """Extract message data from wechatpy message object."""
        data = {}

        # Basic fields
        data['MsgType'] = getattr(msg, 'type', 'text')
        data['MsgId'] = str(getattr(msg, 'id', ''))
        data['FromUserName'] = getattr(msg, 'source', '')
        data['ToUserName'] = getattr(msg, 'target', '')

        # Type-specific fields
        if data['MsgType'] == 'text':
            data['Content'] = getattr(msg, 'content', '')
        elif data['MsgType'] == 'image':
            data['MediaId'] = getattr(msg, 'media_id', '')
            data['PicUrl'] = getattr(msg, 'image', '')
        elif data['MsgType'] == 'voice':
            data['MediaId'] = getattr(msg, 'media_id', '')
            data['Format'] = getattr(msg, 'format', '')
            data['Recognition'] = getattr(msg, 'recognition', '')
        elif data['MsgType'] == 'video':
            data['MediaId'] = getattr(msg, 'media_id', '')
            data['ThumbMediaId'] = getattr(msg, 'thumb_media_id', '')
        elif data['MsgType'] == 'shortvideo':
            data['MediaId'] = getattr(msg, 'media_id', '')
            data['ThumbMediaId'] = getattr(msg, 'thumb_media_id', '')
        elif data['MsgType'] == 'location':
            data['Location_X'] = str(getattr(msg, 'location', (0, 0))[0] if hasattr(msg, 'location') else '0')
            data['Location_Y'] = str(getattr(msg, 'location', (0, 0))[1] if hasattr(msg, 'location') else '0')
            data['Scale'] = str(getattr(msg, 'scale', 0))
            data['Label'] = getattr(msg, 'label', '')
        elif data['MsgType'] == 'link':
            data['Title'] = getattr(msg, 'title', '')
            data['Description'] = getattr(msg, 'description', '')
            data['Url'] = getattr(msg, 'url', '')
        elif data['MsgType'] == 'event':
            data['Event'] = getattr(msg, 'event', '')
            data['EventKey'] = getattr(msg, 'key', '')

        return data

    def _store_message(self, company_id, msg_data):
        """Store message to wechat.mp.message.log model."""
        try:
            MessageLog = http.request.env['wechat.mp.message.log'].sudo()

            # Determine message type
            msg_type = msg_data.get('MsgType', 'text')
            event_type = msg_data.get('Event', '')

            if msg_type == 'event' and event_type:
                msg_type = f'event_{event_type}'

            vals = {
                'company_id': company_id,
                'msgid': str(msg_data.get('MsgId', '')),
                'from_user': msg_data.get('FromUserName', ''),
                'to_user': msg_data.get('ToUserName', ''),
                'msg_type': msg_type,
                'content': msg_data.get('Content', ''),
                'direction': 'inbound',
                'event_type': event_type,
                'event_key': msg_data.get('EventKey', ''),
                'media_id': msg_data.get('MediaId', ''),
                'thumb_media_id': msg_data.get('ThumbMediaId', ''),
                'location_x': float(msg_data.get('Location_X', 0)),
                'location_y': float(msg_data.get('Location_Y', 0)),
                'scale': int(msg_data.get('Scale', 0)),
                'label': msg_data.get('Label', ''),
                'title': msg_data.get('Title', ''),
                'description': msg_data.get('Description', ''),
                'url': msg_data.get('Url', ''),
                'format': msg_data.get('Format', ''),
                'recognition': msg_data.get('Recognition', ''),
                'state': 'pending',
            }

            # Find associated user
            openid = msg_data.get('FromUserName', '')
            if openid:
                user = http.request.env['wechat.mp.user'].sudo().search([
                    ('wechat_openid', '=', openid),
                    ('company_id', '=', company_id),
                ], limit=1)
                if user:
                    vals['user_id'] = user.id

            MessageLog.create(vals)

        except Exception as e:
            _logger.error('Failed to store message: %s', e)

    def _dispatch_message(self, company_id, company, msg_data):
        """Dispatch message to appropriate handler method."""
        msg_type = msg_data.get('MsgType')
        event_type = msg_data.get('Event', '')

        handlers = {
            'text': self._on_text,
            'image': self._on_image,
            'voice': self._on_voice,
            'video': self._on_video,
            'shortvideo': self._on_shortvideo,
            'location': self._on_location,
            'link': self._on_link,
            'event': None,  # Handled separately
        }

        if msg_type == 'event':
            event_handlers = {
                'subscribe': self._on_subscribe,
                'unsubscribe': self._on_unsubscribe,
                'CLICK': self._on_menu_click,
                'VIEW': self._on_view,
                'scancode_push': self._on_scan,
                'scancode_waitmsg': self._on_scan,
                'LOCATION': self._on_location_event,
            }
            handler = event_handlers.get(event_type, self._on_event)
            if handler:
                handler(company_id, company, msg_data)
        else:
            handler = handlers.get(msg_type)
            if handler:
                handler(company_id, company, msg_data)

    def _on_text(self, company_id, company, msg_data):
        """Handle text message with keyword auto-reply."""
        _logger.info('MP text message for company %s: %s', company_id, msg_data.get('Content', ''))

        content = msg_data.get('Content', '').strip()
        if not content:
            return

        # Check keyword rules
        Rule = http.request.env['wechat.mp.message.rule'].sudo()
        matched_rule = Rule.match_keyword(company_id, content)

        if matched_rule:
            reply_data = matched_rule.get_reply_data()
            self._send_reply(company, msg_data, reply_data)
        else:
            # Check if keywords reply is enabled
            config = http.request.env['ir.config_parameter'].sudo()
            keywords_enabled = config.get_param('wechat_mp.keywords_reply_enabled', 'True')
            if keywords_enabled.lower() == 'true':
                # Try default auto-reply
                DefaultReply = http.request.env['wechat.mp.auto.reply.default'].sudo()
                default_reply = DefaultReply.search([
                    ('company_id', '=', company_id),
                    ('active', '=', True),
                ], limit=1)
                if default_reply:
                    reply_data = default_reply.get_reply_data()
                    self._send_reply(company, msg_data, reply_data)

    def _on_image(self, company_id, company, msg_data):
        """Handle image message."""
        _logger.info('MP image message for company %s', company_id)
        # Image messages don't typically get auto-replies

    def _on_voice(self, company_id, company, msg_data):
        """Handle voice message."""
        _logger.info('MP voice message for company %s', company_id)

    def _on_video(self, company_id, company, msg_data):
        """Handle video message."""
        _logger.info('MP video message for company %s', company_id)

    def _on_shortvideo(self, company_id, company, msg_data):
        """Handle short video message."""
        _logger.info('MP short video message for company %s', company_id)

    def _on_location(self, company_id, company, msg_data):
        """Handle location message."""
        _logger.info('MP location for company %s: (%s, %s)',
                     company_id, msg_data.get('Location_X'), msg_data.get('Location_Y'))

    def _on_link(self, company_id, company, msg_data):
        """Handle link message."""
        _logger.info('MP link message for company %s: %s', company_id, msg_data.get('Url', ''))

    def _on_subscribe(self, company_id, company, msg_data):
        """Handle subscribe event - auto-create user and send reply."""
        _logger.info('MP subscribe for company %s', company_id)

        # Create/update user
        MpUser = http.request.env['wechat.mp.user'].sudo()
        user = MpUser.create_from_subscribe(company_id, msg_data)

        # Send subscribe reply if configured
        SubscribeReply = http.request.env['wechat.mp.subscribe.reply'].sudo()
        reply = SubscribeReply.search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if reply:
            reply_data = {
                'msg_type': reply.reply_type,
            }
            if reply.reply_type == 'text':
                reply_data['content'] = reply.reply_content
            elif reply.reply_type == 'image':
                reply_data['media_id'] = reply.media_id
            elif reply.reply_type == 'news':
                reply_data['articles'] = [{
                    'title': reply.title or '',
                    'description': reply.description or '',
                    'url': reply.url or '',
                    'picurl': reply.media_id or '',
                }]
            self._send_reply(company, msg_data, reply_data)

    def _on_unsubscribe(self, company_id, company, msg_data):
        """Handle unsubscribe event - update user status."""
        _logger.info('MP unsubscribe for company %s', company_id)

        openid = msg_data.get('FromUserName', '')
        if openid:
            MpUser = http.request.env['wechat.mp.user'].sudo()
            user = MpUser.search([
                ('wechat_openid', '=', openid),
                ('company_id', '=', company_id),
            ], limit=1)
            if user:
                user.update_from_unsubscribe()

    def _on_menu_click(self, company_id, company, msg_data):
        """Handle menu click event."""
        _logger.info('MP menu click for company %s: %s', company_id, msg_data.get('EventKey', ''))

        event_key = msg_data.get('EventKey', '')

        # Find matching rule
        Rule = http.request.env['wechat.mp.message.rule'].sudo()
        matched_rule = Rule.search([
            ('keyword', '=', event_key),
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if matched_rule:
            reply_data = matched_rule.get_reply_data()
            self._send_reply(company, msg_data, reply_data)

    def _on_view(self, company_id, company, msg_data):
        """Handle view event (click menu with URL)."""
        _logger.info('MP view for company %s: %s', company_id, msg_data.get('EventKey', ''))
        # View events are just tracking - no auto-reply

    def _on_scan(self, company_id, company, msg_data):
        """Handle scan event."""
        _logger.info('MP scan for company %s: %s', company_id, msg_data.get('EventKey', ''))

        event_key = msg_data.get('EventKey', '')

        # Update user qr_scene if available
        openid = msg_data.get('FromUserName', '')
        if openid and event_key:
            MpUser = http.request.env['wechat.mp.user'].sudo()
            user = MpUser.search([
                ('wechat_openid', '=', openid),
                ('company_id', '=', company_id),
            ], limit=1)
            if user:
                if event_key.isdigit():
                    user.write({'qr_scene': event_key})
                else:
                    user.write({'qr_scene_str': event_key})

    def _on_location_event(self, company_id, company, msg_data):
        """Handle location event (auto上报)."""
        _logger.info('MP location event for company %s', company_id)

    def _on_event(self, company_id, company, msg_data):
        """Handle generic event."""
        _logger.info('MP event for company %s: %s', company_id, msg_data.get('Event', ''))

    def _send_reply(self, company, msg_data, reply_data):
        """Send reply message to WeChat.

        :param company: res.company record
        :param msg_data: dict incoming message data
        :param reply_data: dict reply data
        """
        try:
            from_user = msg_data.get('ToUserName', '')
            to_user = msg_data.get('FromUserName', '')
            msg_type = reply_data.get('msg_type', 'text')

            # Build XML response
            import time
            now = str(int(time.time()))

            if msg_type == 'text':
                xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[text]]></MsgType>
<Content><![CDATA[{reply_data.get('content', '')}]]></Content>
</xml>"""
            elif msg_type == 'image':
                xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[image]]></MsgType>
<Image>
<MediaId><![CDATA[{reply_data.get('media_id', '')}]]></MediaId>
</Image>
</xml>"""
            elif msg_type == 'voice':
                xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[voice]]></MsgType>
<Voice>
<MediaId><![CDATA[{reply_data.get('media_id', '')}]]></MediaId>
</Voice>
</xml>"""
            elif msg_type == 'video':
                xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[video]]></MsgType>
<Video>
<MediaId><![CDATA[{reply_data.get('media_id', '')}]]></MediaId>
<Title><![CDATA[{reply_data.get('title', '')}]]></Title>
<Description><![CDATA[{reply_data.get('description', '')}]]></Description>
</Video>
</xml>"""
            elif msg_type == 'music':
                xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[music]]></MsgType>
<Music>
<Title><![CDATA[{reply_data.get('title', '')}]]></Title>
<Description><![CDATA[{reply_data.get('description', '')}]]></Description>
<MusicUrl><![CDATA[{reply_data.get('music_url', '')}]]></MusicUrl>
<HQMusicUrl><![CDATA[{reply_data.get('hq_music_url', reply_data.get('music_url', ''))}]]></HQMusicUrl>
<ThumbMediaId><![CDATA[{reply_data.get('thumb_media_id', '')}]]></ThumbMediaId>
</Music>
</xml>"""
            elif msg_type == 'news':
                articles = reply_data.get('articles', [])
                if articles:
                    article = articles[0]
                    xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[news]]></MsgType>
<ArticleCount>1</ArticleCount>
<Articles>
<item>
<Title><![CDATA[{article.get('title', '')}]]></Title>
<Description><![CDATA[{article.get('description', '')}]]></Description>
<PicUrl><![CDATA[{article.get('picurl', '')}]]></PicUrl>
<Url><![CDATA[{article.get('url', '')}]]></Url>
</item>
</Articles>
</xml>"""
                else:
                    return
            else:
                return

            # Return XML response
            return http.Response(xml, content_type='application/xml')

        except Exception as e:
            _logger.error('Failed to send reply: %s', e)