# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'WeChat Login 微信扫码登录',
    'version': '18.0.1.0.0',
    'depends': ['wechat_base', 'auth_oauth'],
    'category': 'Authentication',
    'summary': '微信 OAuth 登录与 PC 端扫码登录',
    'author': 'Odoo WeChat Team',
    'website': 'https://github.com/odoo-wechat/odoo-wechat',
    'license': 'LGPL-3',
    'auto_install': False,
    'data': [
        'security/wechat_login_security.xml',
        'data/cron_cleanup.xml',
        'views/res_config_settings_form.xml',
        'views/wechat_qr_session_list.xml',
        'views/main.xml',
        'views/auth_oauth_provider_form.xml',
    ],
    'installable': True,
    'application': False,
}