from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.urls import reverse


class PageElements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class PageLoadingTests(SimpleTestCase):
    def test_public_pages_and_assets(self):
        pages = ('index', 'shop', 'lodging', 'lessons', 'rentals', 'club',
                 'facilities', 'trips', 'spot', 'restaurant', 'contact')
        for page in pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertEqual(response.status_code, 200)
                elements = PageElements(response.content.decode()).elements
                scripts = [attrs for tag, attrs in elements if tag == 'script' and 'src' in attrs]
                self.assertFalse(any('jquery' in attrs['src'] for attrs in scripts))
                local_scripts = [attrs for attrs in scripts if attrs['src'].startswith(settings.STATIC_URL)]
                self.assertTrue(all('defer' in attrs for attrs in local_scripts))
                has_video = any('glightbox' in attrs.get('class', '').split() for _, attrs in elements)
                self.assertEqual(has_video, any('glightbox.min.js' in attrs['src'] for attrs in scripts))
                for tag, attrs in elements:
                    for key in ('src', 'href'):
                        value = attrs.get(key, '')
                        if value.startswith(settings.STATIC_URL):
                            self.assertIsNotNone(finders.find(value[len(settings.STATIC_URL):]), value)
                    self.assertNotEqual(attrs.get('id'), 'preloader')
                    if tag == 'img':
                        self.assertIn('width', attrs)
                        self.assertIn('height', attrs)
                    if tag == 'iframe':
                        self.assertEqual(attrs.get('loading'), 'lazy')

    def test_css_backgrounds_exist(self):
        import re
        css = Path(finders.find('machete/assets/css/style.css'))
        for reference in re.findall(r'url\("([^\"]+)"\)', css.read_text()):
            self.assertTrue((css.parent / reference).is_file(), reference)
