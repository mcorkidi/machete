from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ClickWhatsApp, Contact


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


class StatsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('staff', is_staff=True)
        cls.member = get_user_model().objects.create_user('member')
        cls.now = timezone.now()
        for days, country, source in ((1, 'PA', 'lessons'), (7, 'PA', 'index'),
                                      (8, 'US', 'index'), (30, 'US', 'index'),
                                      (31, 'DE', 'rentals'), (365, 'DE', 'rentals'),
                                      (366, 'FR', 'club'), (-1, 'FR', 'club')):
            click = ClickWhatsApp.objects.create(country=country, from_site=source)
            ClickWhatsApp.objects.filter(pk=click.pk).update(created_at=cls.now - timedelta(days=days))
        Contact.objects.create(name='Private Contact', email='private@example.com', unsubscribed=True)

    def get_stats(self, **params):
        with patch('machete.views.timezone.now', return_value=self.now):
            return self.client.get(reverse('stats'), params)

    def test_staff_only(self):
        for user in (None, self.member):
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                response = self.get_stats()
                self.assertRedirects(response, reverse('admin:login') + '?next=' + reverse('stats'), fetch_redirect_response=False)
                self.assertNotContains(response, 'private@example.com', status_code=302)
        self.client.force_login(self.staff)
        response = self.get_stats()
        self.assertContains(response, 'private@example.com')
        self.assertContains(response, 'Unsubscribed')
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_period_boundaries_and_independent_filters(self):
        self.client.force_login(self.staff)
        for period, total in (('week', 2), ('month', 4), ('year', 6)):
            with self.subTest(period=period):
                response = self.get_stats(country_period=period, source_period='week')
                self.assertEqual(response.context['country_chart']['total'], total)
                self.assertEqual(response.context['source_chart']['total'], 2)
                response = self.get_stats(country_period='week', source_period=period)
                self.assertEqual(response.context['source_chart']['total'], total)
                self.assertEqual(response.context['country_chart']['total'], 2)
        response = self.get_stats(country_period='month', source_period='year')
        countries = {row['label']: row['count'] for row in response.context['country_chart']['segments']}
        sources = {row['label']: row['count'] for row in response.context['source_chart']['segments']}
        self.assertEqual(countries, {'PA': 2, 'US': 2})
        self.assertEqual(sources, {'index': 3, 'lessons': 1, 'rentals': 2})

    def test_invalid_periods_and_empty_charts(self):
        self.client.force_login(self.staff)
        ClickWhatsApp.objects.all().delete()
        response = self.get_stats(country_period='invalid', source_period='')
        self.assertEqual(response.context['country_period'], 'month')
        self.assertEqual(response.context['source_period'], 'month')
        self.assertContains(response, 'No clicks recorded in this timeframe.', count=2)
        self.assertNotContains(response, 'conic-gradient(')

    def test_contact_pagination_and_escaped_labels(self):
        self.client.force_login(self.staff)
        Contact.objects.bulk_create([Contact(email=f'contact{i}@example.com') for i in range(51)])
        ClickWhatsApp.objects.create(country='<script>alert(1)</script>', from_site='')
        response = self.client.get(reverse('stats'), {'country_period': 'week', 'source_period': 'year'})
        self.assertEqual(len(response.context['contacts']), 50)
        self.assertContains(response, 'country_period=week&amp;source_period=year&amp;page=2')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertContains(response, 'Unknown')
        response = self.get_stats(page='2')
        self.assertEqual(len(response.context['contacts']), 2)
        response = self.get_stats(page='invalid')
        self.assertEqual(response.context['contacts'].number, 1)
