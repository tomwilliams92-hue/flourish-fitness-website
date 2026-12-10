#!/usr/bin/env python3
"""Builds the parts of the site that search engines and AI tools need to read without running JavaScript.

Reads data/classes.js (made by update_classes.py from Bookwhen) and the class wording (INFO and EXTRA)
from the script in index.html, then writes:
  - index.html: the class cards, "coming up" dates, venue chips and structured data, between the
    <!-- build:NAME --> markers (the page's own script still refreshes them in the browser)
  - pregnancy-pilates/, postnatal-classes/, pilates/, womens-hiit/ (one index.html each)
  - llms.txt and sitemap.xml
Standard library only. Run: /usr/bin/python3 -I build_pages.py
"""
import datetime as dt
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = 'https://flourishfitnesswithamy.com'
BW = 'https://bookwhen.com/flourishfitnesswithamy'
MSG = 'https://ig.me/m/flourishfitnesswithamy'
IG = 'https://www.instagram.com/flourishfitnesswithamy/'
FB = 'https://www.facebook.com/profile.php?id=61575793805490'
VENUES = {'LL22 7BP': 'Yr Hen Ysgol, Abergele', 'LL22 7SH': 'StudiOMG, Water Street, Abergele', 'LL18 6DJ': 'Thryv Fit, Dyserth'}
GROUPS = [('pregnancy', 'During pregnancy', 'From your first trimester to your due date.'),
          ('baby', 'With your baby', 'Bring your baby along, from 6 weeks after birth.'),
          ('you', 'Just for you', 'Baby-free classes: an hour for you.')]
