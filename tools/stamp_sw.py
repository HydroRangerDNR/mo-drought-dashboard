"""Writes the app-shell list and its version into site/sw.js (the service worker of the installable app).

    python3 tools/stamp_sw.py          rewrite the list and version in site/sw.js
    python3 tools/stamp_sw.py --check  exit 1 when site/sw.js is out of date (the browser test runs this check too)

The app shell is every file the page needs to start without a connection: index.html, the manifest, the styles,
scripts, vendored libraries, fonts and icons (not data/, not README, LICENSE or other text files). The version is a
hash of all of them, so any change to the shell gives a new version: browsers then install the new service worker,
and an open page shows "Updated. Reload". Run this after changing any file of the site (outside data/) and commit
the new sw.js with the change.
"""
import hashlib
import os
import re
import sys

SITE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'site'))
SW = os.path.join(SITE, 'sw.js')
SHELL_TYPES = ('.html', '.css', '.js', '.mjs', '.woff2', '.png', '.svg', '.webmanifest')
BLOCK = re.compile(r'// SHELL START.*?// SHELL END\n', re.S)


def shell_files(site=SITE):
    """The shell files, as paths relative to the site folder, sorted."""
    found = []
    for folder, dirs, names in os.walk(site):
        rel = os.path.relpath(folder, site)
        if rel == 'data' or rel.startswith('data' + os.sep):
            dirs[:] = []
            continue
        for name in names:
            path = os.path.normpath(os.path.join(rel, name)).replace(os.sep, '/')
            if name.endswith(SHELL_TYPES) and path != 'sw.js':
                found.append(path)
    return sorted(found)


def block(site=SITE):
    """The lines of sw.js between the SHELL START and SHELL END markers."""
    files = shell_files(site)
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.encode())
        with open(os.path.join(site, path), 'rb') as f:
            digest.update(f.read())
    listing = ''.join(f"  '{path}',\n" for path in files)
    return (
        '// SHELL START: written by tools/stamp_sw.py from the files of the site; do not edit by hand.\n'
        f"const VERSION = '{digest.hexdigest()[:12]}';\n"
        f'const SHELL = [\n{listing}];\n'
        '// SHELL END\n'
    )


def is_current(site=SITE):
    with open(os.path.join(site, 'sw.js'), encoding='utf-8') as f:
        match = BLOCK.search(f.read())
    return bool(match) and match.group(0) == block(site)


def main():
    if '--check' in sys.argv:
        ok = is_current()
        print('site/sw.js is up to date' if ok else 'site/sw.js is out of date: run python3 tools/stamp_sw.py')
        sys.exit(0 if ok else 1)
    with open(SW, encoding='utf-8') as f:
        text = f.read()
    text, count = BLOCK.subn(lambda _: block(), text)
    if count != 1:
        sys.exit('site/sw.js has no SHELL START ... SHELL END block')
    with open(SW, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'site/sw.js: {len(shell_files())} shell files, version {block().split(chr(39))[1]}')


if __name__ == '__main__':
    main()
