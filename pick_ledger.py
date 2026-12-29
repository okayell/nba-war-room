#!/usr/bin/env python3
"""Pre-game frozen pick ledger (賽前凍結戰績) and the watch group (次選觀察組).

`model_engine.run_walk_forward_and_predict()` replays the whole season with the current code on
every sync and rewrites `predictions`, so the headline win rate is a backtest that moves whenever
the model changes. This module keeps the record that cannot move:

* At the 23:00 TW final odds lock every market of tonight's slate is copied into `pick_ledger`
  exactly as shown to the user (tier, side, locked line, edge). Rows are insert-only and carry a
  hash of their pick fields; later replays never touch them.
* After the game each row is graded against its own frozen line.
* Markets the model passes on, but whose edge is within reach of the recommendation threshold, are
  frozen as tier WATCH: tracked on their own and never counted in the official record.

CLI (run from the tool directory):
  python3 pick_ledger.py status            # frozen record as JSON
  python3 pick_ledger.py freeze [--force]  # catch-up freeze of tonight's locked slate + snapshot
  python3 pick_ledger.py grade             # re-grade finished rows + snapshot
"""
from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import re
import sqlite3
import sys
from typing import Any

import config
import db
import model_engine
import teams

MARKETS = ('ATS', 'OU')
OFFICIAL_TIERS = ('STRONG', 'LEAN')
TIERS = ('STRONG', 'LEAN', 'WATCH', 'PASS')
SIDES = {'ATS': ('HOME', 'AWAY'), 'OU': ('OVER', 'UNDER')}
GROUP_KEYS = ('STRONG', 'LEAN', 'REC', 'WATCH', 'WATCH_ATS', 'WATCH_OU', 'PASS')

# Watch group = markets the model passes on although the edge reached these floors: one notch below
# the official lean thresholds (0.60 / 0.80), or at the threshold without two agreeing factors.
# Fixed on 2026-12-06 before any row was frozen; never tune them against the frozen record.
WATCH_MIN_EDGE = {'ATS': 0.40, 'OU': 0.60}
# Reference bar for promoting the watch group to official picks (a person decides, never automatic).
PROMOTE_MIN_GRADED = 100
PROMOTE_MIN_WIN_RATE = round(100.0 / config.TW_LOTTERY_DEFAULT_ODDS, 2)

# A stored prediction counts as "the one shown at the lock" only if the replay that wrote it ran
# within this many seconds after the final odds capture of the same evening cycle.
MAX_REPLAY_LAG_SEC = 30 * 60
# A game played this many hours away from its frozen tip-off was rescheduled: its rows are VOID.
VOID_TIPOFF_SHIFT_HOURS = 12

_FINAL_STAMP_RE = re.compile(r'^(\d{4}-\d{2}-\d{2}) \d{2}:\d{2} 定盤$')
_SHA_FIELDS = ('game_id', 'market', 'tier', 'side', 'line', 'edge', 'model_version', 'locked_stamp', 'frozen_at')


def _parse_utc(raw: Any) -> dt.datetime | None:
  try:
    out = dt.datetime.fromisoformat(str(raw or '').replace('Z', '+00:00'))
  except ValueError:
    return None
  return out if out.tzinfo else out.replace(tzinfo=config.TZ_UTC)


def _parse_tw(raw: Any) -> dt.datetime | None:
  try:
    return dt.datetime.strptime(str(raw or '')[:19], '%Y-%m-%d %H:%M:%S').replace(tzinfo=config.TZ_TW)
  except ValueError:
    return None


def final_lock_cycle(stamp: Any) -> dt.date | None:
  """Returns the evening-cycle date of a `YYYY-MM-DD 23:00 定盤` stamp, else None (初盤 / empty / archived)."""
  m = _FINAL_STAMP_RE.match(str(stamp or ''))
  if not m:
    return None
  try:
    return dt.date.fromisoformat(m.group(1))
  except ValueError:
    return None


def next_final_capture(cycle: dt.date) -> dt.datetime:
  """The following evening's final capture: lines of games tipping before it can no longer move."""
  hh, mm = (int(x) for x in config.ODDS_CAPTURE_TW_TIME.split(':'))
  return dt.datetime.combine(cycle + dt.timedelta(days=1), dt.time(hh, mm), tzinfo=config.TZ_TW)


