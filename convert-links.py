#!/usr/bin/env python3

"""Convert links in a Wget mirror to existing relative local paths (stdlib only)."""

import argparse
import os
import re
from pathlib import Path
from html import unescape, escape
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, unquote, quote

EXTS = ('.html', '.xhtml', '.htm')
ATTRS = {'href', 'src', 'poster', 'data', 'action', 'cite', 'background', 'longdesc', 'formaction', 'xlink:href'}
ATTR = re.compile(r'''([^\s=<>/]+)(\s*=\s*)(?:"([^"]*)"|'([^']*)'|([^\s>]+))''')
CSS = re.compile(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^\s)]+))\s*\)''', re.I)


def candidates(path, query):
    # Wget on Unix normally retains the query in the filename.
    paths = list(dict.fromkeys((path, unquote(path))))
    for p in paths:
        names = [p] if not p.endswith('/') else [p + 'index.html', p + 'index.xhtml']
        for name in names:
            if query:
                for q in dict.fromkeys((query, unquote(query))):
                    for sep in ('?', '@'):
                        yield name + sep + q
                        for ext in EXTS:
                            yield name + sep + q + ext
            else:
                yield name
                for ext in EXTS:
                    yield name + ext
                for index in ('index.html', 'index.xhtml'):
                    yield name.rstrip('/') + '/' + index


class Mirror:
    def __init__(self, root, domains):
        self.root = root.resolve()
        self.domains = domains
        self.hosts = {p.name.lower(): p for p in self.root.iterdir()
                      if p.is_dir() and self.allowed(p.name)}

    def allowed(self, host):
        return host.lower() in self.domains

    def source(self, file):
        rel = file.relative_to(self.root)
        if rel.parts[0].lower() in self.hosts:
            host, path = rel.parts[0], '/'.join(rel.parts[1:])
        else:
            host, path = next(iter(self.domains), 'mirror.invalid'), rel.as_posix()
        # index files represent directory URLs; other files preserve their parent.
        if path.endswith('/index.html') or path.endswith('/index.xhtml') or path in ('index.html', 'index.xhtml'):
            path = path.rsplit('/', 1)[0] + '/' if '/' in path else ''
        return 'https://' + host + '/' + quote(path, safe='/')

    def rewrite(self, value, file, base):
        if not value.strip() or value.startswith('#'):
            return value
        try:
            original = urlsplit(value)
            if original.scheme and original.scheme.lower() not in ('http', 'https'):
                return value
            # Already-local relative links take precedence (makes reruns safe).
            if not original.scheme and not original.netloc and not original.path.startswith('/'):
                local = file.parent / unquote(original.path)
                if original.path and not original.query and self.exists(local):
                    return value
            url = urlsplit(urljoin(base, value))
            host = url.hostname or ''
        except ValueError:
            return value
        if not self.allowed(host) and host != 'mirror.invalid':
            return value
        if (original.scheme or original.netloc) and not self.allowed(host):
            return value
        roots = [self.hosts[host]] if host in self.hosts else []
        roots += [p for h, p in self.hosts.items() if h != host]
        if not self.hosts:
            roots = [self.root]
        for root in roots:
            for name in candidates(url.path or '/', url.query):
                target = root / name.lstrip('/')
                if self.exists(target):
                    rel = os.path.relpath(target, file.parent)
                    return quote(Path(rel).as_posix(), safe='/') + ('#' + url.fragment if url.fragment else '')
        return value

    def exists(self, path):
        try:
            return path.resolve().is_relative_to(self.root) and path.is_file()
        except (OSError, ValueError):
            return False


class Converter(HTMLParser):
    def __init__(self, text, mirror, file):
        super().__init__(convert_charrefs=False)
        self.text, self.mirror, self.file = text, mirror, file
        self.base = mirror.source(file)
        self.edits = []
        self.lines = [0] + [m.end() for m in re.finditer('\n', text)]
        self.in_style = False
        self.base_found = False

    def text_offset(self):
        line, col = self.getpos()
        return self.lines[line-1] + col

    def link(self, value):
        return self.mirror.rewrite(value, self.file, self.base)

    def css(self, value):
        def sub(m):
            old = next(x for x in m.groups() if x is not None)
            new = self.link(old)
            return m[0] if new == old else 'url("' + new + '")'
        return CSS.sub(sub, value)

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        if tag == 'base':
            # Keep base tags intact; pages with a base href are skipped by main.
            if any(k == 'href' for k, v in attrs):
                self.base_found = True
            return
        self.in_style = self.in_style or tag == 'style'
        def sub(m):
            key = m[1].lower()
            old = next(x for x in m.groups()[2:] if x is not None)
            decoded = unescape(old)
            if key in ATTRS:
                new = self.link(decoded)
            elif key == 'style':
                new = self.css(decoded)
            elif key == 'srcset' and 'data:' not in decoded.lower():
                parts = []
                for item in decoded.split(','):
                    fields = item.strip().split(maxsplit=1)
                    parts.append(' '.join([self.link(fields[0])] + fields[1:]) if fields else '')
                new = ', '.join(parts)
            else:
                return m[0]
            return m[0] if new == decoded else m[1] + m[2] + '"' + escape(new, quote=True) + '"'
        start = re.match(r'<[^\s/>]+', raw).end()
        new = raw[:start] + ATTR.sub(sub, raw[start:])
        if new != raw:
            self.edits.append((self.text_offset(), len(raw), new))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'style':
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            new = self.css(data)
            if new != data:
                self.edits.append((self.text_offset(), len(data), new))

    def result(self):
        self.feed(self.text)
        self.close()
        if self.base_found:
            return self.text
        text = self.text
        for pos, length, new in reversed(self.edits):
            text = text[:pos] + new + text[pos+length:]
        return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--domains', default='', help='Comma-separated exact hostnames (escaped dots also accepted)')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    root = args.directory.resolve()
    if not root.is_dir():
        parser.error('directory does not exist')
    domains = dict.fromkeys(d.strip().replace(r'\.', '.').lower() for d in args.domains.split(',') if d.strip())
    if not domains:
        domains = dict.fromkeys(p.name.lower() for p in root.iterdir() if p.is_dir() and '.' in p.name)
        if '.' in root.name:
            domains[root.name.lower()] = None
    mirror = Mirror(root, domains)
    changed = skipped = 0
    for file in sorted(root.rglob('*')):
        if not file.is_file() or file.is_symlink() or file.suffix.lower() not in EXTS or not mirror.exists(file):
            continue
        # Surrogateescape preserves bytes in non-UTF-8 documents.
        text = file.read_bytes().decode('utf-8', errors='surrogateescape')
        converter = Converter(text, mirror, file)
        new = converter.result()
        if converter.base_found:
            print(f'Skipped (base href): {file.relative_to(root)}')
            skipped += 1
        elif new != text:
            print(f'{"Would update" if args.dry_run else "Updated"}: {file.relative_to(root)}')
            if not args.dry_run:
                file.write_bytes(new.encode('utf-8', errors='surrogateescape'))
            changed += 1
    print(f'{changed} changed/would change; {skipped} skipped.')


if __name__ == '__main__':
    main()
