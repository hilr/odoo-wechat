# -*- coding: utf-8 -*-

import logging
from datetime import datetime, timedelta

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

try:
    from wechatpy import WeChatClient
    from wechatpy.exceptions import WeChatClientException
except ImportError:
    _logger.warning('wechatpy is not installed. Please install it with: pip install wechatpy')
    WeChatClient = None
    WeChatClientException = Exception


class WechatRequestMixin(models.AbstractModel):
    """Mixin for WeChat API requests with token auto-refresh capability.

    Subclasses should inherit this mixin to get automatic access token management
    and retry logic for expired tokens.
    """
    _name = 'wechat.request.mixin'
    _description = 'WeChat Request Mixin'

    # Error codes that indicate token has expired
    TOKEN_EXPIRED_CODES = (40001, 42001)

    @api.model
    def _get_config_param(self, key, default=None):
        """Get configuration parameter from ir.config.parameters."""
        return self.env['ir.config_parameter'].sudo().get_param(key, default)

    @api.model
    def _set_config_param(self, key, value):
        """Set configuration parameter in ir.config.parameters."""
        self.env['ir.config_parameter'].sudo().set_param(key, value)

    @api.model
    def _get_access_token(self, company_id):
        """Get access token for company, with automatic refresh if expired.

        Token is cached in ir.config_parameter with key 'wechat.access_token.{company_id}'.
        The cache TTL is configured via 'wechat.token.cache_ttl' parameter (default 2 hours).

        :param company_id: int or browse record of res.company
        :return: str access token
        :raises: UserError if token cannot be obtained
        """
        if WeChatClient is None:
            raise UserError('wechatpy库未安装。请运行: pip install wechatpy')

        if isinstance(company_id, (int, float)):
            company = self.env['res.company'].browse(int(company_id))
        else:
            company = company_id

        if not company.wechat_app_id or not company.wechat_app_secret:
            raise UserError(f'公司 {company.name} 的AppID或AppSecret未配置')

        cache_key = f'wechat.access_token.{company.id}'
        cache_ttl = int(self._get_config_param('wechat.token.cache_ttl', '7200'))

        # Check cached token
        cached_token = self._get_config_param(cache_key)
        if cached_token:
            expire_time = self._get_config_param(f'{cache_key}.expire')
            if expire_time:
                try:
                    expire_dt = datetime.fromisoformat(expire_time)
                    if datetime.now() < expire_dt:
                        _logger.debug('Using cached access token for company %s', company.id)
                        return cached_token
                except (ValueError, TypeError):
                    pass

        # Fetch new token using wechatpy
        _logger.info('Fetching new access token for company %s', company.id)
        try:
            client = WeChatClient(company.wechat_app_id, company.wechat_app_secret)
            # Use the client to fetch token - this internally calls the API
            token_result = client.token.fetch_access_token()
            token = token_result.get('access_token')

            if not token:
                raise UserError('获取Access Token失败: 无效的响应')

            # Calculate expiration time
            expires_in = token_result.get('expires_in', 7200)
            expire_dt = datetime.now() + timedelta(seconds=int(expires_in) - 300)  # 5 min buffer

            # Cache token
            self._set_config_param(cache_key, token)
            self._set_config_param(f'{cache_key}.expire', expire_dt.isoformat())

            # Also update company record
            company.sudo().write({
                'wechat_access_token': token,
                'wechat_token_expire': expire_dt,
            })

            return token

        except WeChatClientException as e:
            _logger.error('Failed to get access token: %s', str(e))
            raise UserError(f'获取Access Token失败: {str(e)}')
        except Exception as e:
            _logger.error('Unexpected error getting access token: %s', str(e))
            raise UserError(f'获取Access Token失败: {str(e)}')

    @api.model
    def _invalidate_token(self, company_id):
        """Invalidate cached token for company.

        Call this method when you know the token has been invalidated,
        such as after calling the WeChat API that resets the token.
        """
        if isinstance(company_id, (int, float)):
            company_id = int(company_id)

        cache_key = f'wechat.access_token.{company_id}'
        self._set_config_param(cache_key, False)
        self._set_config_param(f'{cache_key}.expire', False)

        # Clear company record
        company = self.env['res.company'].browse(company_id)
        company.sudo().write({
            'wechat_access_token': False,
            'wechat_token_expire': False,
        })

    @api.model
    def _call_with_retry(self, company_id, func, *args, **kwargs):
        """Execute API call with automatic token refresh on expiration.

        :param company_id: company ID
        :param func: callable that makes the API call
        :return: result of func
        """
        retry_count = int(self._get_config_param('wechat.api.retry_count', '2'))

        for attempt in range(retry_count + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_code = self._extract_error_code(e)
                if error_code in self.TOKEN_EXPIRED_CODES and attempt < retry_count:
                    _logger.warning('Token expired (code %s), refreshing and retrying...', error_code)
                    self._invalidate_token(company_id)
                    self._get_access_token(company_id)  # This will cache the new token
                else:
                    raise

    @api.model
    def _extract_error_code(self, exception):
        """Extract WeChat error code from exception.

        :param exception: the exception object
        :return: int error code or None
        """
        if hasattr(exception, 'errcode'):
            return exception.errcode
        if hasattr(exception, 'error_code'):
            return exception.error_code
        if isinstance(exception, dict):
            return exception.get('errcode')
        if isinstance(exception, str):
            # Try to parse from JSON-like string
            import re
            match = re.search(r'"errcode"\s*:\s*(\d+)', str(exception))
            if match:
                return int(match.group(1))
        return None

    @api.model
    def wechat_get(self, company_id, url, params=None, **kwargs):
        """Make GET request to WeChat API with token management.

        :param company_id: company ID
        :param url: full URL or path for GET request
        :param params: dict of query parameters
        :return: response JSON as dict
        """
        token = self._get_access_token(company_id)

        # Build full URL with token
        if '?' in url:
            full_url = f'{url}&access_token={token}'
        else:
            full_url = f'{url}?access_token={token}'

        import requests
        try:
            response = requests.get(full_url, params=params, timeout=30, **kwargs)
            result = response.json()

            # Check for errors
            if result.get('errcode') and result['errcode'] != 0:
                error_code = result['errcode']
                if error_code in self.TOKEN_EXPIRED_CODES:
                    self._invalidate_token(company_id)
                    # Retry with fresh token
                    token = self._get_access_token(company_id)
                    if '?' in url:
                        full_url = f'{url}&access_token={token}'
                    else:
                        full_url = f'{url}?access_token={token}'
                    response = requests.get(full_url, params=params, timeout=30, **kwargs)
                    result = response.json()

            return result

        except requests.RequestException as e:
            _logger.error('WeChat GET request failed: %s', str(e))
            raise UserError(f'请求失败: {str(e)}')

    @api.model
    def wechat_post(self, company_id, url, data=None, json=None, **kwargs):
        """Make POST request to WeChat API with token management.

        :param company_id: company ID
        :param url: full URL or path for POST request
        :param data: form data
        :param json: JSON body
        :return: response JSON as dict
        """
        token = self._get_access_token(company_id)

        # Build full URL with token
        if '?' in url:
            full_url = f'{url}&access_token={token}'
        else:
            full_url = f'{url}?access_token={token}'

        import requests
        try:
            response = requests.post(full_url, data=data, json=json, timeout=30, **kwargs)
            result = response.json()

            # Check for errors
            if result.get('errcode') and result['errcode'] != 0:
                error_code = result['errcode']
                if error_code in self.TOKEN_EXPIRED_CODES:
                    self._invalidate_token(company_id)
                    # Retry with fresh token
                    token = self._get_access_token(company_id)
                    if '?' in url:
                        full_url = f'{url}&access_token={token}'
                    else:
                        full_url = f'{url}?access_token={token}'
                    response = requests.post(full_url, data=data, json=json, timeout=30, **kwargs)
                    result = response.json()

            return result

        except requests.RequestException as e:
            _logger.error('WeChat POST request failed: %s', str(e))
            raise UserError(f'请求失败: {str(e)}')

    @api.model
    def wechat_json(self, company_id, url, method='GET', data=None, json=None, **kwargs):
        """Make HTTP request to WeChat API with token management.

        :param company_id: company ID
        :param url: full URL or path
        :param method: HTTP method (GET/POST/PUT/DELETE)
        :param data: form data
        :param json: JSON body
        :return: response JSON as dict
        """
        token = self._get_access_token(company_id)

        # Build full URL with token
        if '?' in url:
            full_url = f'{url}&access_token={token}'
        else:
            full_url = f'{url}?access_token={token}'

        import requests
        try:
            response = requests.request(method, full_url, data=data, json=json, timeout=30, **kwargs)
            result = response.json()

            # Check for errors
            if result.get('errcode') and result['errcode'] != 0:
                error_code = result['errcode']
                if error_code in self.TOKEN_EXPIRED_CODES:
                    self._invalidate_token(company_id)
                    # Retry with fresh token
                    token = self._get_access_token(company_id)
                    if '?' in url:
                        full_url = f'{url}&access_token={token}'
                    else:
                        full_url = f'{url}?access_token={token}'
                    response = requests.request(method, full_url, data=data, json=json, timeout=30, **kwargs)
                    result = response.json()

            return result

        except requests.RequestException as e:
            _logger.error('WeChat request failed: %s', str(e))
            raise UserError(f'请求失败: {str(e)}')