def market_view(market: str, pred: dict[str, Any]) -> dict[str, Any] | None:
  """Classifies one market of a `predictions` row: official tier, WATCH or PASS, with side and line.

  For WATCH / PASS the side is the one the model leans to (same rule as the page's 「微偏」 label).
  Returns None when the market has no line yet.
  """
  if market == 'ATS':
    line = pred.get('book_spread_home')
    if line is None:
      return None
    tier = pred.get('ats_tier') or 'PASS'
    pick = pred.get('ats_pick') or 'PASS'
    edge = float(pred.get('ats_edge') or 0.0)
    lean = 'HOME' if float(pred.get('pred_margin_home') or 0.0) + float(line) >= 0 else 'AWAY'
  else:
    line = pred.get('book_total')
    if not line:
      return None
    tier = pred.get('ou_tier') or 'PASS'
    pick = pred.get('ou_pick') or 'PASS'
    edge = float(pred.get('ou_edge') or 0.0)
    lean = 'OVER' if float(pred.get('pred_total') or 0.0) >= float(line) else 'UNDER'
  if tier in OFFICIAL_TIERS and pick in SIDES[market]:
    side = pick
  else:
    side = lean
    tier = 'WATCH' if edge >= WATCH_MIN_EDGE[market] - 1e-9 else 'PASS'
  return {'market': market, 'tier': tier, 'side': side, 'line': float(line), 'edge': round(edge, 2)}


def grade_pick(market: str, side: str, line: float, home_score: int, away_score: int) -> str:
  """Grades one pick against its own line: WIN | LOSS | PUSH (same rules as espn.compute_outcomes)."""
  hs, as_ = int(home_score), int(away_score)
  if market == 'ATS':
    diff = round((hs - as_) + float(line), 2)
    won = (diff > 0) == (side == 'HOME')
  else:
    diff = round((hs + as_) - float(line), 2)
    won = (diff > 0) == (side == 'OVER')
  if diff == 0:
    return 'PUSH'
  return 'WIN' if won else 'LOSS'


def replay_result(market: str, side: str, game: dict[str, Any]) -> str | None:
  """Result of `side` in the replayed (backtest) record, from the game's settled ATS / O/U outcome."""
  winner = game.get('ats_winner') if market == 'ATS' else game.get('ou_result')
  if winner == 'PUSH':
    return 'PUSH'
  if winner in SIDES[market]:
    return 'WIN' if winner == side else 'LOSS'
  return None


def new_groups() -> dict[str, dict[str, int]]:
  return {k: {'w': 0, 'l': 0, 'p': 0, 'void': 0, 'pending': 0} for k in GROUP_KEYS}


def tally(groups: dict[str, dict[str, int]], market: str, tier: str, result: str | None) -> None:
  """Adds one graded (or pending) market to its tier group; REC = STRONG + LEAN, WATCH split by market."""
  keys = [tier]
  if tier in OFFICIAL_TIERS:
    keys.append('REC')
  elif tier == 'WATCH':
    keys.append('WATCH_' + market)
  slot = {'WIN': 'w', 'LOSS': 'l', 'PUSH': 'p', 'VOID': 'void'}.get(result or '', 'pending')
  for k in keys:
    if k in groups:
      groups[k][slot] += 1


def finish_groups(groups: dict[str, dict[str, int]]) -> dict[str, dict[str, Any]]:
  out: dict[str, dict[str, Any]] = {}
  for k, g in groups.items():
    n = g['w'] + g['l']
    out[k] = dict(g, n=n, win_rate=round(g['w'] / n * 100.0, 1) if n else None)
  return out


def _pick_sha(row: dict[str, Any]) -> str:
  parts = []
  for k in _SHA_FIELDS:
    v = row[k]
    parts.append(f'{float(v):.2f}' if k in ('line', 'edge') else str(v))
  return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()


def _replay_time(conn: sqlite3.Connection) -> dt.datetime | None:
  row = conn.execute("SELECT updated_at FROM model_state WHERE state_key = 'model_params'").fetchone()
  return _parse_tw(row['updated_at']) if row else None


