# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import uuid
import io
import base64

from odoo import fields, models
from odoo.http import request
from odoo import SUPERUSER_ID

from wechatpy.oauth import WeChatOAuth

logger = logging.getLogger(__name__)


class WechatLoginController(http.Controller):
    """微信 OAuth 登录和 PC 扫码登录控制器"""

    # ------------------------------------------------------------------
    # 路由1：发起 OAuth 授权
    # GET /wechat/login/auth?redirect_url=...&company_id=...
    # ------------------------------------------------------------------
    @http.route('/wechat/login/auth', type='http', auth='public', website=True)
    def auth(self, **kwargs):
        """
        用户点击微信登录 → 重定向到微信授权页面
        """
        redirect_url = kwargs.get('redirect_url', '/web')
        company_id = kwargs.get('company_id')

        app_id, app_secret = self._get_wechat_creds(company_id)
        if not app_id or not app_secret:
            logger.warning("微信登录失败：未配置 AppID 或 AppSecret (company_id=%s)", company_id)
            return request.not_found()

        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
        callback_url = f"{base_url}/wechat/login/callback"

        scope = request.env['ir.config_parameter'].sudo().get_param(
            'wechat_login.scope', 'snsapi_userinfo'
        )

        oauth = WeChatOAuth(app_id, app_secret, callback_url, scope=scope)
        state = self._generate_state(redirect_url, company_id)
        authorize_url = oauth.get_authorize_url(state=state)

        logger.info("微信OAuth授权跳转: app_id=%s, state[:20]=%s", app_id, state[:20])
        return request.redirect(authorize_url)

    # ------------------------------------------------------------------
    # 路由2：OAuth 授权回调
    # GET /wechat/login/callback?code=xxx&state=yyy
    # ------------------------------------------------------------------
    @http.route('/wechat/login/callback', type='http', auth='public', website=True)
    def callback(self, **kwargs):
        """
        微信授权后回调此地址，换取 access_token 并登录
        """
        code = kwargs.get('code')
        state = kwargs.get('state', '')

        if not code:
            logger.warning("微信登录回调：缺少 code 参数")
            return request.redirect('/web/login?error=wechat_no_code')

        redirect_url, company_id, _csrf = self._parse_state(state)
        if not redirect_url:
            redirect_url = '/web'

        app_id, app_secret = self._get_wechat_creds(company_id)

        try:
            oauth = WeChatOAuth(app_id, app_secret, '', scope='snsapi_userinfo')
            token_data = oauth.fetch_access_token(code)
            openid = token_data.get('openid')
            unionid = token_data.get('unionid')
            logger.info("微信OAuth回调成功: openid=%s, unionid=%s", openid, unionid)
        except Exception as e:
            logger.error("微信OAuth换取Token失败: %s", e)
            return request.redirect('/web/login?error=wechat_token_failed')

        # 获取用户信息
        try:
            user_info = oauth.get_user_info()
            user_info['openid'] = openid
            user_info['unionid'] = unionid
        except Exception:
            user_info = {'openid': openid, 'unionid': unionid}

        # 查找或创建用户
        user = self._find_or_create_user(openid, unionid, user_info, company_id)

        if not user:
            logger.warning("微信登录失败：无法创建/找到用户 openid=%s", openid)
            return request.redirect('/web/login?error=wechat_user_not_found')

        self._do_login(user)

        auto_redirect = request.env['ir.config_parameter'].sudo().get_param(
            'wechat_login.auto_redirect', 'False'
        )
        if auto_redirect in ('True', '1', 'true'):
            return request.redirect(redirect_url)
        return request.render('wechat_login.login_success', {
            'user': user,
            'redirect_url': redirect_url,
        })

    # ------------------------------------------------------------------
    # 路由3：PC 端扫码登录 - 显示二维码
    # GET /wechat/login/qr
    # ------------------------------------------------------------------
    @http.route('/wechat/login/qr', type='http', auth='public', website=True, sitemap=False)
    def qr_login_page(self, **kwargs):
        """
        PC 端访问此路由，显示扫码登录页面
        """
        redirect_url = kwargs.get('redirect_url', '/web')
        company_id = kwargs.get('company_id')

        session_record = self._create_qr_session(redirect_url, company_id)

        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
        qr_url = f"{base_url}/wechat/login/qr/{session_record.state_token}"

        page_title = request.env['ir.config_parameter'].sudo().get_param(
            'wechat_login.qr_page_title', '使用微信登录 Odoo'
        )

        return request.render('wechat_login.qr_page', {
            'qr_url': qr_url,
            'state': session_record.state_token,
            'session_id': session_record.id,
            'page_title': page_title,
            'expire_seconds': session_record.exire_seconds,
        })

    # ------------------------------------------------------------------
    # 路由4：扫码后触发（微信内置浏览器打开）
    # GET /wechat/login/qr/<state_token>
    # ------------------------------------------------------------------
    @http.route('/wechat/login/qr/<path:state_token>', type='http', auth='public', website=True)
    def qr_scan_redirect(self, state_token, **kwargs):
        """
        微信扫二维码后，内置浏览器打开此 URL
        查找对应 QR session，更新状态为 scanned，显示确认页面
        """
        session_obj = request.env['wechat.login.qr.session']

        session = session_obj.sudo().search([
            ('state_token', '=', state_token),
        ], limit=1)

        if not session:
            return request.render('wechat_login.qr_error', {
                'message': '二维码已失效，请刷新页面重新扫码',
            })

        if session.state in ('expired', 'confirmed', 'used'):
            return request.render('wechat_login.qr_error', {
                'message': '此二维码已%s，请重新扫码' % (
                    '过期' if session.state == 'expired' else '已使用'
                ),
            })

        openid = kwargs.get('openid', '')
        partner = request.env['res.partner'].sudo()
        if openid:
            partner = partner.search([('wechat_openid', '=', openid)], limit=1)

        session.sudo().write({
            'state': 'scanned',
            'scan_partner_id': partner.id if partner else False,
            'scan_time': fields.Datetime.now(),
        })

        logger.info("二维码已被扫描: state_token=%s, partner=%s",
                    state_token, partner.name if partner else 'anonymous')

        return request.render('wechat_login.qr_confirm', {
            'session': session,
            'state': state_token,
        })

    # ------------------------------------------------------------------
    # 路由5：确认登录（微信端点击确认按钮）
    # POST /wechat/login/qr/confirm
    # ------------------------------------------------------------------
    @http.route('/wechat/login/qr/confirm', type='http', auth='public', website=True)
    def qr_confirm(self, **kwargs):
        """
        用户在微信内点击「确认登录」
        将 QR session 状态改为 confirmed
        """
        state_token = kwargs.get('state')
        if not state_token:
            return request.redirect('/web/login?error=qr_no_state')

        session_obj = request.env['wechat.login.qr.session']
        session = session_obj.sudo().search([
            ('state_token', '=', state_token),
            ('state', '=', 'scanned'),
        ], limit=1)

        if not session:
            return request.redirect('/web/login?error=qr_invalid')

        openid = kwargs.get('openid', '')
        unionid = kwargs.get('unionid', '')
        user_info = {
            'openid': openid,
            'unionid': unionid,
            'nickname': kwargs.get('nickname', ''),
            'headimgurl': kwargs.get('headimgurl', ''),
        }

        user = self._find_or_create_user(
            openid, unionid, user_info,
            session.company_id.id if session.company_id else None,
        )

        if user:
            session.write({
                'state': 'confirmed',
                'confirm_user_id': user.id,
                'confirm_time': fields.Datetime.now(),
            })
            self._do_login(user)
            logger.info("扫码登录确认成功: user=%s", user.name)
        else:
            logger.warning("扫码登录确认失败: 找不到用户 openid=%s", openid)

        return request.render('wechat_login.login_success', {
            'user': user,
            'redirect_url': session.redirect_url or '/web',
        })

    # ------------------------------------------------------------------
    # 路由6：PC 端轮询扫码状态
    # GET /wechat/login/qr/poll
    # ------------------------------------------------------------------
    @http.route('/wechat/login/qr/poll', type='json', auth='public', website=True)
    def qr_poll(self, session_id=None, state=None, **kwargs):
        """
        PC 端 JS 轮询，查询扫码状态
        """
        session_obj = request.env['wechat.login.qr.session']

        if session_id:
            session = session_obj.sudo().browse(int(session_id))
        elif state:
            session = session_obj.sudo().search([('state_token', '=', state)], limit=1)
        else:
            return {'state': 'error', 'message': '缺少 session 参数'}

        if not session.exists():
            return {'state': 'expired', 'message': '会话不存在'}

        # 检查过期
        if session.state == 'pending' and session.expire_time and session.expire_time <= fields.Datetime.now():
            session.write({'state': 'expired'})
            return {'state': 'expired', 'message': '二维码已过期'}

        if session.state == 'confirmed':
            return {
                'state': 'confirmed',
                'user_id': session.confirm_user_id.id if session.confirm_user_id else None,
                'redirect_url': session.redirect_url or '/web',
            }

        return {
            'state': session.state,
            'scan_partner': session.scan_partner_id.name if session.scan_partner_id else None,
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _get_wechat_creds(self, company_id=None):
        """获取微信 AppID 和 AppSecret"""
        if company_id:
            try:
                company = request.env['res.company'].sudo().browse(int(company_id))
                if company.wechat_app_id:
                    return company.wechat_app_id, company.wechat_app_secret
            except Exception:
                pass

        # 从 OAuth provider 查找
        provider = request.env['auth.oauth.provider'].sudo().search([
            ('client_id', '!=', False),
            '|', ('client_secret', '!=', False),
            ('enabled', '=', True),
        ], limit=1)
        if provider:
            return provider.client_id, provider.client_secret or ''

        app_id = request.env['ir.config_parameter'].sudo().get_param('wechat_login.app_id')
        app_secret = request.env['ir.config_parameter'].sudo().get_param('wechat_login.app_secret')
        return app_id, app_secret

    def _generate_state(self, redirect_url, company_id=None):
        """生成带 CSRF token 的 state 参数"""
        csrf = uuid.uuid4().hex
        state = "%s|%s|%s" % (
            redirect_url.replace('|', '%7C'),
            company_id or '',
            csrf,
        )
        request.session['wechat_oauth_state'] = csrf
        return state

    def _parse_state(self, state):
        """解析 state 参数，校验 CSRF"""
        try:
            parts = state.split('|')
            redirect_url = parts[0].replace('%7C', '|') if len(parts) > 0 else '/web'
            company_id = parts[1] if len(parts) > 1 else None
            csrf = parts[2] if len(parts) > 2 else ''

            saved = request.session.get('wechat_oauth_state')
            if saved and saved != csrf:
                logger.warning("CSRF校验失败: expected=%s, got=%s", saved, csrf)
                return '/web', company_id, ''
            return redirect_url, company_id, csrf
        except Exception:
            return '/web', None, ''

    def _create_qr_session(self, redirect_url, company_id=None):
        """创建扫码登录会话"""
        import qrcode
        from datetime import timedelta

        expire_seconds = int(request.env['ir.config_parameter'].sudo().get_param(
            'wechat_login.qr_expire_seconds', '300'
        ))
        expire_time = fields.Datetime.now() + timedelta(seconds=expire_seconds)
        state_token = uuid.uuid4().hex

        session_obj = request.env['wechat.login.qr.session'].sudo()

        # 清理同公司的旧会话
        domain = [('state', '=', 'pending')]
        if company_id:
            domain.append(('company_id', '=', int(company_id)))
        session_obj.search(domain).unlink()

        session = session_obj.create({
            'state_token': state_token,
            'redirect_url': redirect_url or '/web',
            'company_id': company_id,
            'state': 'pending',
            'expire_seconds': expire_seconds,
            'expire_time': expire_time,
        })
        return session

    def _find_or_create_user(self, openid, unionid, user_info, company_id=None):
        """
        根据微信 openid/unionid 查找或创建 Odoo 用户
        策略：
        1. 按 unionid 查找（开放平台唯一标识）
        2. 按 openid 查找
        3. 开启自动绑定时，按邮箱/手机匹配
        4. 否则创建新 partner（不自动创建 login 用户）
        """
        partner_obj = request.env['res.partner'].sudo()
        user_obj = request.env['res.users'].sudo()

        # 构建查找域
        domain = []
        if unionid:
            domain += ['|', ('wechat_unionid', '=', unionid), ('wechat_unionid', '=', False)]
        if openid:
            domain += ['|', ('wechat_openid', '=', openid), ('wechat_openid', '=', False)]

        partner = partner_obj.search(domain, limit=1) if domain else partner_obj

        auto_bind = request.env['ir.config_parameter'].sudo().get_param('wechat_login.auto_bind')
        bind_partner = None

        if not partner and auto_bind in ('True', '1', 'true'):
            # 尝试邮箱或手机匹配
            email = user_info.get('email')
            phone = user_info.get('phone')
            bind_domain = []
            if email:
                bind_domain.append(('email', '=', email))
            if phone:
                bind_domain.append(('phone', '=', phone))
            if bind_domain:
                bind_partner = partner_obj.search(bind_domain, limit=1)
                if bind_partner:
                    bind_partner.write({
                        'wechat_openid': openid,
                        'wechat_unionid': unionid,
                    })
                    partner = bind_partner

        if not partner:
            # 创建新 partner
            partner = partner_obj.create({
                'name': user_info.get('nickname') or '微信用户',
                'wechat_openid': openid,
                'wechat_unionid': unionid,
                'wechat_subscribe': 'subscribed',
                'wechat_nickname': user_info.get('nickname', ''),
                'wechat_headimg': user_info.get('headimgurl', ''),
                'company_id': company_id,
            })

        # 获取关联的 user
        user = user_obj.search([('partner_id', '=', partner.id)], limit=1)
        return user

    def _do_login(self, user):
        """
        执行 Odoo 登录
        使用 request.session.authenticate 完成登录会话
        """
        try:
            uid = request.session.authenticate(
                request.env.cr.dbname,
                user.login,
                '',
            )
            if uid:
                request.uid = uid
                logger.info("微信登录成功: uid=%s login=%s", uid, user.login)
            return uid
        except Exception as e:
            logger.error("微信登录会话创建失败: %s", e)
            return None


# Import http for route decorators
from odoo import http