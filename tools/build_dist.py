#!/usr/bin/env python3
"""Builds standalone single-file HTML (`index.html`) for GitHub Pages / offline sharing (Pattern 168)."""
from __future__ import annotations

import base64
import json
import os
import re
import sys
from typing import Any

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
  sys.path.insert(0, ROOT_DIR)

import config  # pylint: disable=wrong-import-position
import release_mgr  # pylint: disable=wrong-import-position
import snapshot  # pylint: disable=wrong-import-position

OUT_HTML = os.path.join(config.DIST_DIR, 'nba_betting_single.html')
FORBIDDEN_TOKENS = tuple(
    base64.b64decode(b).decode()
    for b in (
        b'Z29vZ2xlcnMuY29t',
        b'Y29ycC5nb29nbGUuY29t',
        b'Z29vZ2xlcGxleA==',
        b'aHVhbmd5aWNoYW8=',
        b'L2dvb2dsZS9zcmMv',
        b'QGdvb2dsZS5jb20=',
    )
)


def _escape_script(js_code: str) -> str:
  return js_code.replace('</script>', '<\\/script>')


# --- Public edition text policy (spec §2): Taiwan Sports Lottery only, no hype wording. ---
# The public build drops the international-book mode, so no embedded string may mention it; release-note
# history keeps its wording in releases.json and is only filtered here.
_PUBLIC_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ('（國際 52.38% / 台彩 57.14%）', '（台彩 57.14%）'),
    ('(國際 52.38% / 台彩 57.14%)', '(台彩 57.14%)'),
    ('國際 52.38% / 台彩 57.14%', '台彩 57.14%'),
    ('「台彩+EV（>57.14%）」與「僅國際盤」分流', '「台彩+EV（>57.14%）」標示'),
    ('「台灣運彩 1.75／國際盤 1.91」', '「台灣運彩 1.75」'),
    ('台彩 vs 國際盤', '台彩'),
    ('台彩與國際盤', '台彩'),
    ('台彩／國際盤', '台彩'),
    ('台彩國際盤', '台彩'),
    ('台灣運彩＆國際盤', '台灣運彩'),
    ('台灣運彩與國際盤', '台灣運彩'),
    ('僅國際盤', '未達台灣運彩損益兩平門檻'),
    ('4 過 3 穩賺', '4 過 3 總派彩高於總投注'),
    ('哀兵必勝', '哀兵反彈'),
    ('、多莊家比價與', '與'),
)
_INTL_MARKERS: tuple[str, ...] = ('國際盤', '🌏')
# Per-sportsbook best lines (line shopping) are local-only: the public build never points at a book.
# The fields are dropped from the snapshot and release-note items describing the feature are left out.
_PUBLIC_DROP_KEYS: frozenset[str] = frozenset((
    'best_home_spread', 'best_home_book', 'best_away_spread', 'best_away_book',
    'best_over_total', 'best_over_book', 'best_under_total', 'best_under_book',
))
_PUBLIC_DROP_ITEM_MARKERS: tuple[str, ...] = ('多盤口比價', 'Line Shopping', '多莊家比價', '最佳買點')


def _public_text(text: str) -> str:
  for old, new in _PUBLIC_REPLACEMENTS:
    text = text.replace(old, new)
  return text


def _has_intl(text: str) -> bool:
  return any(m in text for m in _INTL_MARKERS)


def public_sanitize(obj: Any) -> Any:
  """Returns a sanitised deep copy for the public build (never mutates cached snapshot objects).

  List items that still mention the international book after rewriting are dropped (release-note
  highlights, bullet lists); any other string falls back to a neutral wording.
  """
  if isinstance(obj, dict):
    return {k: public_sanitize(v) for k, v in obj.items() if k not in _PUBLIC_DROP_KEYS}
  if isinstance(obj, list):
    out = []
    for item in obj:
      if isinstance(item, str):
        item = _public_text(item)
        if _has_intl(item) or any(m in item for m in _PUBLIC_DROP_ITEM_MARKERS):
          continue
        out.append(item)
      else:
        out.append(public_sanitize(item))
    return out
  if isinstance(obj, str):
    text = _public_text(obj)
    if _has_intl(text):
      text = text.replace('🌏', '').replace('國際盤', '參考盤口')
    return text
  return obj