def freeze_pregame_picks(
    conn: sqlite3.Connection,
    now_tw: dt.datetime | None = None,
    require_fresh: bool = True,
) -> dict[str, int]:
  """Copies tonight's final-locked slate from `predictions` into `pick_ledger` (insert-only).

  A game qualifies when it is still SCHEDULED, has real teams, carries a `23:00 定盤` stamp and tips
  off before the next evening's capture (so its line cannot move again). With `require_fresh` the
  stored prediction must come from the replay that ran right after that lock; a later replay (e.g.
  06:40 with newer injuries against the stale 23:00 line) is refused so the record stays honest.
  """
  now = now_tw or dt.datetime.now(config.TZ_TW)
  frozen_at = now.strftime('%Y-%m-%d %H:%M:%S')
  out = {
      'frozen_rows': 0, 'frozen_games': 0, 'already': 0, 'not_tonight': 0, 'started': 0,
      'unknown_team': 0, 'stale_replay': 0, 'no_line': 0, 'line_mismatch': 0,
  }
  replay_at = _replay_time(conn)
  lock_times = {
      r['fetch_key']: _parse_tw(r['updated_at'])
      for r in conn.execute("SELECT fetch_key, updated_at FROM fetch_log WHERE source = 'odds_2300_tw'").fetchall()
  }
  existing = {(r['game_id'], r['market']) for r in conn.execute('SELECT game_id, market FROM pick_ledger').fetchall()}
  agree_cut = float(model_engine.default_model_params()['thresholds']['lean_agree_contrib'])

  games = conn.execute(
      """
      SELECT game_id, et_date, tw_date, tipoff_utc, away_abbr, home_abbr,
             close_spread_home, close_total, odds_locked_tw
      FROM games WHERE status = 'SCHEDULED' ORDER BY tipoff_utc ASC, game_id ASC
      """
  ).fetchall()
  for g in games:
    cycle = final_lock_cycle(g['odds_locked_tw'])
    tip = _parse_utc(g['tipoff_utc'])
    if cycle is None or tip is None or tip >= next_final_capture(cycle):
      out['not_tonight'] += 1
      continue
    if tip <= now:
      out['started'] += 1
      continue
    if g['home_abbr'] not in teams.TEAMS or g['away_abbr'] not in teams.TEAMS:
      out['unknown_team'] += 1
      continue
    if require_fresh:
      lock_at = lock_times.get(cycle.isoformat())
      lag = (replay_at - lock_at).total_seconds() if (replay_at and lock_at) else -1.0
      if not 0 <= lag <= MAX_REPLAY_LAG_SEC:
        out['stale_replay'] += 1
        continue
    prow = conn.execute('SELECT * FROM predictions WHERE game_id = ?', (g['game_id'],)).fetchone()
    if not prow:
      out['no_line'] += 1
      continue
    pred = dict(prow)
    try:
      factors = json.loads(pred.get('factors_json') or '{}')
    except ValueError:
      factors = {}
    wrote = 0
    for market in MARKETS:
      if (g['game_id'], market) in existing:
        out['already'] += 1
        continue
      view = market_view(market, pred)
      if view is None:
        out['no_line'] += 1
        continue
      close = g['close_spread_home'] if market == 'ATS' else g['close_total']
      if close is None or abs(float(close) - view['line']) > 1e-6:
        # The prediction was not computed against the line that is locked right now.
        out['line_mismatch'] += 1
        continue
      contribs = factors.get('ats_contribs' if market == 'ATS' else 'ou_contribs') or {}
      sign = 1.0 if view['side'] in ('HOME', 'OVER') else -1.0
      agree = sum(1 for v in contribs.values() if float(v) * sign > 0 and abs(float(v)) >= agree_cut)
      cal = factors.get('calibration') or {}
      if view['tier'] in OFFICIAL_TIERS:
        win_prob = cal.get('ats_win_prob' if market == 'ATS' else 'ou_win_prob')
        units = float(pred.get('rec_units_ats' if market == 'ATS' else 'rec_units_ou') or 0.0)
      else:
        win_prob = model_engine.calibrated_win_prob_pct(
            view['edge'], scale=4.2 if market == 'ATS' else 4.4, cap=66.0 if market == 'ATS' else 65.5,
        )
        units = 0.0
      row = {
          'game_id': g['game_id'], 'market': market,
          'et_date': g['et_date'], 'tw_date': g['tw_date'], 'tipoff_utc': g['tipoff_utc'],
          'away_abbr': g['away_abbr'], 'home_abbr': g['home_abbr'],
          'tier': view['tier'], 'side': view['side'], 'line': view['line'], 'edge': view['edge'],
          'agree': agree, 'win_prob': win_prob, 'rec_units': units,
          'model_version': pred.get('model_version') or '',
          'contribs_json': json.dumps(contribs, ensure_ascii=False, separators=(',', ':')),
          'guardrails_json': pred.get('guardrails_json') or '[]',
          'locked_stamp': g['odds_locked_tw'], 'frozen_at': frozen_at,
      }
      row['pick_sha'] = _pick_sha(row)
      cols = list(row.keys())
      cur = conn.execute(
          f"INSERT OR IGNORE INTO pick_ledger({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
          [row[c] for c in cols],
      )
      wrote += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    if wrote:
      out['frozen_rows'] += wrote
      out['frozen_games'] += 1
  conn.commit()
  return out


