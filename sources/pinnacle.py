#!/usr/bin/env python3
"""Pinnacle (Arcadia public read-only API) NBA sharp odds collector & no-vig fair-line converter."""
from __future__ import annotations

import datetime as dt
from typing import Any

import config
import net
import teams

MATCHUPS_URL = 'https://guest.api.arcadia.pinnacle.com/0.1/leagues/487/matchups'
MARKETS_URL = 'https://guest.api.arcadia.pinnacle.com/0.1/leagues/487/markets/straight'


def american_to_prob(odds: float | int | None) -> float | None:
  if odds is None:
    return None
  try:
    o = float(odds)
  except (TypeError, ValueError):
    return None
  if o == 0:
    return None
  return (-o) / (-o + 100.0) if o < 0 else 100.0 / (o + 100.0)


def devig_two_way(odds_a: float | int | None, odds_b: float | int | None) -> tuple[float, float, float]:
  """Returns (no_vig_prob_a, no_vig_prob_b, vig_pct) from two-way American odds."""
  pa = american_to_prob(odds_a)
  pb = american_to_prob(odds_b)
  if pa is None or pb is None or (pa + pb) <= 0:
    return 0.5, 0.5, 0.0
  tot = pa + pb
  vig_pct = max(0.0, (tot - 1.0) * 100.0)
  return pa / tot, pb / tot, round(vig_pct, 2)


def fair_spread_from_pinnacle(
    spread_home: float | None,
    home_odds: float | int | None,
    away_odds: float | int | None,
) -> tuple[float | None, float]:
  """Converts Pinnacle spread + two-way low-vig juice into a continuous no-vig fair home spread."""
  if spread_home is None:
    return None, 0.0
  p_home, _, vig = devig_two_way(home_odds, away_odds)
  # Around 50% in NBA (margin std ~11.5), 1 pt spread shift ~= 3.47% win probability
  delta_pts = max(-0.60, min(0.60, (p_home - 0.50) / 0.0347))
  # Higher p_home means home is slightly stronger than the listed line -> more negative home spread
  fair_sp = round(float(spread_home) - delta_pts, 2)
  return fair_sp, vig


def fair_total_from_pinnacle(
    total_line: float | None,
    over_odds: float | int | None,
    under_odds: float | int | None,
) -> tuple[float | None, float]:
  """Converts Pinnacle total + two-way low-vig juice into a continuous no-vig fair total."""
  if total_line is None or total_line <= 0:
    return None, 0.0
  p_over, _, vig = devig_two_way(over_odds, under_odds)
  # Around 50% in NBA (total std ~17.5), 1 pt total shift ~= 2.28% probability
  delta_pts = max(-0.75, min(0.75, (p_over - 0.50) / 0.0228))
  fair_tot = round(float(total_line) + delta_pts, 2)
  return fair_tot, vig


def fetch_nba_sharp_odds() -> dict[tuple[str, str, str], dict[str, Any]]:
  """Fetches live pre-game Pinnacle NBA main full-game lines keyed by (et_date, away_abbr, home_abbr)."""
  try:
    matchups = net.fetch_json(MATCHUPS_URL, timeout=10.0, retries=2)
    markets = net.fetch_json(MARKETS_URL, timeout=10.0, retries=2)
  except Exception:  # pylint: disable=broad-except
    return {}
  if not isinstance(matchups, list) or not isinstance(markets, list):
    return {}

  by_id: dict[int, dict[str, Any]] = {}
  for m in matchups:
    if not isinstance(m, dict):
      continue
    if m.get('type') != 'matchup' or m.get('isLive') or m.get('special'):
      continue
    ps = m.get('participants') or []
    if len(ps) != 2:
      continue
    home_p = next((p for p in ps if p.get('alignment') == 'home'), None)
    away_p = next((p for p in ps if p.get('alignment') == 'away'), None)
    if not home_p or not away_p:
      continue
    h_abbr = teams.norm_team(home_p.get('name'))
    a_abbr = teams.norm_team(away_p.get('name'))
    if h_abbr not in teams.TEAMS or a_abbr not in teams.TEAMS:
      continue
    start_raw = str(m.get('startTime') or '')
    try:
      dt_utc = dt.datetime.fromisoformat(start_raw.replace('Z', '+00:00')).astimezone(config.TZ_UTC)
      et_date = dt_utc.astimezone(config.TZ_ET).strftime('%Y-%m-%d')
    except ValueError:
      continue
    by_id[int(m['id'])] = {
        'et_date': et_date,
        'away_abbr': a_abbr,
        'home_abbr': h_abbr,
        'spread_prices': None,
        'total_prices': None,
    }

  for mk in markets:
    if not isinstance(mk, dict):
      continue
    mid = mk.get('matchupId')
    if mid not in by_id or mk.get('period') != 0 or mk.get('isAlternate'):
      continue
    mtype = mk.get('type')
    if mtype == 'spread' and by_id[mid]['spread_prices'] is None:
      by_id[mid]['spread_prices'] = mk.get('prices') or []
    elif mtype == 'total' and by_id[mid]['total_prices'] is None:
      by_id[mid]['total_prices'] = mk.get('prices') or []

  now_tw = dt.datetime.now(config.TZ_TW).strftime('%Y-%m-%d %H:%M')
  out: dict[tuple[str, str, str], dict[str, Any]] = {}
  for info in by_id.values():
    sp_list = info['spread_prices'] or []
    ou_list = info['total_prices'] or []
    hp = next((x for x in sp_list if x.get('designation') == 'home'), None)
    ap = next((x for x in sp_list if x.get('designation') == 'away'), None)
    op = next((x for x in ou_list if x.get('designation') == 'over'), None)
    up = next((x for x in ou_list if x.get('designation') == 'under'), None)
    if not hp and not op:
      continue

    pin_sp = float(hp['points']) if (hp and hp.get('points') is not None) else None
    pin_h_odds = int(hp['price']) if (hp and hp.get('price') is not None) else None
    pin_a_odds = int(ap['price']) if (ap and ap.get('price') is not None) else None
    fair_sp, sp_vig = fair_spread_from_pinnacle(pin_sp, pin_h_odds, pin_a_odds)

    pin_tot = float(op['points']) if (op and op.get('points') is not None) else None
    pin_o_odds = int(op['price']) if (op and op.get('price') is not None) else None
    pin_u_odds = int(up['price']) if (up and up.get('price') is not None) else None
    fair_tot, tot_vig = fair_total_from_pinnacle(pin_tot, pin_o_odds, pin_u_odds)

    key = (info['et_date'], info['away_abbr'], info['home_abbr'])
    out[key] = {
        'et_date': info['et_date'],
        'away_abbr': info['away_abbr'],
        'home_abbr': info['home_abbr'],
        'pin_spread_home': pin_sp,
        'pin_home_odds': pin_h_odds,
        'pin_away_odds': pin_a_odds,
        'pin_fair_spread_home': fair_sp,
        'pin_spread_vig': sp_vig,
        'pin_total': pin_tot,
        'pin_over_odds': pin_o_odds,
        'pin_under_odds': pin_u_odds,
        'pin_fair_total': fair_tot,
        'pin_total_vig': tot_vig,
        'pin_updated_tw': now_tw,
    }
  return out