ICON = {'pregnancy': 'pram', 'baby': 'pram', 'you': 'dumbbell', 'special': 'star'}
ORDER = {d: i for i, d in enumerate(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'])}
QUALS = ['Level 3 Personal Trainer', 'Level 3 Pre and Postnatal Specialist', 'Level 3 Pilates Instructor']

try:
    from zoneinfo import ZoneInfo
    LONDON = ZoneInfo('Europe/London')
except Exception:  # no time zone data: fall back to the Mac's clock
    LONDON = None


def now_london():
    return dt.datetime.now(LONDON) if LONDON else dt.datetime.now()


def iso_local(date, hm):
    """2026-12-15 + 10:30 -> 2026-12-15T10:30:00+00:00 (UK time, with the right offset)."""
    d = dt.datetime.fromisoformat(date + 'T' + hm)
    return d.replace(tzinfo=LONDON).isoformat() if LONDON else d.isoformat()


# ---------- reading the source files ----------

def read(path):
    with open(os.path.join(ROOT, path), encoding='utf-8') as f:
        return f.read()


def write(path, text):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    old = None
    if os.path.exists(full):
        with open(full, encoding='utf-8') as f:
            old = f.read()
    if old != text:
        with open(full, 'w', encoding='utf-8') as f:
            f.write(text)
        print('wrote', path)


def load_data():
    t = read('data/classes.js')
    return json.loads(t[t.index('{'):t.rindex('}') + 1])


def _skip(s, i):
    while True:
        while i < len(s) and s[i].isspace():
            i += 1
        if s.startswith('//', i):
            i = s.index('\n', i)
        elif s.startswith('/*', i):
            i = s.index('*/', i) + 2
        else:
            return i


def parse_js(s, i):
    """Reads one JavaScript value (object, array, string, regex, number, true/false/null) starting at s[i]."""
    i = _skip(s, i)
    c = s[i]
    if c == '[':
        out, i = [], i + 1
        while True:
            i = _skip(s, i)
            if s[i] == ']':
                return out, i + 1
            v, i = parse_js(s, i)
            out.append(v)
            i = _skip(s, i)
            if s[i] == ',':
                i += 1
    if c == '{':
        out, i = {}, i + 1
        while True:
            i = _skip(s, i)
            if s[i] == '}':
                return out, i + 1
            m = re.compile(r'[A-Za-z_$][\w$]*|\'[^\']*\'|"[^"]*"').match(s, i)
            key = m.group(0).strip('\'"')
            i = _skip(s, m.end())
            assert s[i] == ':', s[i:i + 40]
            out[key], i = parse_js(s, i + 1)
            i = _skip(s, i)
            if s[i] == ',':
                i += 1
    if c in '\'"':
        j, buf = i + 1, []
        while s[j] != c:
            if s[j] == '\\':
                buf.append({'n': '\n', 't': '\t'}.get(s[j + 1], s[j + 1]))
                j += 2
            else:
                buf.append(s[j])
                j += 1
        return ''.join(buf), j + 1
    if c == '/':
        m = re.compile(r'/((?:\\.|[^/\\\n])+)/([a-z]*)').match(s, i)
        return re.compile(m.group(1), re.I if 'i' in m.group(2) else 0), m.end()
    m = re.compile(r'-?\d+(?:\.\d+)?|true|false|null').match(s, i)
    v = m.group(0)
    return ({'true': True, 'false': False, 'null': None}[v] if v[0].isalpha() else float(v)), m.end()


def js_var(src, name):
    i = src.index('var %s = ' % name) + len('var %s = ' % name)
    return parse_js(src, i)[0]


def between(src, start, end):
    i = src.index(start)
    return src[i:src.index(end, i) + len(end)]


# ---------- ports of the helpers in index.html (keep the two in step) ----------

def esc(s):
    return re.sub(r'[&<>"]', lambda m: {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[m.group(0)], str(s))


def t12(hm):
    h, m = int(hm[:2]), hm[3:5]
    ap = 'pm' if h >= 12 else 'am'
    h = h % 12 or 12
    return '%d%s%s' % (h, '' if m == '00' else '.' + m, ap)


def plus(hm, mins):
    t = int(hm[:2]) * 60 + int(hm[3:5]) + int(mins)
    return '%02d:%02d' % (t // 60 % 24, t % 60)


def money(n):
    return '£' + ('%.2f' % n if n % 1 else '%d' % n)


def fmt_day(iso):
    d = dt.date.fromisoformat(iso)
    return '%s %d %s' % (d.strftime('%A'), d.day, d.strftime('%B'))


class Site:
    def __init__(self):
        self.index = read('index.html')
        script = between(self.index, '<script>\n/* Classes, times', '</script>')
        self.INFO = js_var(script, 'INFO')
        self.EXTRA = js_var(script, 'EXTRA')
        self.D = load_data()
        self.today = now_london().date()
        weekly = [c for c in self.D['classes'] if not c.get('oneOff')]
        have = {c['key'] for c in weekly}
        self.extra = [e for e in self.EXTRA if e['key'] not in have]
        self.all = sorted(weekly + self.extra, key=lambda c: (ORDER.get(c['weekday'], 9), c['start']))
        self.by_key = {c['key']: c for c in self.D['classes']}

    def info(self, c):
        for i in self.INFO:
            if i['m'].search(c['key']):
                return i
        d = (c.get('description') or [''])[0] or ''
        g = 'pregnancy' if re.search('pregnan', d, re.I) else 'baby' if re.search('bab(y|ies)', d, re.I) else 'you'
        return {'g': g, 'tags': [], 'text': d}

    def where(self, c):
        return c.get('where') or VENUES.get(c.get('postcode')) or ', '.join(x for x in [c.get('venue'), c.get('town')] if x)

    def when(self, c):
        return c['weekday'] + 's, ' + t12(c['start']) + (' to ' + t12(plus(c['start'], c['minutes'])) if c.get('minutes') else '')

    def price(self, c):
        if c.get('priceHtml'):
            return c['priceHtml']
        if c.get('free'):
            return 'Free'
        if c.get('payg') is not None:
            return money(c['payg']) + ' <span>' + ('per person' if c.get('oneOff') else 'per class') + (', or book a block' if c.get('block') is not None else '') + '</span>'
        if c.get('block') is not None:
            return 'Block booking <span>pay for the block up front</span>'
        return ''

    @staticmethod
    def ic(n):
        return '<svg class="i" aria-hidden="true"><use href="#i-' + n + '"/></svg>'

    def group(self, c):
        return 'special' if c.get('oneOff') else (c.get('g') or self.info(c)['g'])

    def card(self, c, wide=False, kick=None):
        I, g, ic = self.info(c), self.group(c), self.ic
        tags = list(c.get('tags') or I.get('tags') or []) + list(c.get('tagsExtra') or [])
        desc = c.get('text') or I.get('text') or (c.get('description') or [''])[0] or ''
        if c.get('soldOutAll'):
            foot = '<p class="full"><b>Fully booked</b><a href="' + MSG + '" target="_blank" rel="noopener">Message Amy</a> to join the waiting list.</p>'
        elif c.get('url'):
            foot = '<a class="btn btn-primary btn-book" href="' + esc(c['url']) + '" target="_blank" rel="noopener" aria-label="Book now: ' + esc(c['title']) + '">Book now' + ic('arrow') + '</a>'
        elif c.get('noBook'):
            foot = '<span class="nobook">' + ic('check') + esc(c['noBook']) + '</span>'
        else:
            foot = ''
        meta = ('<ul class="meta"><li>' + ic('clock') + '<span class="when">' + esc(c.get('whenText') or self.when(c)) + '</span></li>'
                + '<li>' + ic('pin') + '<span>' + esc(self.where(c)) + '</span></li>'
                + ('<li>' + ic('users') + '<span>' + ' · '.join(esc(t) for t in tags) + '</span></li>' if tags else '') + '</ul>')
        icon = ICON['special'] if g == 'special' else (c.get('icon') or I.get('icon') or ICON[g])
        return ('<article class="card g-' + g + (' wide' if wide else '') + '">'
                + '<div class="card-band"><span class="ci">' + ic(icon) + '</span><div>' + ('<span class="kick">' + esc(kick) + '</span>' if kick else '') + '<h3>' + esc(c['title']) + '</h3></div></div>'
                + '<div class="card-body">' + meta
                + ('<p class="desc">' + esc(desc) + '</p>' if desc else '')
                + ('<p class="note">' + ic('info') + '<span>' + esc(I['note']) + '</span></p>' if I.get('note') else '')
                + '<div class="card-foot"><p class="price">' + self.price(c) + '</p>' + foot + '</div></div></article>')

    # ---------- dates ----------

    def upcoming(self, keys=None, days=None):
        last = self.today + dt.timedelta(days=days) if days else None
        out = []
        for s in self.D.get('sessions', []):
            d = dt.date.fromisoformat(s['date'])
            if d < self.today or (last and d >= last) or (keys is not None and s['key'] not in keys):
                continue
            out.append(s)
        return sorted(out, key=lambda s: (s['date'], s['start']))

    def special_for(self, c):
        s = next(iter(self.upcoming({c['key']})), None)
        if not s:
            return None
        x = dict(c)
        x.update(whenText=fmt_day(s['date']) + ', ' + t12(s['start']) + (' to ' + t12(plus(s['start'], c['minutes'])) if c.get('minutes') else ''),
                 url=s['url'], soldOutAll=s.get('soldOut'), _session=s)
        return x

    def days_html(self, sessions, stamp=False):
        days, order = {}, []
        for s in sessions:
            if s['date'] not in days:
                days[s['date']] = []
                order.append(s['date'])
            days[s['date']].append(s)
        out = ''
        for d in order:
            out += '<div class="day"><h3>' + fmt_day(d) + '</h3>'
            for s in days[d]:
                c = self.by_key.get(s['key'], {})
                st = ('<span class="pill out">Fully booked</span>' if s.get('soldOut')
                      else '<a class="booklink" href="' + esc(s['url']) + '" target="_blank" rel="noopener">Book' + self.ic('arrow') + '</a>')
                at = ' data-at="' + s['date'] + 'T' + s['start'] + '"' if stamp else ''
                out += ('<div class="sess g-' + (self.group(c) if c else 'you') + '"' + at + '><span class="t">' + t12(s['start']) + '</span><span class="n">' + esc(s['title'])
                        + (' <span class="pill">Special</span>' if c.get('oneOff') else '') + '</span><span class="v">' + esc(self.where(c)) + '</span><span class="s">' + st + '</span></div>')
            out += '</div>'
        return out

    def here(self, postcode):
        lst = [c for c in self.all if c.get('postcode') == postcode]
        if not lst:
            return ''
        return ('<span class="lbl">Classes here</span><div class="chips">'
                + ''.join('<span class="chip g-' + self.group(c) + '">' + esc(c['title']) + '</span>' for c in lst) + '</div>')

    # ---------- the home page ----------

    def groups_html(self):
        html = ''
        for g, name, sub in GROUPS:
            lst = [c for c in self.all if self.group(c) == g]
            if not lst:
                continue
            inner = self.card(lst[0], True) if len(lst) == 1 else (
                '<div class="cards' + (' three' if len(lst) % 3 == 0 else '') + '">' + ''.join(self.card(c) for c in lst) + '</div>')
            html += '<div class="group g-' + g + '"><div class="group-head"><h3>' + name + '</h3><p>' + sub + '</p></div>' + inner + '</div>'
        return html

    def build_index(self):
        s = self.index
        if self.D.get('classes'):
            s = fill(s, 'classes', self.groups_html())
            soon = self.upcoming(days=14)
            s = fill(s, 'coming', self.days_html(soon) if soon else
                     '<p class="loadfail">No dates are on Bookwhen for the next two weeks yet. <a href="' + BW + '" target="_blank" rel="noopener">Check Bookwhen</a> or message Amy.</p>')
            specials = [self.special_for(c) for c in self.D['classes'] if c.get('oneOff')]
            s = fill(s, 'special', ''.join(self.card(x, False, 'Special event') for x in specials if x))
            s = fill(s, 'extras', esc('Also every week, without booking on Bookwhen: ' + ' and '.join(
                e['title'] + ' (' + e['weekday'] + 's, ' + t12(e['start']) + ')' for e in self.extra) + '.') if self.extra else '')
            for pc in VENUES:
                s = fill(s, 'here-' + pc.replace(' ', '-'), self.here(pc))
        s = fill(s, 'jsonld', ld_script(self.home_graph()))
        self.index = s
        write('index.html', s)

    def faqs_home(self):
        return [(strip_tags(q), strip_tags(a)) for q, a in re.findall(r'<div><h3>(.*?)</h3><p>(.*?)</p></div>', between(self.index, '<div class="faq">', '</div>\n  </div>'))]

    def place(self, c):
        name = {'LL22 7SH': 'StudiOMG'}.get(c.get('postcode'), c.get('venue') or self.where(c))
        addr = {'@type': 'PostalAddress', 'addressLocality': c.get('town'), 'postalCode': c.get('postcode'), 'addressCountry': 'GB'}
        if c.get('street'):
            addr['streetAddress'] = c['street']
        return {'@type': 'Place', 'name': name, 'address': {k: v for k, v in addr.items() if v}}

    def home_graph(self):
        biz = SITE + '/#business'
        places, seen = [], set()
        for c in self.D.get('classes', []):
            if c.get('postcode') in VENUES and c['postcode'] not in seen:
                seen.add(c['postcode'])
                places.append(self.place(c))
        return [
            {'@type': 'WebSite', '@id': SITE + '/#website', 'url': SITE + '/', 'name': 'Flourish Fitness with Amy', 'inLanguage': 'en-GB', 'publisher': {'@id': biz}},
            {'@type': 'HealthClub', '@id': biz, 'name': 'Flourish Fitness with Amy', 'url': SITE + '/',
             'image': SITE + '/img/og.jpg', 'logo': SITE + '/img/mark.png',
             'description': 'Pregnancy, postnatal and women\'s fitness classes in Abergele and Dyserth, North Wales, run by Amy, a Level 3 personal trainer and pre and postnatal specialist.',
             'areaServed': ['Abergele', 'Dyserth', 'Rhyl', 'Prestatyn', 'Conwy County', 'Denbighshire'],
             'address': {'@type': 'PostalAddress', 'streetAddress': 'Yr Hen Ysgol, Market Street', 'addressLocality': 'Abergele', 'postalCode': 'LL22 7BP', 'addressCountry': 'GB'},
             'sameAs': [IG, FB, BW], 'founder': {'@id': SITE + '/#amy'}, 'location': places,
             'hasOfferCatalog': {'@type': 'OfferCatalog', 'name': 'Classes', 'itemListElement': [
                 {'@type': 'Offer', 'itemOffered': {'@type': 'Service', 'name': p['name'], 'url': SITE + '/' + p['slug'] + '/', 'description': p['description']}}
                 for p in PAGES]}},
            {'@type': 'Person', '@id': SITE + '/#amy', 'name': 'Amy', 'image': SITE + '/img/amy.jpg',
             'jobTitle': 'Personal trainer and pre and postnatal fitness specialist', 'worksFor': {'@id': biz},
             'hasCredential': [{'@type': 'EducationalOccupationalCredential', 'name': q, 'credentialCategory': 'Level 3 qualification'} for q in QUALS]},
            faq_ld(self.faqs_home(), SITE + '/#faq'),
        ]

    # ---------- the class pages ----------

    def page_classes(self, p):
        """Classes from Bookwhen (or EXTRA) that belong on page p, in timetable order."""
        out = []
        for c in self.all + [c for c in self.D.get('classes', []) if c.get('oneOff')]:
            if re.search(p['match'], c['key']) and not (p.get('exclude') and re.search(p['exclude'], c['key'])):
                out.append(c)
        return out

    def course_ld(self, c, url):
        inst = {'@type': 'CourseInstance', 'courseMode': 'onsite', 'location': self.place(c), 'instructor': {'@id': SITE + '/#amy'}}
        if c.get('oneOff'):
            s = c.get('_session')
            if not s:
                return None
            inst['startDate'] = iso_local(s['date'], s['start'])
            if c.get('minutes'):
                inst['endDate'] = iso_local(s['date'], plus(s['start'], c['minutes']))
        else:
            sched = {'@type': 'Schedule', 'repeatFrequency': 'P1W', 'byDay': 'https://schema.org/' + c['weekday'],
                     'startTime': c['start'], 'scheduleTimezone': 'Europe/London'}
            if c.get('minutes'):
                sched['endTime'] = plus(c['start'], c['minutes'])
            inst['courseSchedule'] = sched
        offers = []
        if c.get('payg') is not None:
            offers.append({'@type': 'Offer', 'name': 'Pay as you go', 'price': '%.2f' % c['payg'], 'priceCurrency': 'GBP', 'category': 'Paid', 'url': c.get('url') or BW})
        elif c.get('blockOnly') and c.get('block') is not None:
            offers.append({'@type': 'Offer', 'name': 'Block booking', 'price': '%.2f' % c['block'], 'priceCurrency': 'GBP', 'category': 'Paid', 'url': c.get('url') or BW})
        I = self.info(c)
        d = {'@type': 'Course', '@id': url + '#course-' + re.sub(r'[^a-z0-9]+', '-', c['key']).strip('-'), 'name': c['title'],
             'description': c.get('text') or I.get('text') or (c.get('description') or [''])[0] or c['title'],
             'url': url, 'provider': {'@id': SITE + '/#business'}, 'inLanguage': 'en-GB', 'hasCourseInstance': [inst]}
        if offers:
            d['offers'] = offers
        return d

    def build_page(self, p):
        url = SITE + '/' + p['slug'] + '/'
        cls = self.page_classes(p)
        ctx = {c['key']: c for c in cls}
        shown = []
        for c in cls:
            if c.get('oneOff'):
                x = self.special_for(c)
                if x:
                    shown.append((x, 'Special event'))
            else:
                shown.append((c, None))
        if len(shown) == 1:
            cards = self.card(shown[0][0], True, shown[0][1])
        elif shown:
            cards = '<div class="cards' + (' three' if len(shown) % 3 == 0 else '') + '">' + ''.join(self.card(c, False, k) for c, k in shown) + '</div>'
        else:
            cards = '<p class="loadfail">See the latest times on <a href="' + BW + '" target="_blank" rel="noopener">Amy\'s Bookwhen page</a>, or <a href="' + MSG + '" target="_blank" rel="noopener">message Amy</a>.</p>'

        keys = {c['key'] for c in cls if c['key'] in self.by_key}
        sess = self.upcoming(keys)[:8]
        none_msg = '<p class="loadfail">No dates are on Bookwhen for this class yet. <a href="' + BW + '" target="_blank" rel="noopener">Check Bookwhen</a> or <a href="' + MSG + '" target="_blank" rel="noopener">message Amy</a>.</p>'
        dates = self.days_html(sess, stamp=True) if sess else none_msg

        # the words: each block is (regex a class key must match, or None, html); blocks for missing classes are left out
        def have(rx):
            return next((c for c in cls if re.search(rx, c['key'])), None)
        prose = ''
        for need, block in p['prose']:
            c = have(need) if need else None
            if need and not c:
                continue
            prose += block(c, self) if callable(block) else block

        venues = []
        for c in cls:
            pc = c.get('postcode')
            if pc in VENUES and pc not in venues:
                venues.append(pc)
        venue_html = ''.join(fill(self.venue_block(pc), 'here-' + pc.replace(' ', '-'), self.here(pc)) for pc in venues)

        faqs = p['faq'](ctx, self) if callable(p['faq']) else p['faq']
        faq_html = ''.join('<div><h3>' + q + '</h3><p>' + a + '</p></div>' for q, a in faqs)
        r = p['review']

        graph = [c for c in (self.course_ld(x, url) for x, _ in shown) if c]
        graph.append(faq_ld([(strip_tags(q), strip_tags(a)) for q, a in faqs], url + '#faq'))
        graph.append({'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': SITE + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': p['name'], 'item': url}]})
        graph.append({'@type': 'WebPage', '@id': url, 'url': url, 'name': p['title'], 'description': p['description'],
                      'isPartOf': {'@id': SITE + '/#website'}, 'about': {'@id': SITE + '/#business'}, 'inLanguage': 'en-GB'})

        photo = ''
        if p.get('photo'):
            src, alt, w, h = p['photo']
            photo = ('<div class="hero-photo"><picture><source srcset="/img/' + src + '.webp" type="image/webp"><img src="/img/' + src + '.jpg" alt="' + esc(alt)
                     + '" width="' + str(w) + '" height="' + str(h) + '" fetchpriority="high"></picture></div>')

        out = self.page_head(p, url) + ld_script(graph) + '\n' + self.style + '\n</head>\n<body>\n' + self.sprite + '\n\n' + self.header + '''

<main id="top">

<section class="hero page-hero">
  <div class="wrap hero-grid">
    <div class="hero-main">
      <nav class="crumbs" aria-label="Breadcrumb"><ol><li><a href="/">Home</a></li><li aria-current="page">''' + esc(p['name']) + '''</li></ol></nav>
      <h1>''' + esc(p['h1']) + '''</h1>
      <p class="lead">''' + p['lead'] + '''</p>
      <div class="actions">
        <a class="btn btn-primary" href="''' + BW + '''" target="_blank" rel="noopener">Book a class</a>
        <a class="btn btn-ghost" href="#dates">See the dates</a>
      </div>
    </div>
    ''' + photo + '''
  </div>
</section>

<section class="classes" id="classes">
  <div class="wrap">
    <div class="section-head">
      <h2>''' + p['cards_h'] + '''</h2>
      <p>Times and prices come straight from Amy's Bookwhen page.</p>
    </div>
    ''' + cards + '''
  </div>
</section>

<section id="more">
  <div class="wrap">
    <div class="prose-grid">
    <div class="prose">
''' + prose + '''
    </div>
    <figure class="quote"><blockquote>“''' + r[2] + '''”</blockquote><figcaption>''' + esc(r[0]) + ', ' + esc(r[1]) + ''', on Google</figcaption></figure>
    </div>
  </div>
</section>

<section class="classes" id="dates">
  <div class="wrap">
    <div class="section-head">
      <h2>Next dates</h2>
      <p>The next few sessions on Bookwhen. If a class is full, message Amy and she'll put you on the waiting list.</p>
    </div>
    <div class="days" id="page-days">''' + dates + '''</div>
    <div class="actions tt-actions">
      <a class="btn btn-primary" href="''' + BW + '''" target="_blank" rel="noopener">See every date on Bookwhen</a>
    </div>
  </div>
</section>

<section class="about page-about">
  <div class="wrap about-grid">
    <div class="about-photo">
      <picture><source srcset="/img/amy.webp" type="image/webp"><img src="/img/amy.jpg" alt="Amy, who runs Flourish Fitness" width="580" height="690" loading="lazy"></picture>
    </div>
    <div>
      <h2>Your instructor, Amy</h2>
      <p>''' + p['about'] + '''</p>
      <ul class="quals">''' + ''.join('<li>' + q + '</li>' for q in QUALS) + '''</ul>
      <p class="tt-actions"><a href="/#about">More about Amy</a></p>
    </div>
  </div>
</section>

<section class="venues-sec" id="venues">
  <div class="wrap">
''' + ('''    <div class="section-head">
      <h2>''' + ('Where it runs' if len(venues) == 1 else 'Where they run') + '''</h2>
    </div>
    <div class="venues n''' + str(len(venues)) + '''">''' + venue_html + '''</div>
''' if venues else '') + '''
    <h2 class="faq-h''' + ('' if venues else ' first') + '''" id="faq">Questions</h2>
    <div class="faq">
      ''' + faq_html + '''
    </div>
  </div>
</section>

''' + self.book + '''

</main>

''' + self.footer.replace('<a href="/' + p['slug'] + '/">', '<a href="/' + p['slug'] + '/" aria-current="page">') + '''

<script>
/* hide dates that have passed since this page was built */
(function () {
  var now = new Date(), box = document.getElementById('page-days');
  box.querySelectorAll('.sess[data-at]').forEach(function (s) { if (new Date(s.getAttribute('data-at')) < now) s.remove(); });
  box.querySelectorAll('.day').forEach(function (d) { if (!d.querySelector('.sess')) d.remove(); });
  if (!box.firstElementChild) box.innerHTML = ''' + json.dumps(none_msg) + ''';
})();
</script>

</body>
</html>
'''
        write(p['slug'] + '/index.html', out)

    def page_head(self, p, url):
        return ('<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                + '<title>' + esc(p['title']) + '</title>\n'
                + '<meta name="description" content="' + esc(p['description']) + '">\n'
                + '<link rel="canonical" href="' + url + '">\n'
                + '<meta property="og:type" content="website">\n<meta property="og:title" content="' + esc(p['h1']) + '">\n'
                + '<meta property="og:description" content="' + esc(p['description']) + '">\n<meta property="og:url" content="' + url + '">\n'
                + '<meta property="og:image" content="' + SITE + '/img/og.jpg">\n<meta name="theme-color" content="#102C51">\n'
                + '<link rel="icon" href="/img/mark.svg" type="image/svg+xml">\n<link rel="icon" href="/img/apple-touch-icon.png" sizes="180x180" type="image/png">\n'
                + '<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">\n<link rel="preconnect" href="https://fonts.googleapis.com">\n'
                + '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
                + '<link href="https://fonts.googleapis.com/css2?family=Jost:wght@400;500;600&display=swap" rel="stylesheet">\n')

    def venue_block(self, pc):
        m = re.search(r'<div class="venue" data-postcode="' + pc + r'">.*?Directions<svg[^>]*><use[^>]*/></svg></a>\s*</div>', self.index, re.S)
        return m.group(0)

    def build_pages(self):
        s = self.index
        self.style = between(s, '<style>', '</style>')
        self.sprite = between(s, '<svg width="0" height="0"', '</svg>\n')
        self.header = to_root(between(s, '<header>', '</header>')).replace(
            '<a class="brand" href="/#top" aria-label="Flourish Fitness with Amy, back to top">',
            '<a class="brand" href="/" aria-label="Flourish Fitness with Amy, home">')
        self.book = between(s, '<section class="book" id="book">', '</section>')
        self.footer = to_root(between(s, '<footer>', '</footer>'))
        for p in PAGES:
            self.build_page(p)

    def build_llms(self):
        L = ['# Flourish Fitness with Amy', '',
             '> Pregnancy, postnatal and women\'s fitness classes in Abergele and Dyserth, North Wales. Run by Amy, a Level 3 personal trainer, Level 3 pre and postnatal specialist and Level 3 Pilates instructor. Classes are booked on Bookwhen.', '',
             'Babies can come to MumFit Social, MumFit Lift and MumFit Lift+. Postnatal classes are open from 6 weeks after birth, or 8 to 10 weeks after a C-section. Women\'s HIIT is baby-free. Every fitness level is welcome.', '',
             '## Classes', '']
        for c in self.all:
            if c.get('blockOnly') or (c.get('payg') is None and c.get('block') is not None):
                pr = 'booked as a block of weeks'
            else:
                pr = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', self.price(c))).strip()
            L.append('- %s: %s, %s.%s' % (c['title'], self.when(c), self.where(c), (' ' + pr[0].upper() + pr[1:] + '.') if pr else ''))
        for c in self.D.get('classes', []):
            if c.get('oneOff'):
                x = self.special_for(c)
                if x:
                    L.append('- %s (special event): %s, %s.' % (c['title'], x['whenText'], self.where(c)))
        L += ['', 'Times and prices as of %s. The live timetable is on Bookwhen.' % fmt_day(self.today.isoformat()), '',
              '## Pages', '', '- [Home](%s/): all classes, timetable, venues, reviews and questions' % SITE]
        L += ['- [%s](%s/%s/): %s' % (p['name'], SITE, p['slug'], p['description']) for p in PAGES]
        L += ['', '## Venues', '',
              '- Yr Hen Ysgol, Market Street, Abergele LL22 7BP (community centre next to the library; free parking in the library car park)',
              '- StudiOMG, Water Street, Abergele LL22 7SH (free parking in the Water Street car park)',
              '- Thryv Fit, Unit 4-5, Talargoch Trading Estate, Meliden Road, Dyserth LL18 6DJ (free parking outside)', '',
              '## Booking and contact', '', '- Book: %s' % BW, '- Instagram: %s' % IG, '- Facebook: %s' % FB,
              '- Reviews: rated 5 out of 5 from 21 Google reviews', '- Bookings cannot be refunded or transferred.', '']
        write('llms.txt', '\n'.join(L))

    def build_sitemap(self):
        urls = [SITE + '/'] + [SITE + '/' + p['slug'] + '/' for p in PAGES]
        write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
              + ''.join('  <url><loc>%s</loc></url>\n' % u for u in urls) + '</urlset>\n')


# ---------- small helpers ----------

def fill(s, name, content):
    a, b = '<!-- build:%s -->' % name, '<!-- /build:%s -->' % name
    i, j = s.index(a) + len(a), s.index(b)
    return s[:i] + content + s[j:]


def to_root(h):
    return h.replace('src="img/', 'src="/img/').replace('srcset="img/', 'srcset="/img/').replace('href="#', 'href="/#')


def strip_tags(h):
    h = re.sub(r'<[^>]+>', '', h)
    return h.replace('&amp;', '&').replace('&quot;', '"').replace('&lt;', '<').replace('&gt;', '>').replace('&#39;', "'")


def faq_ld(faqs, id_):
    return {'@type': 'FAQPage', '@id': id_, 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faqs]}


def ld_script(graph):
    data = json.dumps({'@context': 'https://schema.org', '@graph': graph}, ensure_ascii=False, indent=1)
    return '<script type="application/ld+json">\n' + data.replace('</', '<\\/') + '\n</script>'


# ---------- the four class pages: Amy's facts, in plain words ----------
# Waiting on Amy (see README): her own story, a typical session in her words, the C-section guidance
# wording, a phone number, MumFit Lift baby ages, and what to bring to Preglates.

def P(*paras):
    return ''.join('      <p>' + x + '</p>\n' for x in paras)


def H(t):
    return '      <h2>' + t + '</h2>\n'


REFUND = ('Can I get a refund or swap my place?', 'Bookings can\'t be refunded or transferred to someone else.')
POSTNATAL_START = ('When can I start after having my baby?', 'From 6 weeks after birth, or 8 to 10 weeks after a C-section, once you feel ready to exercise again. Go at whatever pace feels right for you.')


def extra_when(c, site):
    return '%ss at %s at %s' % (c['weekday'], t12(c['start']), site.where(c))


PAGES = [
    {'slug': 'pregnancy-pilates', 'name': 'Pregnancy Pilates',
     'title': 'Pregnancy Pilates in Abergele | MumFit Preglates | Flourish Fitness with Amy',
     'description': 'MumFit Preglates is a Pilates-based pregnancy class in Abergele for every stage of pregnancy, with core and pelvic floor work, stretching and relaxation.',
     'h1': 'Pregnancy Pilates in Abergele',
     'lead': 'MumFit Preglates is a Pilates-based class for every stage of pregnancy, from your first trimester to your due date. It\'s run by Amy, a Level 3 pre and postnatal specialist and Pilates instructor.',
     'cards_h': 'Class time and price',
     'match': r'preglates|pregnan',
     'review': ('Amy R', 'MumFit Preglates', 'I started going after 20 weeks pregnancy and found it a great class to stretch and feel a bit of a burn, but as I progressed into the later stages of pregnancy, I really noticed the difference in reducing back and pelvic pain.'),
     'about': 'Amy is a mum, a personal trainer and a pre and postnatal specialist. She knows what each stage of pregnancy can feel like, and she\'ll adapt every exercise to suit you on the day.',
     'prose': [
         (None, H('What happens in a class') + P(
             'Each class starts with a gentle warm-up, then moves on to Pilates exercises that are safe in pregnancy. There\'s work for your core and pelvic floor, a deep stretch, and a guided relaxation to finish.',
             'Every exercise can be adapted as your bump grows, so the class works whether you\'re 12 weeks or 38. Amy shows an easier and a harder version of each move, and you can rest whenever you need to.')),
         (None, H('Who it\'s for') + P(
             'Anyone who is pregnant and wants to keep moving. You don\'t need to have done Pilates before, and lots of mums try it for the first time in pregnancy.',
             'It\'s a good idea to check with your midwife or GP before you start any new exercise in pregnancy. If a healthcare professional has told you not to exercise, please don\'t come to this class.')),
         (None, H('Why Pilates in pregnancy') + P(
             'Pilates works on posture, breathing and the deep muscles that support your back and pelvis. Many women find it can help with the back and pelvic aches that often come later in pregnancy, and the relaxation is a chance to slow down for a few minutes each week.')),
         (None, H('Meet other mums-to-be') + P(
             'Preglates is friendly and relaxed, and lots of the women who meet here stay friends once their babies arrive. After the birth, many of them move on to Amy\'s <a href="/postnatal-classes/">postnatal classes</a>, where babies come too.')),
         (None, H('What to bring') + P(
             'A water bottle and comfortable clothes you can move in. When you arrive, let Amy know how many weeks pregnant you are and about any aches, pains or advice from your midwife.')),
         (None, H('Booking') + P(
             'Book on <a href="' + BW + '" target="_blank" rel="noopener">Bookwhen</a>. You can pay as you go or book a block of weeks, which works out cheaper.')),
     ],
     'faq': [
         ('Which stage of pregnancy can I join?', 'Any stage, from your first trimester to your due date. Every exercise can be adapted as your pregnancy goes on.'),
         ('I\'ve never done Pilates. Is that OK?', 'Yes. Amy explains each move and shows you how to adapt it, so complete beginners are very welcome.'),
         ('Do I need to check with my midwife first?', 'It\'s a good idea to check with your midwife or GP before you start any new exercise in pregnancy. Please don\'t come if a healthcare professional has told you not to exercise.'),
         ('When can I come back after the birth?', 'Amy\'s <a href="/postnatal-classes/">postnatal classes</a> are open from 6 weeks after birth, or 8 to 10 weeks after a C-section, once you feel ready.'),
         REFUND]},

    {'slug': 'postnatal-classes', 'name': 'Postnatal classes',
     'title': 'Postnatal Classes in Abergele and Dyserth | Bring Your Baby | Flourish Fitness',
     'description': 'Postnatal fitness classes in Abergele and Dyserth that you can bring your baby to: MumFit Social, MumFit Lift and MumFit Lift+. From 6 weeks after birth.',
     'h1': 'Postnatal fitness classes you can bring your baby to',
     'lead': 'Amy runs postnatal classes in Abergele and Dyserth where your baby comes too. They\'re open from 6 weeks after birth, or 8 to 10 weeks after a C-section, once you feel ready.',
     'cards_h': 'Class times and prices',
     'match': r'mumfit social|mumfit lift|mum\s*(and|&)?\s*baby',
     'photo': ('mums-babies', 'Mums holding their babies after MumFit Lift at Thryv Fit, Dyserth', 1568, 735),
     'review': ('Shona W', 'MumFit Social and MumFit Lift', 'I remember leaving my first MumFit Social class when my little one was 3 months old and feeling amazing as it was the first time since I’d given birth that I felt like myself again!'),
     'about': 'Amy is a mum herself, a personal trainer and a Level 3 pre and postnatal specialist. Every move in her postnatal classes is chosen for the months after birth, and she\'ll adapt anything to suit you.',
     'prose': [
         (r'mumfit social', H('MumFit Social') + P(
             'A 45-minute workout with a different theme each week, followed by a free hot drink and a catch-up with the other mums. The moves are safe after having a baby, with work for your core and pelvic floor, and some weights.',
             'Babies from newborn up to 3 years old are welcome. There are baby chairs and toys, and room for prams.')),
         (r'mumfit lift$', H('MumFit Lift') + P(
             'Strength training in a proper gym at Thryv Fit in Dyserth (the old Fitness Academy), with the whole gym to ourselves. It\'s booked as a 5-week block, so you need to book ahead.',
             'Bring your baby in a car seat or pram, with a blanket for the floor. Amy brings toys and a pop-up playpen. If you have childcare, you\'re welcome to come on your own.')),
         (r'lift\s*\+|lift plus', H('MumFit Lift+') + P(
             'Small-group personal training for five people at most. You get more time on lifting technique and a session shaped around you. Like MumFit Lift, it\'s booked as a 5-week block, and babies are welcome.')),
         (r'mum\s*(and|&)?\s*baby', H('MumFit Pilates (Mum &amp; Baby)') + P(
             'A special Pilates session for mums and babies at The Studio Arts Collective in Prestatyn, next to Geo Play. It covers the six core principles of Pilates in 45 minutes, followed by 10 to 15 minutes for a brew (drinks are £1).',
             'It\'s open from 6 weeks after birth, for babies up to 1. Bring a mat, and a blanket for your baby. There\'s free parking and baby changing.')),
         (r'sensory steps', lambda c, site: H('Sensory Steps') + P(
             'Amy also runs Sensory Steps with Babi Actif, a free session for parents and babies, on ' + extra_when(c, site) + '. Ask Babi Actif for a space.')),
         (None, H('When to start') + P(
             'Most mums can start from 6 weeks after birth, or 8 to 10 weeks after a C-section. If you\'re not sure, check with your midwife, health visitor or GP, and go at whatever pace feels right.',
             'Amy is a Level 3 pre and postnatal specialist and will adapt any exercise for you. Let her know how your birth went and about anything that\'s bothering you, such as back pain or a weak pelvic floor.')),
         (None, H('Booking') + P(
             'Book on <a href="' + BW + '" target="_blank" rel="noopener">Bookwhen</a>. MumFit Social is pay as you go, or a block of weeks for less. MumFit Lift and Lift+ are booked as blocks, so book ahead.')),
     ],
     'faq': [
         POSTNATAL_START,
         ('How old can my baby be?', 'MumFit Social is for babies up to 3. At MumFit Lift and Lift+, bring your baby in a car seat or pram, with a blanket for the floor.'),
         ('Can I come without my baby?', 'Yes. At MumFit Lift and Lift+ you\'re welcome to come on your own if you have childcare.'),
         ('How do I book?', 'On <a href="' + BW + '" target="_blank" rel="noopener">Bookwhen</a>. MumFit Lift and Lift+ are booked as a block of weeks, so book ahead.'),
         REFUND]},

    {'slug': 'pilates', 'name': 'Pilates',
     'title': 'Pilates Classes in Abergele | Beginners Welcome | Flourish Fitness with Amy',
     'description': 'Pilates classes in Abergele for every level, including complete beginners, plus seated Chair Pilates. Taught by Amy, a Level 3 Pilates instructor.',
     'h1': 'Pilates classes in Abergele',
     'lead': 'A calm class for posture, strength and flexibility, taught by Amy, a Level 3 Pilates instructor. Complete beginners are welcome.',
     'cards_h': 'Class times and prices',
     'match': r'pilates', 'exclude': r'preglates|mum\s*(and|&)?\s*baby|mumfit',
     'review': ('Ellen G', 'Pilates', 'I’ve attended a few of Amy’s Pilates classes and have left each session feeling fully relaxed &amp; uplifted. Amy creates such a warm &amp; welcoming environment that makes everyone feel comfortable.'),
     'about': 'Amy is a Level 3 Pilates instructor and personal trainer, and has been teaching since 2014. Her classes are calm and friendly, and she\'ll show you how to adapt any move.',
     'prose': [
         (r'^pilates$', lambda c, site: H('What happens in a class') + P(
             'Each ' + ('%d-minute ' % c['minutes'] if c.get('minutes') else '') + 'class works on posture, core strength and flexibility, with slow, controlled moves and focused breathing. It finishes with a guided relaxation, so you leave feeling calmer as well as stronger.',
             'Classes suit every level. Amy shows an easier and a harder version of each exercise, so you can work at the right level for you.')),
         (None, H('New to Pilates?') + P(
             'You don\'t need any experience. Tell Amy about any injuries or health conditions before your first class, and she\'ll suggest changes where you need them.')),
         (r'chair pilates', lambda c, site: H('Chair Pilates') + P(
             'Chair Pilates is done seated on a chair, using resistance bands. It\'s a gentle way to keep strong and mobile, and a good fit if getting down to the floor isn\'t easy. It runs on ' + extra_when(c, site) + '. There\'s no booking: just turn up and pay on the day.')),
         (None, H('Pregnant?') + P(
             'If you\'re expecting, try <a href="/pregnancy-pilates/">MumFit Preglates</a>, Amy\'s Pilates class for every stage of pregnancy.')),
         (None, H('What to bring') + P(
             'Comfortable clothes you can move in and a water bottle. A pillow and blanket make the relaxation at the end more comfortable.')),
     ],
     'faq': [
         ('I\'ve never done Pilates. Is that OK?', 'Yes. The class suits complete beginners as well as people who\'ve done it before. Amy explains each move and shows you how to adapt it.'),
         ('What should I bring?', 'Clothes you can move in and a water bottle. A pillow and blanket for the relaxation if you\'d like. Let Amy know about any injuries before your first class.'),
         ('Is Pilates the same as yoga?', 'No, although they share some ideas. Pilates focuses on core strength, posture and controlled movement, while yoga links poses with the breath and usually includes more stretching.'),
         ('Do I need to book Chair Pilates?', 'No. Just turn up and pay on the day.'),
         REFUND]},

    {'slug': 'womens-hiit', 'name': 'Women\'s HIIT',
     'title': 'Women\'s HIIT Class in Abergele | All Levels | Flourish Fitness with Amy',
     'description': 'A women\'s HIIT class in Abergele for every fitness level: intervals, core work and a cool-down stretch. Baby-free time for you, with a Level 3 personal trainer.',
     'h1': 'Women\'s HIIT in Abergele',
     'lead': 'Interval training, core work and a cool-down stretch. Every fitness level is welcome, and it\'s baby-free, so it\'s time just for you.',
     'cards_h': 'Class time and price',
     'match': r'hiit',
     'review': ('Laura C', 'Women’s HIIT', 'What a class! Unbelievable instructor! Super motivating. What a way to start a Monday. Always come out with a sweat and smile.'),
     'about': 'Amy has been a Level 3 personal trainer since 2019 and a teacher since 2014. She keeps the class upbeat and gives an easier option for every exercise.',
     'prose': [
         (None, H('What happens in a class') + P(
             'High-intensity interval training means short bursts of hard work with rests in between. You\'ll get your heart pumping, then work on core strength, and finish with a cool-down stretch.',
             'Amy gives an easier and a harder option for every exercise, so you can work as hard as feels right on the day.')),
         (None, H('Is it for me?') + P(
             'Yes, if you want a workout that gets you sweating. It suits women returning to exercise as well as those who train regularly. Let Amy know about any injuries, or if you\'ve had a long break from exercise, before you start.')),
         (None, H('After having a baby') + P(
             'If you\'ve had a baby recently, Amy\'s <a href="/postnatal-classes/">postnatal classes</a> are designed for the months after birth, and your baby can come too.')),
         (None, H('What to bring') + P(
             'A water bottle, trainers and clothes you can move in.')),
     ],
     'faq': lambda ctx, site: [
         ('I\'m not very fit. Can I still come?', 'Yes. Every exercise has an easier option, and you can rest whenever you need to.'),
         ('How long is the class?', next(('%d minutes.' % c['minutes'] for c in ctx.values() if c.get('minutes')), 'Check the class time above.')),
         ('Can I bring my baby?', 'No, Women\'s HIIT is baby-free. If you\'d like your baby with you, try the <a href="/postnatal-classes/">postnatal classes</a>.'),
         ('What should I bring?', 'A water bottle, trainers and clothes you can move in.'),
         REFUND]},
]


def main():
    site = Site()
    site.build_index()
    site.build_pages()
    site.build_llms()
    site.build_sitemap()


if __name__ == '__main__':
    main()
