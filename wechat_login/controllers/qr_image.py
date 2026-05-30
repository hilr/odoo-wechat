# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

"""
QR Code Image Controller
生成二维码图片的动态路由
"""

import io
import urllib.parse

from odoo import http
from odoo.http import request


class WechatQRController(http.Controller):
    """动态生成二维码图片"""

    @http.route('/wechat/login/qr/image', type='http', auth='public')
    def qr_image(self, url=None, size=250, **kwargs):
        """
        根据 URL 生成二维码图片
        :param url: 要编码的内容（URL）
        :param size: 图片尺寸（像素）
        :return: PNG 图片
        """
        if not url:
            return request.not_found()

        # URL decode
        url = urllib.parse.unquote(url)

        try:
            import qrcode
        except ImportError:
            # 如果没有 qrcode，返回占位图
            return request.make_response(
                b'\x89PNG\r\n' + b'\x1a\n' + b'\x00' * 100,
                [('Content-Type', 'image/png')]
            )

        img = qrcode.make(url, box_size=10)
        img = img.make_image().resize((int(size), int(size)))

        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()

        return request.make_response(
            img_bytes,
            [
                ('Content-Type', 'image/png'),
                ('Cache-Control', 'no-cache, no-store, must-revalidate'),
                ('Pragma', 'no-cache'),
                ('Expires', '0'),
            ]
        )