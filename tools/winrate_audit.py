#!/usr/bin/env python3
"""Read-only periodic win-rate & factor-health audit CLI for NBA War Room.

Usage:
  python3 tools/winrate_audit.py                  # audit data/nba_betting.db (or data/seed-nba.db.xz fallback)
  python3 tools/winrate_audit.py --replay         # run walk-forward replay on an isolated temp copy first
  python3 tools/winrate_audit.py --db path.db     # audit a specific SQLite file
  python3 tools/winrate_audit.py --replay --json  # emit machine-readable JSON report
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import lzma
import os
import shutil
import sqlite3
import sys
import tempfile
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
  sys.path.insert(0, ROOT)

import config  # pylint: disable=wrong-import-position
import model_engine  # pylint: disable=wrong-import-position
import pick_ledger  # pylint: disable=wrong-import-position

SEED_XZ_PATH = os.path.join(config.DATA_DIR, 'seed-nba.db.xz')
TW_ODDS = float(config.TW_LOTTERY_DEFAULT_ODDS)
INTL_ODDS = float(config.DEFAULT_DECIMAL_ODDS)
TW_BREAKEVEN_PCT = round(100.0 / TW_ODDS, 2)


def _pct(w: int, n: int) -> float | None:
  return round(w / n * 100.0, 2) if n > 0 else None


def _tw_roi_pct(w: int, l: int) -> float | None:
  n = w + l
  if n <= 0:
    return None
  return round(((w * (TW_ODDS - 1.0)) - l) / n * 100.0, 2)


def _unit_roi_pct(picks: list[dict[str, Any]]) -> tuple[float | None, float]:
  staked = sum(float(p['units']) for p in picks)
  pnl = sum(float(p['units']) * (INTL_ODDS - 1.0) if p['win'] else -float(p['units']) for p in picks)
  roi = round(pnl / staked * 100.0, 2) if staked > 0 else None
  return roi, round(pnl, 2)


def _max_drawdown_units(picks: list[dict[str, Any]]) -> float:
  eq = peak = mdd = 0.0
  for p in picks:
    u = float(p['units'])
    eq += u * (INTL_ODDS - 1.0) if p['win'] else -u
    if eq > peak:
      peak = eq
    dd = eq - peak
    if dd < mdd:
      mdd = dd
  return round(mdd, 2)


def _safe_json(raw: Any, default: Any) -> Any:
  if not raw:
    return default
  try:
    return json.loads(raw)
  except (TypeError, ValueError):
    return default


def _bucket_stats(picks: list[dict[str, Any]]) -> dict[str, Any]:
  n = len(picks)
  w = sum(1 for p in picks if p['win'])
  l = n - w
  tw_pnl = round(w * (TW_ODDS - 1.0) - l, 2)
  u_roi, u_pnl = _unit_roi_pct(picks)
  return {
      'w': w,
      'l': l,
      'n': n,
      'win_rate': _pct(w, n),
      'tw_roi_pct': _tw_roi_pct(w, l),
      'tw_pnl_u': tw_pnl,
      'intl_unit_roi_pct': u_roi,
      'intl_unit_pnl_u': u_pnl,
  }


def _prepare_db_path(requested_db: str | None, do_replay: bool, tmpdir: str) -> tuple[str, str]:
  """Copies the target DB (or decompresses seed) into tmpdir so auditing is strictly read-only."""
  if requested_db:
    src_path = os.path.abspath(requested_db)
    if not os.path.isfile(src_path):
      raise FileNotFoundError(f'Database not found: {src_path}')
    label = src_path
  elif os.path.isfile(config.DB_PATH) and os.path.getsize(config.DB_PATH) >= 4096:
    src_path = config.DB_PATH
    label = config.DB_PATH
  elif os.path.isfile(SEED_XZ_PATH):
    src_path = SEED_XZ_PATH
    label = f'{SEED_XZ_PATH} (compressed seed)'
  else:
    raise FileNotFoundError(f'Neither {config.DB_PATH} nor {SEED_XZ_PATH} exists.')

  dst_path = os.path.join(tmpdir, 'audit.db')
  if src_path.endswith('.xz'):
    with lzma.open(src_path, 'rb') as fin, open(dst_path, 'wb') as fout:
      shutil.copyfileobj(fin, fout)
  else:
    # Use SQLite backup API so WAL-mode live DBs produce a consistent snapshot without touching source
    src_conn = sqlite3.connect(f'file:{src_path}?mode=ro', uri=True)
    dst_conn = sqlite3.connect(dst_path)
    try:
      src_conn.backup(dst_conn)
    finally:
      dst_conn.close()
      src_conn.close()

  if do_replay:
    conn = sqlite3.connect(dst_path)
    conn.row_factory = sqlite3.Row
    try:
      model_engine.run_walk_forward_and_predict(conn)
    finally:
      conn.close()
  return dst_path, label


def run_audit(conn: sqlite3.Connection, source_label: str, replayed: bool) -> dict[str, Any]:
  alerts: list[str] = []

  # Load model params
  mp_row = conn.execute(
      "SELECT value_json, updated_at FROM model_state WHERE state_key = 'model_params'"
  ).fetchone()
  params = _safe_json(mp_row['value_json'], {}) if mp_row else model_engine.default_model_params()
  ats_weights = params.get('ats_weights') or {}
  ou_weights = params.get('ou_weights') or {}
  clv_summary = params.get('clv_summary') or {}

  # 1. Pick ledger (frozen real-world record)
  ledger = pick_ledger.ledger_summary(conn)
  ledger_groups = ledger.get('groups') or {}
  for gk, gv in ledger_groups.items():
    gv['tw_roi_pct'] = _tw_roi_pct(int(gv.get('w') or 0), int(gv.get('l') or 0))
  watch_checks = {}
  for wk in ('WATCH_ATS', 'WATCH_OU', 'WATCH'):
    gv = ledger_groups.get(wk) or {}
    gn = int(gv.get('n') or 0)
    gwr = gv.get('win_rate')
    ready = bool(gn >= pick_ledger.PROMOTE_MIN_GRADED and gwr is not None and gwr >= pick_ledger.PROMOTE_MIN_WIN_RATE)
    watch_checks[wk] = {
        'n': gn,
        'win_rate': gwr,
        'ready_to_promote': ready,
    }
    if ready:
      alerts.append(f'🔎 凍結帳本 {wk} 已達轉正門檻（{gn} 場 / {gwr:.1f}% >= {pick_ledger.PROMOTE_MIN_WIN_RATE}%），可人工評估是否納入正式推薦。')

  # 2. Full-season walk-forward predictions audit
  final_rows = conn.execute(
      """
      SELECT g.game_id, g.et_date, g.tw_date, g.close_spread_home, g.close_total,
             g.ats_winner, g.ats_cover_margin, g.ou_result AS g_ou_result, g.ou_margin,
             p.ats_tier, p.ats_pick, p.ats_edge, p.ats_result, p.rec_units_ats, p.ats_conf,
             p.ou_tier, p.ou_pick, p.ou_edge, p.ou_result AS p_ou_result, p.rec_units_ou, p.ou_conf,
             p.factors_json, p.error_tags_json, p.pred_margin_home, p.pred_total
      FROM games g
      JOIN predictions p ON g.game_id = p.game_id
      WHERE g.status = 'FINAL'
      ORDER BY g.et_date ASC, g.tipoff_utc ASC, g.game_id ASC
      """
  ).fetchall()

  sched_rows = conn.execute(
      """
      SELECT g.game_id, g.et_date, p.pred_margin_home, p.pred_total, p.ats_tier, p.ou_tier,
             p.rationale_zh, p.factors_json
      FROM games g
      LEFT JOIN predictions p ON g.game_id = p.game_id
      WHERE g.status = 'SCHEDULED'
      ORDER BY g.et_date ASC, g.game_id ASC
      """
  ).fetchall()
  sched_null_preds = sum(1 for r in sched_rows if r['pred_margin_home'] is None or r['pred_total'] is None)

  all_dates = sorted({str(r['et_date']) for r in final_rows})
  anchor_date_str = all_dates[-1] if all_dates else ''
  anchor_date = dt.date.fromisoformat(anchor_date_str) if anchor_date_str else None
  cut_14d = (anchor_date - dt.timedelta(days=13)).isoformat() if anchor_date else ''
  cut_30d = (anchor_date - dt.timedelta(days=29)).isoformat() if anchor_date else ''

  picks: list[dict[str, Any]] = []
  brier_sum = 0.0
  brier_n = 0
  error_tag_counts: dict[str, int] = {}

  # Per-factor accumulators (all & 30d)
  ats_fac_all: dict[str, dict[str, float]] = {k: {'w': 0, 'n': 0, 'mar': 0.0} for k in model_engine.ATS_FACTOR_META}
  ats_fac_30d: dict[str, dict[str, float]] = {k: {'w': 0, 'n': 0, 'mar': 0.0} for k in model_engine.ATS_FACTOR_META}
  ou_fac_all: dict[str, dict[str, float]] = {k: {'w': 0, 'n': 0, 'mar': 0.0} for k in model_engine.OU_FACTOR_META}
  ou_fac_30d: dict[str, dict[str, float]] = {k: {'w': 0, 'n': 0, 'mar': 0.0} for k in model_engine.OU_FACTOR_META}

  for r in final_rows:
    et_d = str(r['et_date'])
    in_30d = bool(cut_30d and et_d >= cut_30d)
    fac = _safe_json(r['factors_json'], {})
    cal = fac.get('calibration') or {}
    for tg in _safe_json(r['error_tags_json'], []):
      if tg and tg != 'MODEL_ON_TARGET':
        error_tag_counts[str(tg)] = error_tag_counts.get(str(tg), 0) + 1

    # Recommended picks
    if r['ats_tier'] in ('STRONG', 'LEAN') and r['ats_result'] in ('WIN', 'LOSS'):
      win = r['ats_result'] == 'WIN'
      units = float(r['rec_units_ats'] or (1.5 if r['ats_tier'] == 'STRONG' else 1.0))
      wp = float(cal.get('ats_win_prob', r['ats_conf'] or 50.0))
      brier_sum += (wp / 100.0 - (1.0 if win else 0.0)) ** 2
      brier_n += 1
      picks.append({
          'et_date': et_d, 'game_id': r['game_id'], 'market': 'ATS',
          'tier': r['ats_tier'], 'side': r['ats_pick'], 'win': win,
          'units': units, 'edge': float(r['ats_edge'] or 0.0),
      })
    if r['ou_tier'] in ('STRONG', 'LEAN') and r['p_ou_result'] in ('WIN', 'LOSS'):
      win = r['p_ou_result'] == 'WIN'
      units = float(r['rec_units_ou'] or (1.5 if r['ou_tier'] == 'STRONG' else 1.0))
      wp = float(cal.get('ou_win_prob', r['ou_conf'] or 50.0))
      brier_sum += (wp / 100.0 - (1.0 if win else 0.0)) ** 2
      brier_n += 1
      picks.append({
          'et_date': et_d, 'game_id': r['game_id'], 'market': 'OU',
          'tier': r['ou_tier'], 'side': r['ou_pick'], 'win': win,
          'units': units, 'edge': float(r['ou_edge'] or 0.0),
      })

    # Per-factor stats (mirroring model_engine thresholds: >=0.15 for ATS eff_raw, >=0.20 for OU raw)
    eff_ats = fac.get('ats_eff_raw') or fac.get('ats_raw') or {}
    if r['ats_winner'] in ('HOME', 'AWAY'):
      act_dir = 1.0 if r['ats_winner'] == 'HOME' else -1.0
      cm = float(r['ats_cover_margin']) if r['ats_cover_margin'] is not None else None
      for fk in model_engine.ATS_FACTOR_META:
        sig = float(eff_ats.get(fk, 0.0) or 0.0)
        if abs(sig) < 0.15:
          continue
        hit = 1 if (sig * act_dir > 0) else 0
        s_mar = (cm if sig > 0 else -cm) if cm is not None else 0.0
        ats_fac_all[fk]['n'] += 1
        ats_fac_all[fk]['w'] += hit
        ats_fac_all[fk]['mar'] += s_mar
        if in_30d:
          ats_fac_30d[fk]['n'] += 1
          ats_fac_30d[fk]['w'] += hit
          ats_fac_30d[fk]['mar'] += s_mar

    ou_raw = fac.get('ou_raw') or {}
    if r['g_ou_result'] in ('OVER', 'UNDER'):
      act_ou = 1.0 if r['g_ou_result'] == 'OVER' else -1.0
      om = float(r['ou_margin']) if r['ou_margin'] is not None else None
      for fk in model_engine.OU_FACTOR_META:
        sig = float(ou_raw.get(fk, 0.0) or 0.0)
        if abs(sig) < 0.20:
          continue
        hit = 1 if (sig * act_ou > 0) else 0
        s_mar = (om if sig > 0 else -om) if om is not None else 0.0
        ou_fac_all[fk]['n'] += 1
        ou_fac_all[fk]['w'] += hit
        ou_fac_all[fk]['mar'] += s_mar
        if in_30d:
          ou_fac_30d[fk]['n'] += 1
          ou_fac_30d[fk]['w'] += hit
          ou_fac_30d[fk]['mar'] += s_mar

  pick_dates = {p['et_date'] for p in picks}
  zero_pick_days = len(all_dates) - len(pick_dates)
  picks_per_day = round(len(picks) / len(all_dates), 2) if all_dates else 0.0
  brier = round(brier_sum / brier_n, 4) if brier_n > 0 else None

  # Side skew breakdown
  side_skew = {}
  for mkt, sides in (('ATS', ('HOME', 'AWAY')), ('OU', ('OVER', 'UNDER'))):
    for tier in ('STRONG', 'LEAN'):
      for side in sides:
        sub = [p for p in picks if p['market'] == mkt and p['tier'] == tier and p['side'] == side]
        side_skew[f'{mkt}_{tier}_{side}'] = _bucket_stats(sub)

  # Monthly, split-half (by FINAL game order), and rolling 14d/30d
  monthly: dict[str, dict[str, Any]] = {}
  months = sorted({str(r['et_date'])[:7] for r in final_rows})
  for ym in months:
    m_days = len({str(r['et_date']) for r in final_rows if str(r['et_date']).startswith(ym)})
    sub = [p for p in picks if p['et_date'].startswith(ym)]
    st = _bucket_stats(sub)
    st['days'] = m_days
    st['picks_per_day'] = round(st['n'] / m_days, 2) if m_days else 0.0
    monthly[ym] = st

  mid_idx = len(final_rows) // 2
  h1_gids = {r['game_id'] for r in final_rows[:mid_idx]}
  h2_gids = {r['game_id'] for r in final_rows[mid_idx:]}
  h1_date_range = f"{final_rows[0]['et_date']}..{final_rows[mid_idx - 1]['et_date']}" if mid_idx > 0 else ''
  h2_date_range = f"{final_rows[mid_idx]['et_date']}..{final_rows[-1]['et_date']}" if mid_idx < len(final_rows) else ''
  split_half = {
      'h1': {**_bucket_stats([p for p in picks if p['game_id'] in h1_gids]), 'range': h1_date_range},
      'h2': {**_bucket_stats([p for p in picks if p['game_id'] in h2_gids]), 'range': h2_date_range},
  }

  days_14 = len([d for d in all_dates if d >= cut_14d]) if cut_14d else 0
  days_30 = len([d for d in all_dates if d >= cut_30d]) if cut_30d else 0
  r14_picks = [p for p in picks if cut_14d and p['et_date'] >= cut_14d]
  r30_picks = [p for p in picks if cut_30d and p['et_date'] >= cut_30d]
  rolling = {
      'anchor_date': anchor_date_str,
      '14d': {**_bucket_stats(r14_picks), 'days': days_14, 'picks_per_day': round(len(r14_picks) / days_14, 2) if days_14 else 0.0},
      '30d': {**_bucket_stats(r30_picks), 'days': days_30, 'picks_per_day': round(len(r30_picks) / days_30, 2) if days_30 else 0.0},
  }
  if days_14 >= 7 and rolling['14d']['picks_per_day'] < 3.8:
    alerts.append(
        f"⚠️ 近 14 比賽日出單量偏低：{rolling['14d']['picks_per_day']:.2f} 場/日（< 3.8 門檻），建議檢查權重預算是否收斂過緊。"
    )

  # Factor health tables
  def _build_fac_table(
      meta_map: dict[str, dict[str, Any]],
      weights_map: dict[str, Any],
      all_acc: dict[str, dict[str, float]],
      d30_acc: dict[str, dict[str, float]],
      mkt_label: str,
  ) -> list[dict[str, Any]]:
    out = []
    for fk, fm in meta_map.items():
      wt = float(weights_map.get(fk, fm['init_w']))
      is_mon = fk in model_engine._MONITOR_ONLY_FACTORS
      a_n, a_w = int(all_acc[fk]['n']), int(all_acc[fk]['w'])
      a_wr = _pct(a_w, a_n)
      a_mar = round(all_acc[fk]['mar'] / a_n, 2) if a_n else None
      r_n, r_w = int(d30_acc[fk]['n']), int(d30_acc[fk]['w'])
      r_wr = _pct(r_w, r_n)
      r_mar = round(d30_acc[fk]['mar'] / r_n, 2) if r_n else None

      flag = 'OK'
      if is_mon:
        if a_n >= 80 and a_wr is not None and a_wr >= 55.0 and a_mar is not None and a_mar > 0:
          flag = 'PROMOTE_CANDIDATE'
          alerts.append(f'🔎 轉正候選 [{mkt_label}:{fk}]：觀察指標達 {a_w}/{a_n}（{a_wr:.1f}%，均差 {a_mar:+.2f}），可人工評估轉正。')
        else:
          flag = 'MONITOR'
      elif wt > 0:
        if (r_n >= 25 and r_wr is not None and r_wr < 48.0) or (a_n >= 60 and a_wr is not None and a_wr < 50.0):
          flag = 'DEGRADED'
          alerts.append(
              f'⚠️ 退化警示 [{mkt_label}:{fk}]：權重 {wt:.4f}，全季 {a_w}/{a_n}（{a_wr}%），近30日 {r_w}/{r_n}（{r_wr}%）。'
          )
      out.append({
          'factor': fk,
          'name_zh': fm['name_zh'],
          'monitor_only': is_mon,
          'weight': round(wt, 4),
          'all_w': a_w, 'all_n': a_n, 'all_wr': a_wr, 'all_avg_margin': a_mar,
          'd30_w': r_w, 'd30_n': r_n, 'd30_wr': r_wr, 'd30_avg_margin': r_mar,
          'flag': flag,
      })
    return out

  ats_factors = _build_fac_table(model_engine.ATS_FACTOR_META, ats_weights, ats_fac_all, ats_fac_30d, 'ATS')
  ou_factors = _build_fac_table(model_engine.OU_FACTOR_META, ou_weights, ou_fac_all, ou_fac_30d, 'OU')

  # 5. External sharp market signal tracker (not yet promoted into core ATS/OU weights)
  ext_signals: dict[str, dict[str, Any]] = {}
  try:
    srows = conn.execute(
        """
        SELECT g.close_spread_home, g.close_total, g.ats_winner, g.ou_result,
               s.pin_fair_spread_home, s.locked_2300_pin_fair_spread,
               s.pin_fair_total, s.locked_2300_pin_fair_total,
               s.home_tickets_pct, s.home_money_pct, s.over_tickets_pct, s.over_money_pct
        FROM game_sharp_market s
        JOIN games g ON s.game_id = g.game_id
        WHERE g.status = 'FINAL'
        """
    ).fetchall()
  except sqlite3.OperationalError:
    srows = []

  def _track_ext(key: str, cond_dir: float | None, outcome_dir: int) -> None:
    acc = ext_signals.setdefault(key, {'w': 0, 'l': 0, 'n': 0, 'win_rate': None, 'ready_n100': False})
    if cond_dir is None or cond_dir == 0 or outcome_dir == 0:
      return
    acc['n'] += 1
    if cond_dir * outcome_dir > 0:
      acc['w'] += 1
    else:
      acc['l'] += 1

  for sr in srows:
    ats_dir = 1 if sr['ats_winner'] == 'HOME' else (-1 if sr['ats_winner'] == 'AWAY' else 0)
    ou_dir = 1 if sr['ou_result'] == 'OVER' else (-1 if sr['ou_result'] == 'UNDER' else 0)
    sp = sr['close_spread_home']
    tot = sr['close_total']

    if sr['home_tickets_pct'] is not None and sp is not None:
      tkt = float(sr['home_tickets_pct'])
      if abs(tkt - 50.0) >= 15.0:
        fade_dir = 50.0 - tkt
        _track_ext('an_public_fade_ats_ge65', fade_dir, ats_dir)
        is_dog = (fade_dir > 0 and float(sp) > 0) or (fade_dir < 0 and float(sp) < 0)
        if is_dog:
          _track_ext('an_public_fade_ats_ge65_dog', fade_dir, ats_dir)

    pin_sp_lk = sr['locked_2300_pin_fair_spread']
    if pin_sp_lk is not None and sp is not None:
      d = float(sp) - float(pin_sp_lk)
      if abs(d) >= 0.3:
        _track_ext('pinnacle_ats_locked_ge0.3', d, ats_dir)
    pin_sp_any = pin_sp_lk if pin_sp_lk is not None else sr['pin_fair_spread_home']
    if pin_sp_any is not None and sp is not None:
      d = float(sp) - float(pin_sp_any)
      if abs(d) >= 0.3:
        _track_ext('pinnacle_ats_any_ge0.3', d, ats_dir)

    pin_tot_lk = sr['locked_2300_pin_fair_total']
    if pin_tot_lk is not None and tot is not None:
      d = float(pin_tot_lk) - float(tot)
      if abs(d) >= 0.3:
        _track_ext('pinnacle_ou_locked_ge0.3', d, ou_dir)
    pin_tot_any = pin_tot_lk if pin_tot_lk is not None else sr['pin_fair_total']
    if pin_tot_any is not None and tot is not None:
      d = float(pin_tot_any) - float(tot)
      if abs(d) >= 0.3:
        _track_ext('pinnacle_ou_any_ge0.3', d, ou_dir)

  for key, acc in ext_signals.items():
    acc['win_rate'] = _pct(acc['w'], acc['n'])
    acc['ready_n100'] = acc['n'] >= 100
    if acc['n'] >= 100 and acc['win_rate'] is not None and acc['win_rate'] >= 56.0:
      alerts.append(f'🔎 外部訊號 [{key}] 已累積 {acc["w"]}/{acc["n"]}（{acc["win_rate"]:.1f}%），達人工評估入模門檻。')

  if sched_null_preds > 0:
    alerts.append(f'⚠️ 有 {sched_null_preds} 場未開賽賽程缺乏預測值，請檢查 sync/replay 流程。')

  report = {
      'source': source_label,
      'replayed': replayed,
      'model_version': f"v{params.get('version', '?')}",
      'params_updated_at': mp_row['updated_at'] if mp_row else '',
      'final_games': len(final_rows),
      'final_days': len(all_dates),
      'date_range': f'{all_dates[0]}..{all_dates[-1]}' if all_dates else '',
      'scheduled_games': len(sched_rows),
      'scheduled_null_preds': sched_null_preds,
      'ledger': {
          'started_tw': ledger.get('started_tw', ''),
          'last_frozen_at': ledger.get('last_frozen_at', ''),
          'games': ledger.get('games', 0),
          'groups': ledger_groups,
          'watch_checks': watch_checks,
      },
      'replay_summary': {
          'all': _bucket_stats(picks),
          'ats': _bucket_stats([p for p in picks if p['market'] == 'ATS']),
          'ou': _bucket_stats([p for p in picks if p['market'] == 'OU']),
          'strong': _bucket_stats([p for p in picks if p['tier'] == 'STRONG']),
          'lean': _bucket_stats([p for p in picks if p['tier'] == 'LEAN']),
          'picks_per_day': picks_per_day,
          'zero_pick_days': zero_pick_days,
          'max_drawdown_u': _max_drawdown_units(picks),
          'brier_score': brier,
          'clv_summary': clv_summary,
      },
      'side_skew': side_skew,
      'monthly': monthly,
      'split_half': split_half,
      'rolling': rolling,
      'ats_factors': ats_factors,
      'ou_factors': ou_factors,
      'external_signals': ext_signals,
      'error_tag_counts': dict(sorted(error_tag_counts.items(), key=lambda kv: -kv[1])),
      'alerts': alerts,
  }
  return report


def _fmt_wl(st: dict[str, Any]) -> str:
  n = int(st.get('n') or 0)
  w = int(st.get('w') or 0)
  l = int(st.get('l') or 0)
  wr = st.get('win_rate')
  wr_s = f'{wr:.2f}%' if wr is not None else '—'
  return f'{w}W-{l}L ({wr_s})' if n else '0 場 (—)'


def _fmt_opt(val: float | None, suffix: str = '', signed: bool = False) -> str:
  if val is None:
    return '—'
  return f'{val:+.2f}{suffix}' if signed else f'{val:.2f}{suffix}'


def render_markdown(rep: dict[str, Any]) -> str:
  lines: list[str] = []
  mode_tag = '隔離重跑 Walk-Forward' if rep['replayed'] else '讀取現有預測'
  lines.append(f"# NBA 戰情室勝率與因子健康體檢（{rep['model_version']}）")
  lines.append(
      f"- 資料來源：`{rep['source']}`（{mode_tag}）｜完賽 `{rep['final_games']}` 場 / `{rep['final_days']}` 日（`{rep['date_range']}`）｜未開賽 `{rep['scheduled_games']}` 場"
  )
  lines.append('')

  # 1. Pick ledger
  lg = rep['ledger']
  lines.append('## 1. 真實凍結戰績 (`pick_ledger`)')
  if not lg.get('games'):
    lines.append('- 尚無凍結帳本紀錄。')
  else:
    lines.append(f"- 凍結起迄：`{lg['started_tw']}` 起（最新凍結 `{lg['last_frozen_at']}`，共 `{lg['games']}` 場）")
    lines.append('| 分組 | 戰績 (勝-敗) | 勝率 | 台彩 1.75x ROI | 狀態 |')
    lines.append('|---|---:|---:|---:|---|')
    for gk in ('STRONG', 'LEAN', 'REC', 'WATCH_ATS', 'WATCH_OU', 'PASS'):
      gv = (lg.get('groups') or {}).get(gk) or {}
      note = ''
      if gk in ('WATCH_ATS', 'WATCH_OU'):
        wc = lg['watch_checks'].get(gk) or {}
        note = '🔎 可評估轉正' if wc.get('ready_to_promote') else f"累積中 ({wc.get('n', 0)}/{pick_ledger.PROMOTE_MIN_GRADED})"
      lines.append(f"| `{gk}` | {gv.get('w', 0)}-{gv.get('l', 0)} (待{gv.get('pending', 0)}) | {_fmt_opt(gv.get('win_rate'), '%')} | {_fmt_opt(gv.get('tw_roi_pct'), '%', signed=True)} | {note} |")
  lines.append('')

  # 2. Replay summary
  rs = rep['replay_summary']
  lines.append('## 2. 全季前向回測 (`predictions`) 與分層體檢')
  lines.append('| 維度 | 戰績（勝率） | 台彩 1.75x ROI（淨利） | 國際盤 -110 單位 ROI（淨利） |')
  lines.append('|---|---:|---:|---:|')
  for label, key in (('全部推薦', 'all'), ('讓分 ATS', 'ats'), ('大小 O/U', 'ou'), ('強推 STRONG', 'strong'), ('次推 LEAN', 'lean')):
    st = rs[key]
    lines.append(
        f"| {label} | {_fmt_wl(st)} | {_fmt_opt(st['tw_roi_pct'], '%', True)} ({_fmt_opt(st['tw_pnl_u'], 'u', True)}) | {_fmt_opt(st['intl_unit_roi_pct'], '%', True)} ({_fmt_opt(st['intl_unit_pnl_u'], 'u', True)}) |"
    )
  clv = rs.get('clv_summary') or {}
  brier_s = f"{rs['brier_score']:.4f}" if rs['brier_score'] is not None else '—'
  lines.append(
      f"- 日均推薦：`{rs['picks_per_day']:.2f}` 場/日｜0 推薦日：`{rs['zero_pick_days']}` 天｜MaxDD：`{rs['max_drawdown_u']:.2f}u`｜Brier：`{brier_s}`"
  )
  lines.append(
      f"- CLV 追蹤：`{clv.get('games_tracked', 0)}` 場（ATS n={clv.get('ats_n', 0)}, 均 {clv.get('ats_avg_clv', 0.0):+.2f}；OU n={clv.get('ou_n', 0)}, 均 {clv.get('ou_avg_clv', 0.0):+.2f}）"
  )
  lines.append('')
  lines.append('### 方向偏斜檢查（STRONG / LEAN × HOME/AWAY/OVER/UNDER）')
  lines.append('| 組合 | 戰績（勝率） | 台彩 1.75x ROI |')
  lines.append('|---|---:|---:|')
  for k, st in rep['side_skew'].items():
    lines.append(f"| `{k}` | {_fmt_wl(st)} | {_fmt_opt(st['tw_roi_pct'], '%', True)} |")
  lines.append('')

  # 3. Time stability
  lines.append('## 3. 時間穩定度與出單量趨勢')
  lines.append('| 區間 | 天數 | 推薦數（日均） | 戰績（勝率） | 台彩 1.75x ROI |')
  lines.append('|---|---:|---:|---:|---:|')
  for ym, st in rep['monthly'].items():
    lines.append(f"| `{ym}` | {st['days']} | {st['n']} ({st['picks_per_day']:.2f}/日) | {_fmt_wl(st)} | {_fmt_opt(st['tw_roi_pct'], '%', True)} |")
  sh = rep['split_half']
  lines.append(f"| 前半季 (`{sh['h1']['range']}`) | — | {sh['h1']['n']} | {_fmt_wl(sh['h1'])} | {_fmt_opt(sh['h1']['tw_roi_pct'], '%', True)} |")
  lines.append(f"| 後半季 (`{sh['h2']['range']}`) | — | {sh['h2']['n']} | {_fmt_wl(sh['h2'])} | {_fmt_opt(sh['h2']['tw_roi_pct'], '%', True)} |")
  rl = rep['rolling']
  for rk in ('14d', '30d'):
    st = rl[rk]
    lines.append(f"| 近 `{rk}` (迄 `{rl['anchor_date']}`) | {st['days']} | {st['n']} ({st['picks_per_day']:.2f}/日) | {_fmt_wl(st)} | {_fmt_opt(st['tw_roi_pct'], '%', True)} |")
  lines.append('')

  # 4. Per-factor health
  flag_zh = {
      'OK': '✅ 正常',
      'MONITOR': '👁 觀察',
      'DEGRADED': '⚠️ 退化警示',
      'PROMOTE_CANDIDATE': '🔎 轉正候選',
  }
  for title, rows in (('ATS 因子體檢', rep['ats_factors']), ('O/U 因子體檢', rep['ou_factors'])):
    lines.append(f'## 4. {title}')
    lines.append('| 因子 | 權重 | 全季命中率（均差） | 近 30 日命中率（均差） | 狀態 |')
    lines.append('|---|---:|---:|---:|---|')
    for f in rows:
      a_str = f"{f['all_w']}/{f['all_n']} ({_fmt_opt(f['all_wr'], '%')}, {_fmt_opt(f['all_avg_margin'], '', True)})" if f['all_n'] else '—'
      r_str = f"{f['d30_w']}/{f['d30_n']} ({_fmt_opt(f['d30_wr'], '%')}, {_fmt_opt(f['d30_avg_margin'], '', True)})" if f['d30_n'] else '—'
      lines.append(f"| `{f['factor']}` ({f['name_zh']}) | {f['weight']:.4f} | {a_str} | {r_str} | {flag_zh.get(f['flag'], f['flag'])} |")
    lines.append('')

  # 5. External signals
  lines.append('## 5. 未入模外部訊號追蹤 (`game_sharp_market`)')
  if not rep['external_signals']:
    lines.append('- 尚無完賽銳利盤／籌碼紀錄。')
  else:
    lines.append('| 訊號 | 戰績 (勝/總) | 勝率 | 達 n≥100？ |')
    lines.append('|---|---:|---:|---|')
    for k, acc in sorted(rep['external_signals'].items()):
      lines.append(f"| `{k}` | {acc['w']}/{acc['n']} | {_fmt_opt(acc['win_rate'], '%')} | {'✅ 已達' if acc['ready_n100'] else '否'} |")
  lines.append('')

  # 6. Error tags & alerts
  lines.append('## 6. 高頻失誤標籤與檢討建議')
  if rep['error_tag_counts']:
    tags_s = '、'.join(f"{model_engine.ERROR_TAG_LABELS.get(k, k)} `{v}`" for k, v in rep['error_tag_counts'].items())
    lines.append(f'- 失誤歸因統計：{tags_s}')
  if rep['alerts']:
    for al in rep['alerts']:
      lines.append(f'- {al}')
  else:
    lines.append('- ✅ 模型健康、暫無需改動。')
  return '\n'.join(lines)


def _write_text(path: str, content: str) -> None:
  parent = os.path.dirname(os.path.abspath(path))
  if parent:
    os.makedirs(parent, exist_ok=True)
  with open(path, 'w', encoding='utf-8') as f:
    f.write(content)


def main() -> None:
  ap = argparse.ArgumentParser(description='Read-only win-rate & factor-health audit for NBA War Room')
  ap.add_argument('--db', default=None, help='Path to SQLite DB (defaults to data/nba_betting.db or seed-nba.db.xz)')
  ap.add_argument('--replay', action='store_true', help='Run walk-forward replay on an isolated temp copy before auditing')
  ap.add_argument('--json', action='store_true', help='Output structured JSON instead of Markdown')
  ap.add_argument('--out-md', default=None, help='Write Markdown audit report to this file path')
  ap.add_argument('--out-json', default=None, help='Write structured JSON audit report to this file path')
  args = ap.parse_args()

  with tempfile.TemporaryDirectory() as tmpdir:
    db_path, label = _prepare_db_path(args.db, args.replay, tmpdir)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
      rep = run_audit(conn, label, replayed=args.replay)
    finally:
      conn.close()

  md_txt = render_markdown(rep) + '\n'
  json_txt = json.dumps(rep, ensure_ascii=False, indent=2) + '\n'

  if args.out_md:
    _write_text(args.out_md, md_txt)
  if args.out_json:
    _write_text(args.out_json, json_txt)
  if not args.out_md and not args.out_json:
    print(json_txt if args.json else md_txt, end='')


if __name__ == '__main__':
  main()
