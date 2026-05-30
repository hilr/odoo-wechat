# -*- coding: utf-8 -*-

import logging
import json

from odoo import api, fields
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WechatMpApi(http.Controller):
    """REST API for WeChat public account operations.

    Provides endpoints for Odoo to send messages, manage users, etc.
    """

    @http.route('/api/wechat/mp/send', type='json', auth='user', methods=['POST'])
    def send_template_message(self, **kwargs):
        """Send template message to user.

        Request body:
        {
            "company_id": 1,
            "openid": "user_openid",
            "template_id": "template_id_from_wechat",
            "data": {...},
            "url": "https://example.com/page"
        }
        """
        try:
            params = request.jsonrequest

            company_id = params.get('company_id')
            openid = params.get('openid')
            template_id = params.get('template_id')
            data = params.get('data', {})
            url = params.get('url', '')

            if not all([company_id, openid, template_id]):
                return {'success': False, 'error': 'Missing required parameters'}

            # Get company
            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            # Get access token
            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            # Send template message
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={access_token}'

            msg_data = {
                'touser': openid,
                'template_id': template_id,
                'data': data,
            }
            if url:
                msg_data['url'] = url

            response = requests.post(api_url, json=msg_data, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                return {
                    'success': True,
                    'msgid': result.get('msgid'),
                }
            else:
                return {
                    'success': False,
                    'error': result.get('errmsg', 'Unknown error'),
                    'errcode': result.get('errcode'),
                }

        except Exception as e:
            _logger.error('Template message send error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/users', type='json', auth='user', methods=['GET'])
    def list_users(self, company_id=None, offset=0, limit=100):
        """List public account subscribers.

        Query params:
        - company_id: int (required)
        - offset: int (optional, default 0)
        - limit: int (optional, default 100, max 10000)
        """
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            # Get user list from WeChat
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/user/get?access_token={access_token}&next_openid='

            response = requests.get(api_url, timeout=10)
            result = response.json()

            if 'errcode' in result and result['errcode'] != 0:
                return {'success': False, 'error': result.get('errmsg', 'Unknown error')}

            openids = result.get('data', {}).get('openid', [])
            total = result.get('total', 0)

            # If total is 0 or data is empty, return empty list
            if not openids:
                return {
                    'success': True,
                    'total': total,
                    'openids': [],
                }

            # Get detailed info for each user
            users = []
            for openid in openids[offset:offset + limit]:
                user_info = self._get_user_info(access_token, openid)
                if user_info:
                    users.append(user_info)

            return {
                'success': True,
                'total': total,
                'openids': openids[offset:offset + limit],
                'users': users,
            }

        except Exception as e:
            _logger.error('List users error: %s', e)
            return {'success': False, 'error': str(e)}

    def _get_user_info(self, access_token, openid):
        """Get detailed user info from WeChat API."""
        try:
            import requests
            url = f'https://api.weixin.qq.com/cgi-bin/user/info?access_token={access_token}&openid={openid}&lang=zh_CN'
            response = requests.get(url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if 'errcode' not in data or data['errcode'] == 0:
                    return data

        except Exception:
            pass

        return None

    @http.route('/api/wechat/mp/menu/push', type='json', auth='user', methods=['POST'])
    def push_menu(self, company_id=None, menu_json=None):
        """Push custom menu to WeChat servers.

        Request body:
        {
            "company_id": 1,
            "menu_json": {...}  // optional, uses stored menu if not provided
        }
        """
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            # Get menu from stored configuration
            if menu_json is None:
                MpMenu = request.env['wechat.mp.menu'].sudo()
                menu = MpMenu.search([
                    ('company_id', '=', company_id),
                    ('active', '=', True),
                ], limit=1)

                if not menu:
                    return {'success': False, 'error': 'No active menu found'}

                menu_json = menu.menu_json

            # Parse if string
            if isinstance(menu_json, str):
                try:
                    menu_json = json.loads(menu_json)
                except json.JSONDecodeError:
                    return {'success': False, 'error': 'Invalid menu JSON'}

            # Push to WeChat
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/menu/create?access_token={access_token}'

            response = requests.post(api_url, json=menu_json, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                # Update sync status
                if 'menu' in request.env.context:
                    menu.write({
                        'sync_status': 'synced',
                        'last_sync_time': fields.Datetime.now(),
                    })

                return {'success': True}
            else:
                return {
                    'success': False,
                    'error': result.get('errmsg', 'Unknown error'),
                    'errcode': result.get('errcode'),
                }

        except Exception as e:
            _logger.error('Push menu error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/menu/get', type='json', auth='user', methods=['GET'])
    def get_menu(self, company_id=None):
        """Get current custom menu from WeChat."""
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/menu/get?access_token={access_token}'

            response = requests.get(api_url, timeout=10)
            result = response.json()

            if 'errcode' in result:
                if result['errcode'] == 0:
                    return {'success': True, 'menu': result}
                else:
                    return {'success': False, 'error': result.get('errmsg', 'Unknown error')}

            return {'success': True, 'menu': result}

        except Exception as e:
            _logger.error('Get menu error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/menu/delete', type='json', auth='user', methods=['POST'])
    def delete_menu(self, company_id=None):
        """Delete custom menu from WeChat."""
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/menu/delete?access_token={access_token}'

            response = requests.post(api_url, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                return {'success': True}
            else:
                return {
                    'success': False,
                    'error': result.get('errmsg', 'Unknown error'),
                }

        except Exception as e:
            _logger.error('Delete menu error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/user/<openid>', type='json', auth='user', methods=['GET'])
    def get_user(self, openid, company_id=None):
        """Get user info by openid."""
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            user_info = self._get_user_info(access_token, openid)
            if user_info:
                return {'success': True, 'user': user_info}
            else:
                return {'success': False, 'error': 'User not found'}

        except Exception as e:
            _logger.error('Get user error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/qrcode', type='json', auth='user', methods=['POST'])
    def create_qrcode(self, company_id=None, scene_str=None, expire_seconds=2592000):
        """Create temporary QR code for the public account.

        Request body:
        {
            "company_id": 1,
            "scene_str": "scene_string",  // max 64 chars
            "expire_seconds": 2592000  // 30 days, optional
        }
        """
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            if not scene_str:
                return {'success': False, 'error': 'scene_str is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/qrcode/create?access_token={access_token}'

            payload = {
                'expire_seconds': expire_seconds,
                'action_name': 'QR_STR_SCENE',
                'action_info': {
                    'scene': {
                        'scene_str': scene_str,
                    }
                }
            }

            response = requests.post(api_url, json=payload, timeout=10)
            result = response.json()

            if 'ticket' in result:
                ticket = result['ticket']
                # Generate URL from ticket
                qrcode_url = f'https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket={ticket}'
                return {
                    'success': True,
                    'ticket': ticket,
                    'url': result.get('url'),
                    'qrcode_url': qrcode_url,
                    'expire_seconds': result.get('expire_seconds'),
                }
            else:
                return {'success': False, 'error': result.get('errmsg', 'Unknown error')}

        except Exception as e:
            _logger.error('Create QR code error: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/mp/media/upload', type='json', auth='user', methods=['POST'])
    def upload_media(self, company_id=None, media_type='image', file_data=None, filename=None):
        """Upload media file to WeChat.

        Request body:
        {
            "company_id": 1,
            "media_type": "image|voice|video|thumb",
            "file_data": "base64_encoded_data",
            "filename": "example.jpg"
        }
        """
        try:
            if not company_id:
                return {'success': False, 'error': 'company_id is required'}

            if not file_data:
                return {'success': False, 'error': 'file_data is required'}

            company = request.env['res.company'].sudo().browse(company_id)
            if not company.exists():
                return {'success': False, 'error': 'Company not found'}

            access_token = company.sudo().wechat_access_token
            if not access_token:
                return {'success': False, 'error': 'Access token not available'}

            # Decode base64 data
            import base64
            import io

            try:
                file_bytes = base64.b64decode(file_data)
            except Exception:
                return {'success': False, 'error': 'Invalid base64 data'}

            # Upload to WeChat
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/media/upload?access_token={access_token}&type={media_type}'

            files = {'media': (filename or 'file', io.BytesIO(file_bytes))}
            response = requests.post(api_url, files=files, timeout=30)
            result = response.json()

            if result.get('media_id'):
                return {
                    'success': True,
                    'media_id': result['media_id'],
                    'created_at': result.get('created_at'),
                }
            else:
                return {
                    'success': False,
                    'error': result.get('errmsg', 'Unknown error'),
                }

        except Exception as e:
            _logger.error('Upload media error: %s', e)
            return {'success': False, 'error': str(e)}