def grade_frozen_picks(conn: sqlite3.Connection, now_str: str | None = None) -> int:
  """Re-derives every frozen row's result from the final score and its own line; returns rows changed.

  Only the result columns are written. Results follow the game row, so score corrections and
  reschedules heal on the next sync; the pick fields are never touched.
  """
  stamp = now_str or dt.datetime.now(config.TZ_TW).strftime('%Y-%m-%d %H:%M:%S')
  rows = conn.execute(
      """
      SELECT l.game_id, l.market, l.side, l.line, l.tipoff_utc AS frozen_tip,
             l.result, l.final_home_score, l.final_away_score,
             g.status, g.home_score, g.away_score, g.tipoff_utc AS cur_tip
      FROM pick_ledger l LEFT JOIN games g ON g.game_id = l.game_id
      """
  ).fetchall()
  changed = 0
  for r in rows:
    if r['status'] is None:
      continue
    result: str | None = None
    hs = as_ = None
    if r['status'] == 'FINAL':
      hs, as_ = r['home_score'], r['away_score']
      t0, t1 = _parse_utc(r['frozen_tip']), _parse_utc(r['cur_tip'])
      moved = bool(t0 and t1 and abs((t1 - t0).total_seconds()) > VOID_TIPOFF_SHIFT_HOURS * 3600)
      if hs is None or as_ is None or int(hs) + int(as_) <= 0:
        result, hs, as_ = 'VOID', None, None
      elif moved:
        result = 'VOID'
      else:
        result = grade_pick(r['market'], r['side'], r['line'], hs, as_)
    if (result, hs, as_) != (r['result'], r['final_home_score'], r['final_away_score']):
      conn.execute(
          'UPDATE pick_ledger SET result = ?, final_home_score = ?, final_away_score = ?, graded_at = ? '
          'WHERE game_id = ? AND market = ?',
          (result, hs, as_, stamp if result else '', r['game_id'], r['market']),
      )
      changed += 1
  conn.commit()
  return changed


def ledger_summary(conn: sqlite3.Connection) -> dict[str, Any]:
  """Frozen record per group for the snapshot / CLI. Empty-safe when the table does not exist yet."""
  groups = new_groups()
  started = last = ''
  n_rows = 0
  game_ids: set[str] = set()
  try:
    rows = conn.execute('SELECT game_id, market, tier, result, tw_date, frozen_at FROM pick_ledger').fetchall()
  except sqlite3.OperationalError:
    rows = []
  for r in rows:
    n_rows += 1
    game_ids.add(r['game_id'])
    tally(groups, r['market'], r['tier'], r['result'])
    started = min(started, r['tw_date']) if started else r['tw_date']
    last = max(last, r['frozen_at'])
  return {
      'started_tw': started,
      'last_frozen_at': last,
      'rows': n_rows,
      'games': len(game_ids),
      'watch_min_edge': dict(WATCH_MIN_EDGE),
      'promote_min_graded': PROMOTE_MIN_GRADED,
      'promote_min_win_rate': PROMOTE_MIN_WIN_RATE,
      'groups': finish_groups(groups),
  }


