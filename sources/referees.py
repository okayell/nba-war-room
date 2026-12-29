#!/usr/bin/env python3
"""Official NBA Referee Assignments scraper (published daily ~9:00 AM ET / 22:00 TW)."""
from __future__ import annotations

import re
from typing import Any

import net
import teams

NBA_REF_ASSIGNMENTS_URL = 'https://official.nba.com/referee-assignments/'


def clean_ref_name(raw: str | None) -> str:
  """Strips jersey number tags like '(#50)' and normalizes whitespace."""
  s = net.clean_str(raw)
  s = re.sub(r'\s*\(#\d+\)\s*', '', s)
  return re.sub(r'\s+', ' ', s).strip()


def parse_assignments_html(html_text: str) -> dict[tuple[str, str], dict[str, Any]]:
  """Parses NBA official referee assignment table into {(away_abbr, home_abbr): crew_dict}."""
  if not html_text:
    return {}
  tables = re.findall(r'<table[^>]*>.*?</table>', html_text, re.S | re.I)
  target_tbl = ''
  for tb in tables:
    if 'Crew Chief' in tb and 'Umpire' in tb:
      target_tbl = tb
      break
  if not target_tbl:
    return {}

  out: dict[tuple[str, str], dict[str, Any]] = {}
  rows = re.findall(r'<tr[^>]*>(.*?)</tr>', target_tbl, re.S | re.I)
  for r in rows:
    cells = [net.clean_str(c) for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, re.S | re.I)]
    if len(cells) < 4:
      continue
    matchup = cells[0]
    if '@' not in matchup or matchup.lower().startswith('game'):
      continue
    away_raw, home_raw = matchup.split('@', 1)
    a_abbr = teams.norm_team(away_raw.strip())
    h_abbr = teams.norm_team(home_raw.strip())
    if a_abbr not in teams.TEAMS or h_abbr not in teams.TEAMS:
      continue
    chief = clean_ref_name(cells[1])
    ref = clean_ref_name(cells[2])
    ump = clean_ref_name(cells[3])
    officials = [x for x in (chief, ref, ump) if x]
    if not officials:
      continue
    out[(a_abbr, h_abbr)] = {
        'away_abbr': a_abbr,
        'home_abbr': h_abbr,
        'crew_chief': chief,
        'referee': ref,
        'umpire': ump,
        'officials': officials,
        'source': 'NBA_OFFICIAL',
    }
  return out


def fetch_today_referee_assignments() -> dict[tuple[str, str], dict[str, Any]]:
  """Fetches tonight's official NBA referee assignments from official.nba.com."""
  try:
    raw = net.fetch_text(NBA_REF_ASSIGNMENTS_URL, timeout=10.0, retries=2)
  except Exception:  # pylint: disable=broad-except
    return {}
  return parse_assignments_html(raw)