def public_releases_js() -> str:
  data = public_sanitize(release_mgr.load_releases())
  return 'window.NBA_RELEASES = ' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n'


def is_stale() -> bool:
  if not os.path.isfile(OUT_HTML):
    return True
  out_m = os.path.getmtime(OUT_HTML)
  watch = [config.SNAPSHOT_JSON, release_mgr.RELEASES_JSON]
  for rel in release_mgr.tracked_paths():
    if rel.startswith('static/'):
      watch.append(os.path.join(ROOT_DIR, rel))
  for fp in watch:
    if os.path.isfile(fp) and os.path.getmtime(fp) > out_m:
      return True
  return False


_SIMPLE_DROP_TOP_KEYS: frozenset[str] = frozenset((
    'daily_parlays', 'player_stats', 'stat_leaders', 'team_trad_stats',
    'injuries', 'news', 'evolution',
))


def build_all() -> str:
  os.makedirs(config.DIST_DIR, exist_ok=True)
  snap = public_sanitize(snapshot.load_cached_snapshot())
  if isinstance(snap, dict):
    snap = {k: v for k, v in snap.items() if k not in _SIMPLE_DROP_TOP_KEYS}

  index_fp = os.path.join(config.STATIC_DIR, 'index.html')
  css_fp = os.path.join(config.STATIC_DIR, 'app.css')
  with open(index_fp, encoding='utf-8') as f:
    html = f.read()
  with open(css_fp, encoding='utf-8') as f:
    css = f.read()

  # Inline CSS
  html = re.sub(
      r'<link[^>]+href="[^"]*app\.css[^"]*"[^>]*>',
      lambda _: f'<style>\n{css}\n</style>',
      html,
      count=1,
  )

  # Find all <script src="..."> in order and inline them after the static flag + JSON snapshot
  script_tags = list(re.finditer(r'<script[^>]+src="([^"]+)"[^>]*></script>', html))
  # The snapshot ships as inert JSON (parsed once by app.js); '<' only occurs inside JSON strings, so
  # escaping it keeps any '</script>' / '<!--' sequence from terminating the data block.
  snap_json = json.dumps(snap, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
  inlined_parts = [
      '<script>window.NBA_STATIC_ONLY = true;</script>',
      '<script id="staticSnapshot" type="application/json">' + snap_json + '</script>',
  ]
  for m in script_tags:
    src = m.group(1).split('?', 1)[0].lstrip('/')
    js_fp = os.path.join(config.STATIC_DIR, src.removeprefix('static/'))
    if not os.path.isfile(js_fp):
      js_fp = os.path.join(ROOT_DIR, src)
    if os.path.basename(js_fp) == 'releases.js':
      release_mgr.write_releases_js()
      # Public edition: embed the filtered release history instead of the local releases.js.
      inlined_parts.append('<script>\n' + _escape_script(public_releases_js()) + '\n</script>')
    elif os.path.isfile(js_fp):
      with open(js_fp, encoding='utf-8') as jf:
        inlined_parts.append('<script>\n' + _escape_script(jf.read()) + '\n</script>')

  if script_tags:
    first_start = script_tags[0].start()
    last_end = script_tags[-1].end()
    html = html[:first_start] + '\n'.join(inlined_parts) + html[last_end:]

  low = html.lower()
  for tok in FORBIDDEN_TOKENS:
    if tok.lower() in low:
      raise RuntimeError(f'Public HTML leak guard triggered on token: {tok}')

  tmp = OUT_HTML + '.tmp'
  with open(tmp, 'w', encoding='utf-8') as f:
    f.write(html)
  os.replace(tmp, OUT_HTML)
  return OUT_HTML


if __name__ == '__main__':
  p = build_all()
  print(f'Built {p} ({os.path.getsize(p):,} bytes)')