def rows_by_game(conn: sqlite3.Connection) -> dict[str, dict[str, dict[str, Any]]]:
  """game_id -> market -> the frozen pick (compact) for the game cards."""
  out: dict[str, dict[str, dict[str, Any]]] = {}
  try:
    rows = conn.execute(
        'SELECT game_id, market, tier, side, line, edge, result, frozen_at, model_version FROM pick_ledger'
    ).fetchall()
  except sqlite3.OperationalError:
    return out
  for r in rows:
    out.setdefault(r['game_id'], {})[r['market']] = {
        'tier': r['tier'], 'side': r['side'], 'line': r['line'], 'edge': r['edge'],
        'result': r['result'], 'frozen_at': r['frozen_at'], 'model_version': r['model_version'],
    }
  return out


def recent_rows(conn: sqlite3.Connection, limit: int = 40) -> list[dict[str, Any]]:
  """Latest official + watch rows (PASS omitted), newest first, for the ledger table."""
  try:
    rows = conn.execute(
        """
        SELECT game_id, market, tw_date, away_abbr, home_abbr, tier, side, line, edge, result, frozen_at
        FROM pick_ledger WHERE tier != 'PASS'
        ORDER BY tipoff_utc DESC, game_id DESC, market ASC LIMIT ?
        """,
        (int(limit),),
    ).fetchall()
  except sqlite3.OperationalError:
    return []
  return [dict(r) for r in rows]


def verify_integrity(conn: sqlite3.Connection) -> list[str]:
  """Returns human-readable violations of the ledger's invariants (empty list = intact)."""
  issues: list[str] = []
  for r in conn.execute('SELECT * FROM pick_ledger ORDER BY tipoff_utc, game_id, market').fetchall():
    row = dict(r)
    tag = f"{row['game_id']}/{row['market']}"
    if row['market'] not in MARKETS or row['tier'] not in TIERS or row['side'] not in SIDES.get(row['market'], ()):
      issues.append(f'{tag}: invalid market / tier / side ({row["market"]}, {row["tier"]}, {row["side"]})')
      continue
    if _pick_sha(row) != row['pick_sha']:
      issues.append(f'{tag}: pick fields changed after the freeze (hash mismatch)')
    tip, fz = _parse_utc(row['tipoff_utc']), _parse_tw(row['frozen_at'])
    if not tip or not fz or fz >= tip:
      issues.append(f'{tag}: frozen at {row["frozen_at"]}, not before tip-off {row["tipoff_utc"]}')
    if row['home_abbr'] not in teams.TEAMS or row['away_abbr'] not in teams.TEAMS:
      issues.append(f'{tag}: unknown team {row["away_abbr"]}@{row["home_abbr"]}')
    if row['result'] in ('WIN', 'LOSS', 'PUSH'):
      hs, as_ = row['final_home_score'], row['final_away_score']
      if hs is None or as_ is None or grade_pick(row['market'], row['side'], row['line'], hs, as_) != row['result']:
        issues.append(f'{tag}: result {row["result"]} does not follow from {as_}-{hs} and line {row["line"]}')
    elif row['result'] not in (None, 'VOID'):
      issues.append(f'{tag}: invalid result {row["result"]}')
  return issues


def _main(argv: list[str]) -> int:
  cmd = argv[1] if len(argv) > 1 else 'status'
  if cmd not in ('status', 'freeze', 'grade'):
    print(__doc__)
    return 2
  if cmd == 'status':
    conn = db.connect()
    try:
      print(json.dumps(ledger_summary(conn), ensure_ascii=False, indent=2))
    finally:
      conn.close()
    return 0

  # freeze / grade write to the DB: take the same cross-process lock as updater.sync_all().
  lock_fd = open(config.LOCK_FILE, 'w', encoding='utf-8')
  try:
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
  except BlockingIOError:
    lock_fd.close()
    print('A sync is running; try again once it has finished.')
    return 1
  try:
    import snapshot  # pylint: disable=import-outside-toplevel  (snapshot imports this module)
    conn = db.connect()
    try:
      if cmd == 'freeze':
        res = freeze_pregame_picks(conn, require_fresh='--force' not in argv)
        print('freeze:', json.dumps(res, ensure_ascii=False))
      print('graded rows changed:', grade_frozen_picks(conn))
      snapshot.build_and_save_snapshot(conn)
      print(json.dumps(ledger_summary(conn)['groups'], ensure_ascii=False))
    finally:
      conn.close()
  finally:
    fcntl.flock(lock_fd, fcntl.LOCK_UN)
    lock_fd.close()
  return 0


if __name__ == '__main__':
  sys.exit(_main(sys.argv))
