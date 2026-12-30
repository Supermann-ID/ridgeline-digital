#!/usr/bin/env python3
"""Check the public company directory contract; optionally verify an HTTP copy with --url."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen
import argparse
import json
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://ridgelinedigitalllc.com/'
PRODUCTS = {
    'Winning Meals': 'https://winningmeals.com/',
    'SunSizer': 'https://getsunsizer.com/',
    'DermDecode': 'https://dermdecode.com/',
    'Best Boise Cleaners': 'https://bestboisecleaners.com/',
    'Idaho Falls Hood Cleaning': 'https://idahofallshoodcleaning.com/',
    'Sunday School Games': 'https://funsundayschool.ridgelinedigitalllc.com/',
}
SUPPORT_LINKS = {
    'mailto:support@winningmeals.com',
    'https://winningmeals.com/support.html',
    'https://winningmeals.com/privacy.html',
    'mailto:seth@ridgelinedigitalllc.com',
}

class Portfolio(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = []
        self.ids = []
        self.headings = []
        self.meta = {}
        self.canonical = None
        self.main_count = 0
        self.nav_count = 0
        self.article_count = 0
        self.in_article = False
        self.article = None
        self.articles = []
        self.active = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag == 'meta':
            self.meta[attrs.get('property', attrs.get('name'))] = attrs.get('content')
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs.get('href')
        if tag == 'main': self.main_count += 1
        if tag == 'nav': self.nav_count += 1
        if tag == 'article':
            self.article_count += 1
            self.article = {'hrefs': [], 'title': '', 'description': ''}
            self.in_article = True
        if tag == 'a':
            self.anchors.append(attrs['href'])
            if self.in_article: self.article['hrefs'].append(attrs['href'])
        if re.fullmatch(r'h[1-6]', tag):
            self.headings.append(int(tag[1]))
        if self.in_article and tag in ('h4', 'p'):
            self.active = tag
    def handle_data(self, data):
        if self.in_article and self.active:
            self.article['title' if self.active == 'h4' else 'description'] += data
    def handle_endtag(self, tag):
        if tag == self.active: self.active = None
        if tag == 'article':
            self.articles.append(self.article)
            self.in_article = False


def verify(html, sitemap, robots, jpeg):
    p = Portfolio(); p.feed(html)
    assert p.main_count == 1 and p.nav_count == 1
    assert p.headings[0] == 1 and p.headings.count(1) == 1
    assert all(b <= a + 1 for a, b in zip(p.headings, p.headings[1:])), p.headings
    assert len(p.ids) == len(set(p.ids))
    assert all(a[1:] in p.ids for a in p.anchors if a.startswith('#'))
    expected = set(PRODUCTS.values()) | SUPPORT_LINKS
    assert {a for a in p.anchors if not a.startswith('#')} == expected
    assert p.article_count == 9
    by_name = {a['title']: a for a in p.articles}
    for name, url in PRODUCTS.items():
        assert by_name[name]['hrefs'] == [url], name
    for name in ['Docutriage', 'MileageTracker', 'Mixtape']:
        assert by_name[name]['hrefs'] == [], name
    assert 'in development' in by_name['Docutriage']['description']
    assert 'not a cleaning company' in by_name['Best Boise Cleaners']['description']
    assert 'not a cleaning contractor' in by_name['Idaho Falls Hood Cleaning']['description']
    assert 'not medical advice' in by_name['DermDecode']['description']
    assert 'not an engineered design' in by_name['SunSizer']['description']
    assert 'Business Associate Agreement review before handling protected health information in production workflows.' in html
    assert 'HIPAA-certified' not in html and 'https://docutriage.com' not in html
    assert p.canonical == SITE and p.meta['og:url'] == SITE
    assert p.meta['description'] == p.meta['og:description'] == p.meta['twitter:description']
    assert p.meta['og:image'] == p.meta['twitter:image'] == SITE+'assets/social-card.jpg'
    assert p.meta['og:image:width'] == '1200' and p.meta['og:image:height'] == '630'
    assert jpeg.startswith(b'\xff\xd8') and len(jpeg) < 200000
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])['@graph']
    org = next(n for n in graph if n['@type'] == 'Organization')
    assert org['name'] == 'Ridgeline Digital LLC' and org['email'] == 'seth@ridgelinedigitalllc.com'
    directory = next(n for n in graph if n['@type'] == 'ItemList')
    assert directory['numberOfItems'] == 6
    assert [e['position'] for e in directory['itemListElement']] == list(range(1, 7))
    assert {e['item']['name']: e['item']['url'] for e in directory['itemListElement']} == PRODUCTS
    for e in directory['itemListElement']:
        item = e['item']
        assert item['publisher'] == {'@id': org['@id']}
        assert item['description'] == by_name[item['name']]['description']
        assert item['@type'] == ('WebSite' if item['name'] in ('Best Boise Cleaners', 'Idaho Falls Hood Cleaning') else 'WebApplication')
    assert 'sameAs' not in json.dumps(graph)
    tree = ET.fromstring(sitemap)
    assert [n.text for n in tree.findall('.//{*}loc')] == [SITE]
    assert f'Sitemap: {SITE}sitemap.xml' in robots
    print('PASS: nine cards, six exact public product links, private projects unlinked, source-consistent metadata/schema, navigation/heading hierarchy, privacy, sitemap, social image and preserved support')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', help='Optional local or intended public endpoint, e.g. http://127.0.0.1:48378/')
    url = ap.parse_args().url
    if url:
        assert url in ('http://127.0.0.1:48378/', SITE), 'Only the intended site or loopback fixture is allowed'
        def read(path):
            with urlopen(url+path, timeout=12) as r:
                assert r.status == 200, path
                return r.read(250000)
        verify(read('').decode(), read('sitemap.xml').decode(), read('robots.txt').decode(), read('assets/social-card.jpg'))
    else:
        assert (ROOT/'CNAME').read_text().strip() == SITE.removeprefix('https://').rstrip('/')
        verify((ROOT/'index.html').read_text(), (ROOT/'sitemap.xml').read_text(), (ROOT/'robots.txt').read_text(), (ROOT/'assets/social-card.jpg').read_bytes())

if __name__ == '__main__': main()
