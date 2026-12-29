#!/usr/bin/env python3
"""Action Network multi-book odds consensus, Line Shopping best lines, and public ticket/money splits."""
from __future__ import annotations

import datetime as dt
from typing import Any

import net
import teams

SCOREBOARD_URL = (
    'https://api.actionnetwork.com/web/v2/scoreboard/nba'
    '?bookIds=15,30,68,69,75,79,123&date={ymd}'
)

BOOK_NAMES: dict[str, str] = {
    '15': 'Consensus',
    '30': 'Open',
    '68': 'DraftKings',
    '69': 'FanDuel',
    '75': 'BetMGM',
    '79': 'Bet365',
    '123': 'Caesars',
}
RETAIL_BOOK_IDS = ('68', '69', '75', '79', '123')


def _safe_float(v: Any) -> float | None:
  if v is None or v == '':
    return None
  try:
    return float(v)
  except (TypeError, ValueError):
    return None


def _safe_int(v: Any) -> int | None:
  f = _safe_float(v)
  return int(round(f)) if f is not None else None


def fetch_multibook_for_date(et_date: dt.date) -> dict[tuple[str, str, str], dict[str, Any]]:
  """Fetches 7-book odds, best Line Shopping lines, and ticket/money splits for a US Eastern date."""
  et_str = et_date.strftime('%Y-%m-%d')
  ymd = et_date.strftime('%Y%m%d')
  try:
    data = net.fetch_json(SCOREBOARD_URL.format(ymd=ymd), timeout=10.0, retries=2)
  except Exception:  # pylint: disable=broad-except
    return {}
  if not isinstance(data, dict):
    return {}

  out: dict[tuple[str, str, str], dict[str, Any]] = {}
  for g in data.get('games') or []:
    ts = {t.get('id'): teams.norm_team(t.get('abbr')) for t in (g.get('teams') or [])}
    h_abbr = ts.get(g.get('home_team_id')) or ''
    a_abbr = ts.get(g.get('away_team_id')) or ''
    if h_abbr not in teams.TEAMS or a_abbr not in teams.TEAMS:
      continue

    mkts = g.get('markets') or {}
    c15 = (mkts.get('15') or {}).get('event') or {}
    sp_h_c = next(
        (s for s in (c15.get('spread') or []) if s.get('side') == 'home' and abs(_safe_float(s.get('value')) or 99.0) <= 35.0),
        None,
    )
    ou_o_c = next(
        (t for t in (c15.get('total') or []) if t.get('side') == 'over' and 175.0 <= (_safe_float(t.get('value')) or 0.0) <= 280.0),
        None,
    )

    cons_sp = _safe_float(sp_h_c.get('value')) if sp_h_c else None
    cons_tot = _safe_float(ou_o_c.get('value')) if ou_o_c else None

    h_tkt = _safe_int(((sp_h_c.get('bet_info') or {}).get('tickets') or {}).get('percent')) if sp_h_c else None
    h_mon = _safe_int(((sp_h_c.get('bet_info') or {}).get('money') or {}).get('percent')) if sp_h_c else None
    o_tkt = _safe_int(((ou_o_c.get('bet_info') or {}).get('tickets') or {}).get('percent')) if ou_o_c else None
    o_mon = _safe_int(((ou_o_c.get('bet_info') or {}).get('money') or {}).get('percent')) if ou_o_c else None

    books: dict[str, dict[str, Any]] = {}
    best_h_sp: float | None = None
    best_h_book = ''
    best_a_sp: float | None = None
    best_a_book = ''
    best_ov_tot: float | None = None
    best_ov_book = ''
    best_un_tot: float | None = None
    best_un_book = ''

    for bid in RETAIL_BOOK_IDS:
      ev = (mkts.get(bid) or {}).get('event') or {}
      if not ev:
        continue
      bname = BOOK_NAMES.get(bid, bid)
      sp_h = next(
          (
              s for s in (ev.get('spread') or [])
              if s.get('side') == 'home'
              and _safe_float(s.get('value')) is not None
              and abs(_safe_float(s.get('value')) or 0.0) <= 35.0
              and (cons_sp is None or abs((_safe_float(s.get('value')) or 0.0) - cons_sp) <= 6.0)
          ),
          None,
      )
      sp_a = next(
          (
              s for s in (ev.get('spread') or [])
              if s.get('side') == 'away'
              and _safe_float(s.get('value')) is not None
              and abs(_safe_float(s.get('value')) or 0.0) <= 35.0
              and (cons_sp is None or abs((_safe_float(s.get('value')) or 0.0) + cons_sp) <= 6.0)
          ),
          None,
      )
      ou_o = next(
          (
              t for t in (ev.get('total') or [])
              if t.get('side') == 'over'
              and 175.0 <= (_safe_float(t.get('value')) or 0.0) <= 280.0
              and (cons_tot is None or abs((_safe_float(t.get('value')) or 0.0) - cons_tot) <= 8.0)
          ),
          None,
      )
      ou_u = next(
          (
              t for t in (ev.get('total') or [])
              if t.get('side') == 'under'
              and 175.0 <= (_safe_float(t.get('value')) or 0.0) <= 280.0
              and (cons_tot is None or abs((_safe_float(t.get('value')) or 0.0) - cons_tot) <= 8.0)
          ),
          None,
      )

      h_val = _safe_float(sp_h.get('value')) if sp_h else None
      a_val = _safe_float(sp_a.get('value')) if sp_a else (-h_val if h_val is not None else None)
      tot_val = _safe_float(ou_o.get('value')) if ou_o else (_safe_float(ou_u.get('value')) if ou_u else None)

      books[bname] = {
          'spread_home': h_val,
          'home_odds': _safe_int(sp_h.get('odds')) if sp_h else None,
          'away_odds': _safe_int(sp_a.get('odds')) if sp_a else None,
          'total': tot_val,
          'over_odds': _safe_int(ou_o.get('odds')) if ou_o else None,
          'under_odds': _safe_int(ou_u.get('odds')) if ou_u else None,
      }
      if h_val is not None and (best_h_sp is None or h_val > best_h_sp):
        best_h_sp = h_val
        best_h_book = bname
      if a_val is not None and (best_a_sp is None or a_val > best_a_sp):
        best_a_sp = a_val
        best_a_book = bname
      if tot_val is not None and tot_val > 0:
        if best_ov_tot is None or tot_val < best_ov_tot:
          best_ov_tot = tot_val
          best_ov_book = bname
        if best_un_tot is None or tot_val > best_un_tot:
          best_un_tot = tot_val
          best_un_book = bname

    out[(et_str, a_abbr, h_abbr)] = {
        'et_date': et_str,
        'away_abbr': a_abbr,
        'home_abbr': h_abbr,
        'cons_spread_home': cons_sp,
        'cons_total': cons_tot,
        'best_home_spread': best_h_sp,
        'best_home_book': best_h_book,
        'best_away_spread': best_a_sp,
        'best_away_book': best_a_book,
        'best_over_total': best_ov_tot,
        'best_over_book': best_ov_book,
        'best_under_total': best_un_tot,
        'best_under_book': best_un_book,
        'home_tickets_pct': h_tkt,
        'home_money_pct': h_mon,
        'over_tickets_pct': o_tkt,
        'over_money_pct': o_mon,
        'books': books,
    }
  return out
