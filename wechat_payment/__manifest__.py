# -*- coding: utf-8 -*-
{
    'name': 'WeChat Payment',
    'version': '18.0.1.0.0',
    'depends': ['wechat_base', 'payment'],
    'category': 'Payment',
    'summary': '微信支付集成模块',
    'description': """
WeChat Payment Module for Odoo
===============================
集成微信支付功能，支持JSAPI、Native二维码、H5支付、APP支付等场景。

Features:
- JSAPI支付 (微信公众号内支付)
- Native二维码支付 (生成支付二维码)
- H5支付 (手机浏览器支付)
- APP支付 (移动应用支付)
- 退款处理
- 支付通知回调
    """,
    'author': 'WeChat Team',
    'website': 'https://github.com/yourname/odoo-wechat',
    'license': 'LGPL-3',
    'auto_install': False,
    'data': [
        'security/payment_wechat_security.xml',
        'views/payment_provider_form.xml',
        'views/payment_transaction_form.xml',
        'views/account_journal_form.xml',
    ],
    'installable': True,
    'application': True,
}