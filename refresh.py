"""Regenerate only public data. Retain the previous section if a source fails."""
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent


def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; iainiRX-profile)'})
            with urlopen(req, timeout=20) as res:
                return res.read(4_000_000)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)


def posts(feed):
    links = {}
    for item in ET.fromstring(feed).findall('./channel/item'):
        title = ' '.join(item.findtext('title', '').split())
        url = item.findtext('link', '').strip()
        if title and re.fullmatch(r'https://blog\.rxgo\.cn/posts/[A-Za-z0-9_-]+', url):
            clean = re.sub(r'([\\*_~\[\]\x60])', r'\\\1', escape(title[:100], quote=False))
            links[url] = f'- [{clean}]({url})'
        if len(links) == 5:
            break
    if not links:
        raise ValueError('No public posts found')
    readme = ROOT / 'README.md'
    start, end = '<!-- posts:start -->', '<!-- posts:end -->'
    before, rest = readme.read_text(encoding='utf-8').split(start)
    _, after = rest.split(end)
    readme.write_text(before + start + '\n' + '\n'.join(links.values()) + '\n' + end + after,
                      encoding='utf-8', newline='\n')


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == 'td' and 'data-date' in d and 'data-level' in d:
            self.days[date.fromisoformat(d['data-date'])] = int(d['data-level'])


def snake(page):
    cal = Calendar()
    cal.feed(page.decode('utf-8'))
    if len(cal.days) < 350:
        raise ValueError('Calendar incomplete')
    start = min(cal.days)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    filled = {}
    for day, level in cal.days.items():
        if level:
            filled[divmod((day - start).days, 7)] = level
    cols = (max(cal.days) - start).days // 7 + 1
    width = cols * 16
    # Travel across the year, visiting each active cell exactly once.
    route = [(-1, 3)]
    for x in range(cols):
        ys = [y for y in range(7) if (x, y) in filled]
        y0 = route[-1][1]
        if not ys:
            ys = [y0]
        if abs(ys[-1] - y0) < abs(ys[0] - y0):
            ys.reverse()
        # Enter from the left if the first target is on this row.
        # Otherwise turn vertically at the column boundary.
        if y0 != ys[0]:
            route.extend([(x-.5, y0), (x-.5, ys[0])])
        route.extend((x, y) for y in ys)
    route.append((cols + 6, route[-1][1]))
    points = [(16*x+8, 16*y+8) for x, y in route]
    length = 0
    distances = {}
    path = ''
    for i, (x, y) in enumerate(points):
        if i:
            length += abs(x - points[i-1][0]) + abs(y - points[i-1][1])
        path += f'{"L" if i else "M"}{x:g} {y:g}'
        distances[route[i]] = length
    dur = 15
    svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="112" viewBox="0 0 {width} 112">
<title>iainiRX · GitHub contributions</title>
<style>
.base{{fill:#e9eef6}}.l1{{fill:#95e3e4}}.l2{{fill:#4dc4de}}.l3{{fill:#198ad1}}.l4{{fill:#3959cb}}
@media(prefers-color-scheme:dark){{.base{{fill:#242e40}}.l4{{fill:#71dfde}}.l3{{fill:#48b5d5}}.l2{{fill:#3480bb}}.l1{{fill:#34568b}}}}
@media(prefers-reduced-motion:reduce){{.snake{{display:none}}.food{{opacity:1!important}}}}
</style>
<defs>
<pattern id="grid" width="16" height="16" patternUnits="userSpaceOnUse"><rect class="base" x="1" y="1" rx="3" width="14" height="14"/></pattern>
<path id="route" d="{path}"/>
</defs>
<rect width="100%" height="100%" fill="url(#grid)"/>''']
    for (x, y), level in sorted(filled.items()):
        t = distances[x, y] / length
        svg.append(f'<rect class="food l{level}" x="{16*x+1}" y="{16*y+1}" width="14" height="14" rx="3">'
                   f'<animate attributeName="opacity" values="1;0;1" keyTimes="0;{t:.6f};1" calcMode="discrete" dur="{dur}s" repeatCount="indefinite"/></rect>')
    svg.append('<g class="snake" xmlns:xlink="http://www.w3.org/1999/xlink">')
    for i, color in reversed(list(enumerate(['#f66a49','#ff8258','#ff9f63','#ffb975','#ffcc90','#ffddb1']))):
        svg.append(f'<g fill="{color}"><rect x="-7" y="-7" width="14" height="14" rx="5"/>')
        if i == 0:
            svg.append('<circle cx="3" cy="-3" r="1.5" fill="#142447"/><circle cx="3" cy="3" r="1.5" fill="#142447"/>')
        svg.append(f'<animateMotion begin="{i*dur*13/length:.4f}s" dur="{dur}s" rotate="auto" repeatCount="indefinite">'
                   '<mpath xlink:href="#route"/></animateMotion></g>')
    svg.append('</g></svg>')
    doc = '\n'.join(svg) + '\n'
    ET.fromstring(doc)
    (ROOT / 'assets/snake.svg').write_text(doc, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    failures = []
    for render, url in [(snake, 'https://github.com/users/iainiRX/contributions'),
                        (posts, 'https://blog.rxgo.cn/rss.xml')]:
        try:
            render(fetch(url))
            print(f'{render.__name__} updated')
        except Exception as error:
            failures.append(f'{render.__name__}: {error}')
    if failures:
        raise SystemExit('\n'.join(failures))
