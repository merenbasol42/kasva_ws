"""
Kullanıcıya gösterilecek iletiler. Metin değil, kodu ve değerleri taşınır:

    {'code': 'runner.going', 'values': {'point': 'A'}}

Metinler arayüzün dil dosyalarındadır (kasva_gateway/web/lang). Bir değer de ileti
olabilir: görevin neden durduğu gibi. ROS'ta string alanlarda JSON olarak gider.
"""

import json


def message(code, **values):
    return {'code': code, 'values': values}


def to_json(content):
    return json.dumps(content, ensure_ascii=False)


def describe(content):
    """Günlükte ve terminalde görünen hali: runner.going (point: A)."""
    values = ', '.join(
        f'{name}: {describe(value) if isinstance(value, dict) else value}'
        for name, value in content['values'].items())
    return f"{content['code']} ({values})" if values else content['code']


class CodedError(Exception):
    """Nedeni kullanıcıya gösterilecek hata."""

    def __init__(self, code, **values):
        self.message = message(code, **values)
        super().__init__(describe(self.message))
