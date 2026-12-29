/* Page 1: 🎯 隔日／今日運彩盤口分析與下注建議 (#/picks) */
(function () {
  'use strict';
  const NBA = window.NBA;

  function dateRoleLabel(twDate, meta) {
    if (twDate === meta.today_tw) return '今日賽程';
    if (twDate === meta.tomorrow_tw) return '明日賽程';
    const d1 = new Date(meta.today_tw + 'T00:00:00');
    const d2 = new Date(twDate + 'T00:00:00');
    const diff = Math.round((d2 - d1) / 86400000);
    if (diff === 2) return '後天預告';
    if (diff === -1) return '昨日完賽';
    return diff > 0 ? `+${diff}天` : `${diff}天`;
  }

  function renderSpreadMove(openSp, closeSp, homeZh, awayZh, lockStr) {
    if (closeSp == null) return '<span class="odds-sub">⏳ 每日 18:00 抓初盤首析 · 23:00 抓尾盤二析</span>';
    const isEarly = String(lockStr || '').includes('初盤') || String(lockStr || '').includes('18:00');
    const curFav = closeSp < 0 ? `${homeZh} 主讓 ${Math.abs(closeSp).toFixed(1)}` : closeSp > 0 ? `${awayZh} 客讓 ${Math.abs(closeSp).toFixed(1)}` : 'PK 平手盤';
    let effOpen = openSp;
    if (openSp != null) {
      const jump = Math.abs(Number(openSp) - Number(closeSp));
      if (jump >= 5.0 && ((Number(openSp) * Number(closeSp) < 0) || jump >= 7.0)) {
        effOpen = closeSp;
      }
    }
    if (effOpen == null || Number(effOpen) === Number(closeSp)) {
      return `<div class="odds-sub">${NBA.esc(curFav)}（${isEarly ? '18:00 初盤基準，23:00 再比對變盤' : `18:00 初盤 ${NBA.fmtSpread(effOpen)} → 23:00 持平`}）</div>`;
    }
    const deltaTowardHome = Number(effOpen) - Number(closeSp);
    const dirTxt = deltaTowardHome > 0
      ? `▲ 資金往${homeZh}推升 ${Math.abs(deltaTowardHome).toFixed(1)} 分`
      : `▼ 資金往${awayZh}傾斜 ${Math.abs(deltaTowardHome).toFixed(1)} 分`;
    const cls = deltaTowardHome > 0 ? 'move-up' : 'move-dn';
    return `<div class="odds-sub">18:00 初盤 ${NBA.fmtSpread(effOpen)} → ${isEarly ? '目前盤' : '23:00 定盤'} ${NBA.fmtSpread(closeSp)} <span class="${cls}">(${NBA.esc(dirTxt)})</span></div>`;
  }

  function renderTotalMove(openTot, closeTot, lockStr) {
    if (!closeTot) return '<span class="odds-sub">⏳ 每日 18:00 抓初盤首析 · 23:00 抓尾盤二析</span>';
    const isEarly = String(lockStr || '').includes('初盤') || String(lockStr || '').includes('18:00');
    let effOpenTot = openTot;
    if (openTot && Math.abs(Number(closeTot) - Number(openTot)) >= 8.0) {
      effOpenTot = closeTot;
    }
    if (!effOpenTot || Number(effOpenTot) === Number(closeTot)) {
      return `<div class="odds-sub">${isEarly ? `18:00 初盤 ${closeTot} 分（23:00 再檢視變盤）` : `18:00 初盤 ${closeTot} → 23:00 持平`}</div>`;
    }
    const diff = +(Number(closeTot) - Number(effOpenTot)).toFixed(1);
    const cls = diff > 0 ? 'move-up' : 'move-dn';
    return `<div class="odds-sub">18:00 初盤 ${effOpenTot} → ${isEarly ? '目前盤' : '23:00 定盤'} ${closeTot} <span class="${cls}">(${diff > 0 ? '▲ 調高 +' + diff : '▼ 下修 ' + diff} 分)</span></div>`;
  }

  function isWatchMarket(g, mkt) {
    const p = (g && g.pred) || {};
    const fz = p.frozen && p.frozen[mkt];
    if (fz) return fz.tier === 'WATCH';
    return mkt === 'ATS' ? Boolean(p.ats_watch) : Boolean(p.ou_watch);
  }

  function tierBadge(tier, watchFlag) {
    if (tier === 'STRONG') return '<span class="chip strong">🔥 強推精選</span>';
    if (tier === 'LEAN') return '<span class="chip info">✅ 共振推薦</span>';
    if (watchFlag) return '<span class="chip watch" title="次選觀察組：Edge 接近門檻但未達正式推薦，獨立追蹤、不計入主勝率">🔭 次選觀察</span>';
    return '<span class="chip muted">⚖️ 觀望不碰</span>';
  }

  function resultBadge(res) {
    if (res === 'WIN') return '<span class="chip ok">✅ 命中過盤</span>';
    if (res === 'LOSS') return '<span class="chip bad">❌ 未過盤</span>';
    if (res === 'PUSH') return '<span class="chip warn">➖ 走水退本</span>';
    return '';
  }

  function renderGameCard(g) {
    const h = NBA.teamOf(g.home_abbr);
    const a = NBA.teamOf(g.away_abbr);
    const p = g.pred || {};
    const fac = p.factors || {};
    const hRest = (fac.home_rest && fac.home_rest.label) || '';
    const aRest = (fac.away_rest && fac.away_rest.label) || '';

    const hasStrong = p.ats_tier === 'STRONG' || p.ou_tier === 'STRONG';
    const atsWatch = p.ats_tier === 'PASS' && isWatchMarket(g, 'ATS');
    const ouWatch = p.ou_tier === 'PASS' && isWatchMarket(g, 'OU');
    const fzAts = p.frozen && p.frozen.ATS;
    const fzOu = p.frozen && p.frozen.OU;
    const fzAny = fzAts || fzOu;
    const spHome = g.close_spread_home;
    const spAway = spHome != null ? -Number(spHome) : null;

    // ATS Target Display
    let atsTargetTxt = '等待莊家開盤';
    if (spHome != null) {
      const pickSide = p.ats_pick !== 'PASS' ? p.ats_pick : p.ats_lean_side || 'HOME';
      const pickTeam = pickSide === 'HOME' ? h : a;
      const pickLine = pickSide === 'HOME' ? spHome : spAway;
      const roleWord = pickLine < 0 ? '讓分' : pickLine > 0 ? '受讓' : 'PK';
      atsTargetTxt = p.ats_pick !== 'PASS'
        ? `${pickTeam.zh} ${NBA.fmtSpread(pickLine)}（${roleWord}）`
        : atsWatch
        ? `次選觀察 · ${pickTeam.zh} ${NBA.fmtSpread(pickLine)}（${roleWord}）`
        : `建議觀望 · 微偏${pickTeam.zh} ${NBA.fmtSpread(pickLine)}`;
    }

    // O/U Target Display
    let ouTargetTxt = '等待莊家開盤';
    if (g.close_total) {
      const ouSide = p.ou_pick !== 'PASS' ? p.ou_pick : p.ou_lean_side || 'OVER';
      const ouWord = ouSide === 'OVER' ? '大分 (OVER)' : '小分 (UNDER)';
      ouTargetTxt = p.ou_pick !== 'PASS'
        ? `${ouWord} ${g.close_total}`
        : ouWatch
        ? `次選觀察 · ${ouWord} ${g.close_total}`
        : `建議觀望 · 微偏${ouSide === 'OVER' ? '大分' : '小分'} ${g.close_total}`;
    }

    // Combine top injuries for both teams
    const allInj = [
      ...(g.away_injuries || []).map((x) => ({ ...x, sideZh: a.zh })),
      ...(g.home_injuries || []).map((x) => ({ ...x, sideZh: h.zh })),
    ].filter((x) => x.impact_tier !== 'ROTATION' || x.play_prob_next <= 55).slice(0, 6);

    const injHtml = allInj.length
      ? `<div class="inj-strip">
          <strong style="color:#475569;font-size:11.5px">🏥 傷兵與明日出賽：</strong>
          ${allInj.map((it) => {
            const cls = it.play_prob_next === 0 ? '' : it.play_prob_next <= 60 ? 'gtd' : 'prob';
            return `<span class="inj-pill ${cls}" title="${NBA.esc(it.short_comment || it.status_zh)}">
              ${NBA.esc(it.sideZh)}·${NBA.esc(it.player_name)} (${it.play_prob_next}% 上場)
            </span>`;
          }).join('')}
        </div>`
      : `<div class="inj-strip" style="color:#16a34a;font-size:12px">✅ 雙方核心主將目前皆無重大傷兵報告</div>`;

    // Factor Breakdown Drawer
    const atsContribs = Object.entries((fac.ats_contribs || {})).filter(([, v]) => Math.abs(v) >= 0.05);
    const ouContribs = Object.entries((fac.ou_contribs || {})).filter(([, v]) => Math.abs(v) >= 0.05);
    const facLabels = {
      line_steam: '溫和變盤聰明錢(≥1.5防追高)',
      three_pt_luck_fade: '三分球運氣均值回歸',
      form_ats: '近5場過盤與淨勝動能',
      bounce_reversion: '慘敗反彈／大勝過熱修正',
      net_eff_resid: '淨效率＋主場優勢殘差',
      inflate_fade: '雙位數深盤受讓保護',
      bpi_gap: 'ESPN BPI 合理盤差',
      injury_edge: '傷兵與 GTD 未定價差',
      revenge_drama: '球星戰舊主／恩怨戰意',
      ou_regression: '極端大小分均值回歸',
      b2b_def_leak: '背靠背防守疲勞大分效應',
      ou_3p_luck_fade: '雙隊三分手感運氣回歸',
      pace_eff_gap: 'Ridge 回合×效率總分殘差',
      spread_script: '比賽劇本(拉鋸犯規/垃圾時間)',
      total_steam: '大小分變盤資金方向',
      injury_total: '核心得分手缺陣修正',
      drama_tempo: '戰舊主飆分／宿敵節奏',
      ref_fta_bias: '裁判組吹哨罰球傾向（觀察）',
    };

    const sc = fac.sharp_check || {};
    const sm = g.sharp_market || null;
    const refObj = g.referees || fac.referee_profile || null;

    const sharpBadge = (status, align, boost) => {
      if (!status || align == null) return '';
      if (status === 'DISLOCATION') {
        return `<span class="chip info" title="Pinnacle 低水銳利盤與 DraftKings 價差達 ≥1.5 分，觸發跨莊領先定價次推">💎 跨莊價差 ${NBA.fmtSigned(align, 1)}</span>`;
      }
      if (status === 'CONFIRM') {
        const bTxt = boost ? ` (+${Number(boost).toFixed(2)})` : '';
        return `<span class="chip ok" title="Pinnacle 低水銳利盤與推薦同向，具備正 CLV 價差並計入同向加分">⚡ 銳利同向 ${NBA.fmtSigned(align, 1)}${bTxt}</span>`;
      }
      if (status === 'WARN') {
        return `<span class="chip bad" title="警告：Pinnacle 低水銳利盤與模型推薦反向 ≥1.0 分，建議保守或避雷">⚠️ 逆銳利盤 ${NBA.fmtSigned(align, 1)}</span>`;
      }
      return '';
    };

    const sharpParts = [];
    if (sm) {
      if (sm.pin_spread_home != null || sm.pin_total != null) {
        const pSp = sm.pin_spread_home != null
          ? `主 ${NBA.fmtSpread(sm.pin_spread_home)}（去水公平 ${NBA.fmtSpread(sm.pin_fair_spread_home)} · 水錢 ${Number(sm.pin_spread_vig || 0).toFixed(1)}%）`
          : '—';
        const pTot = sm.pin_total != null
          ? `${Number(sm.pin_total).toFixed(1)}（公平 ${Number(sm.pin_fair_total || sm.pin_total).toFixed(1)}）`
          : '—';
        sharpParts.push(`<div><strong>⚡ Pinnacle 銳利盤：</strong>讓分 ${pSp} ｜ 大小 ${pTot}</div>`);
      }
      const lsBits = [];
      // Per-sportsbook best lines (line shopping) are local-only: the public edition never points at a book.
      if (!NBA.PUBLIC) {
        if (sm.best_home_spread != null && sm.best_home_book) lsBits.push(`${h.zh} ${NBA.fmtSpread(sm.best_home_spread)} (${sm.best_home_book})`);
        if (sm.best_away_spread != null && sm.best_away_book) lsBits.push(`${a.zh} ${NBA.fmtSpread(sm.best_away_spread)} (${sm.best_away_book})`);
        if (sm.best_over_total != null && sm.best_over_book) lsBits.push(`大分 ${Number(sm.best_over_total).toFixed(1)} (${sm.best_over_book})`);
        if (sm.best_under_total != null && sm.best_under_book) lsBits.push(`小分 ${Number(sm.best_under_total).toFixed(1)} (${sm.best_under_book})`);
      }
      if (lsBits.length) {
        sharpParts.push(`<div><strong>🛒 多莊家最佳買點：</strong>${NBA.esc(lsBits.join(' · '))}</div>`);
      }
      const splitBits = [];
      if (sm.home_tickets_pct != null && sm.home_money_pct != null) {
        splitBits.push(`${h.zh}讓分 注單 ${sm.home_tickets_pct}% / 資金 ${sm.home_money_pct}%`);
      }
      if (sm.over_tickets_pct != null && sm.over_money_pct != null) {
        splitBits.push(`大分 注單 ${sm.over_tickets_pct}% / 資金 ${sm.over_money_pct}%`);
      }
      if (splitBits.length) {
        sharpParts.push(`<div style="color:#64748b"><strong>📊 籌碼觀測（參考）：</strong>${NBA.esc(splitBits.join(' ｜ '))}</div>`);
      }
    }

    let refLineHtml = '';
    if (refObj && (refObj.officials || []).length) {
      const refNames = (refObj.officials || []).map((nm, idx) => idx === 0 ? `${nm} (主裁)` : nm).join('、');
      const wTag = refObj.whistle_tag_zh
        ? `<span class="chip ${NBA.esc(refObj.whistle_cls || 'muted')}" style="font-size:11px">${NBA.esc(refObj.whistle_tag_zh)}</span>`
        : '';
      const lgNote = refObj.league_avg_fta ? `（聯盟均 ${refObj.league_avg_fta} 罰 · 累積 ${refObj.prior_games_total || 0} 人次）` : '';
      refLineHtml = `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:${sharpParts.length ? '5px' : '0'};padding-top:${sharpParts.length ? '5px' : '0'};border-top:${sharpParts.length ? '1px dashed #cbd5e1' : 'none'}">
        <strong>⚖️ 執法裁判：</strong><span>${NBA.esc(refNames)}</span> ${wTag} <span style="color:#64748b;font-size:11px">${NBA.esc(lgNote)}</span>
      </div>`;
    }

    const sharpRefHtml = (sharpParts.length || refLineHtml)
      ? `<div style="margin:6px 0 8px;padding:8px 11px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12px;color:#334155;line-height:1.55">
          ${sharpParts.join('')}
          ${refLineHtml}
        </div>`
      : '';

    const lockStr = String(g.odds_locked_tw || '');
    const isEarlyStage = lockStr.includes('初盤') || lockStr.includes('18:00');
    const lm = fac.line_move || {};

    // Compact move badges for recommendation cells
    let spMoveTag = '';
    if (spHome != null && g.open_spread_home != null) {
      const jump = Math.abs(Number(g.open_spread_home) - Number(spHome));
      if (jump >= 0.5 && !(jump >= 5.0 && ((Number(g.open_spread_home) * Number(spHome) < 0) || jump >= 7.0))) {
        spMoveTag = `<span class="pick-move-tag" title="18:00 初盤 ${NBA.fmtSpread(g.open_spread_home)} → ${isEarlyStage ? '目前盤' : '23:00 定盤'} ${NBA.fmtSpread(spHome)}">盤 ${NBA.fmtSpread(g.open_spread_home)}→${NBA.fmtSpread(spHome)}</span>`;
      }
    }
    let totMoveTag = '';
    if (g.close_total && g.open_total) {
      const tjump = Math.abs(Number(g.close_total) - Number(g.open_total));
      if (tjump >= 0.5 && tjump < 8.0) {
        totMoveTag = `<span class="pick-move-tag" title="18:00 初盤 ${g.open_total} → ${isEarlyStage ? '目前盤' : '23:00 定盤'} ${g.close_total}">盤 ${g.open_total}→${g.close_total}</span>`;
      }
    }

    const stChip = g.status === 'FINAL'
      ? `<span class="chip muted">已完賽</span>`
      : (g.status === 'IN_PROGRESS' || g.status === 'LIVE')
      ? `<span class="chip bad">🔴 進行中 · ${NBA.esc(g.status_detail || '')}</span>`
      : `<span class="chip info">🕒 ${NBA.esc(String(g.tipoff_tw || '').slice(5))}</span>`;

    const lockShort = lockStr
      ? (isEarlyStage ? '🕕 18:00 初盤' : lockStr.includes('歷史') ? '📦 歷史封存盤' : '🕚 23:00 定盤')
      : spHome != null
      ? '🕕 已開盤'
      : '⏳ 待開盤';
    const lockBadge = `<span class="chip ${!lockStr && spHome == null ? 'warn' : isEarlyStage ? 'warn' : 'info'}" title="${NBA.esc(lockStr || '每日 18:00 初盤 / 23:00 定盤')} · 美東 ${NBA.esc(g.et_date.slice(5))} · 盤口來源 ${NBA.esc(g.odds_provider || 'DraftKings')}">${lockShort}</span>`;

    const frozenBadge = fzAny
      ? `<span class="chip frozen" title="已於 ${NBA.esc(fzAny.frozen_at)} 依 23:00 定盤凍結（${NBA.esc(fzAny.model_version)}），後續模型改版不改寫此紀錄">🧊 已凍結</span>`
      : '';

    const fmtFrozenDiff = (fz, curTier, curSide, mkt) => {
      if (!fz) return '';
      const effCurTier = curTier === 'PASS' && isWatchMarket(g, mkt) ? 'WATCH' : curTier;
      if (fz.tier === effCurTier && fz.side === curSide) return '';
      const tLbl = { STRONG: '強推', LEAN: '共振', WATCH: '次選觀察', PASS: '觀望' }[fz.tier] || fz.tier;
      const sLbl = mkt === 'ATS'
        ? `${(fz.side === 'HOME' ? h : a).zh} ${NBA.fmtSpread(fz.side === 'HOME' ? fz.line : -fz.line)}`
        : `${fz.side === 'OVER' ? '大分' : '小分'} ${fz.line}`;
      const rLbl = fz.result ? ` · ${fz.result}` : '';
      return `<div class="fz-note">🧊 23:00 凍結版：${NBA.esc(tLbl)} ${NBA.esc(sLbl)}（Edge +${Number(fz.edge || 0).toFixed(2)}${NBA.esc(rLbl)}）</div>`;
    };

    const pretipHtml = p.pretipoff && (p.pretipoff.events || []).length
      ? `<div style="margin-top:6px;padding:6px 9px;border-radius:6px;background:#fefce8;border:1px solid #fde047;color:#854d0e;font-size:11.5px"><strong>⏰ 06:40 賽前臨場重析（不改動 23:00 凍結帳本）：</strong>${p.pretipoff.events.map((ev) => {
          const actMap = { NEW_PICK: '🆕 新解鎖補單', UPGRADED: '⬆️ 升格強推', DOWNGRADED: '⚠️ 臨場降級警戒', FLIPPED: '🔄 盤勢反轉警示' };
          const mLbl = ev.market === 'ATS' ? '讓分' : '大小分';
          const sideLbl = ev.market === 'ATS' ? (ev.live_pick === 'HOME' ? h.zh : ev.live_pick === 'AWAY' ? a.zh : '觀望') : (ev.live_pick === 'OVER' ? '大分' : ev.live_pick === 'UNDER' ? '小分' : '觀望');
          return `${actMap[ev.action] || ev.action}【${mLbl} ${sideLbl} ${ev.live_tier} (Edge +${Number(ev.live_edge || 0).toFixed(2)})】`;
        }).join(' · ')}</div>`
      : '';

    const reanalysisHtml = lm.reanalysis_zh
      ? `<div style="padding:7px 10px;border-radius:8px;background:${Math.abs(Number(lm.spread_delta_home || 0)) >= 0.5 || Math.abs(Number(lm.total_delta || 0)) >= 0.5 ? '#eff6ff' : '#f8fafc'};border:1px solid ${Math.abs(Number(lm.spread_delta_home || 0)) >= 0.5 || Math.abs(Number(lm.total_delta || 0)) >= 0.5 ? '#bfdbfe' : '#e2e8f0'};font-size:12px;color:#1e3a8a;line-height:1.5">${NBA.esc(lm.reanalysis_zh)}</div>`
      : '';

    const rationaleContentHtml = `
      <div class="rationale-bar">
        <strong>💡 關鍵解盤依據：</strong>${NBA.esc(p.rationale_zh || '等待開盤後產生解盤依據')}
        ${(p.guardrails || []).length ? `<div style="margin-top:4px;color:#b45309;font-size:11.5px">🛡️ 防呆護欄：${NBA.esc(p.guardrails.join('；'))}</div>` : ''}
        ${pretipHtml}
      </div>`;

    const oddsStripHtml = `
      <div class="odds-strip">
        <div class="odds-col">
          <div class="odds-lbl">讓分盤 · ${isEarlyStage ? '18:00 初盤' : '18:00→23:00'}</div>
          <div class="odds-main">${spHome != null ? `主 ${NBA.esc(h.zh)} ${NBA.fmtSpread(spHome)} / 客 ${NBA.fmtSpread(spAway)}` : '等待開盤'}</div>
          ${renderSpreadMove(g.open_spread_home, spHome, h.zh, a.zh, lockStr)}
        </div>
        <div class="odds-col">
          <div class="odds-lbl">大小分 · ${isEarlyStage ? '18:00 初盤' : '18:00→23:00'}</div>
          <div class="odds-main">${g.close_total ? `${g.close_total} 分` : '等待開盤'} ${g.over_odds ? `<span style="font-size:11px;font-weight:600;color:#64748b">(大${NBA.fmtOdds(g.over_odds)}/小${NBA.fmtOdds(g.under_odds)})</span>` : ''}</div>
          ${renderTotalMove(g.open_total, g.close_total, lockStr)}
        </div>
        <div class="odds-col">
          <div class="odds-lbl">獨贏賠率 ＆ BPI</div>
          <div class="odds-main">${g.home_ml != null ? `客 ${NBA.fmtOdds(g.away_ml)} / 主 ${NBA.fmtOdds(g.home_ml)}` : '待更新'}</div>
          <div class="odds-sub">${g.bpi_home_win_pct != null ? `ESPN BPI：主勝 ${g.bpi_home_win_pct}% · 客勝 ${(100 - g.bpi_home_win_pct).toFixed(1)}%` : `模型預估：${fac.away_proj_ppg || '-'} : ${fac.home_proj_ppg || '-'}`}</div>
        </div>
      </div>`;

    const lineupInlineHtml = (g.lineup && ((g.lineup.away_starters || []).length || (g.lineup.home_starters || []).length))
      ? `<div style="background:#f8fafc;padding:9px 11px;border-radius:8px;border:1px solid #e2e8f0;font-size:12px;color:#334155">
          <div style="font-weight:800;color:#0f172a;margin-bottom:6px">📋 雙方預計先發五人 ${g.lineup.away_confirmed || g.lineup.home_confirmed ? '（已確認先發）' : '（RotoWire 預測）'}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:8px">
            <div><strong>${NBA.esc(a.zh)}：</strong>${(g.lineup.away_starters || []).map((s) => `${NBA.esc(s.pos)} ${NBA.esc(s.player)}${s.tag ? ` <span class="chip warn">${NBA.esc(s.tag)}</span>` : ''}`).join(' · ')}</div>
            <div><strong>${NBA.esc(h.zh)}：</strong>${(g.lineup.home_starters || []).map((s) => `${NBA.esc(s.pos)} ${NBA.esc(s.player)}${s.tag ? ` <span class="chip warn">${NBA.esc(s.tag)}</span>` : ''}`).join(' · ')}</div>
          </div>
        </div>`
      : '';

    const factorBarsHtml = (atsContribs.length || ouContribs.length)
      ? `<div style="background:#f8fafc;padding:9px 11px;border-radius:8px;border:1px solid #e2e8f0">
          <div style="font-weight:800;color:#0f172a;font-size:12px;margin-bottom:6px">📊 量化模型因子分數拆解</div>
          <div class="fac-list" style="margin-top:0">
            ${atsContribs.map(([k, v]) => `
              <div class="fac-row">
                <span>[讓分] ${NBA.esc(facLabels[k] || k)}</span>
                <div class="fac-bar-track"><div class="fac-bar-fill" style="width:${Math.min(100, Math.abs(v) * 42)}%;background:${v >= 0 ? '#2563eb' : '#ea580c'}"></div></div>
                <span class="num" style="font-weight:700;color:${v >= 0 ? '#1d4ed8' : '#c2410c'}">${v >= 0 ? '主' : '客'} ${NBA.fmtSigned(v, 2)}</span>
              </div>`).join('')}
            ${ouContribs.map(([k, v]) => `
              <div class="fac-row">
                <span>[大小] ${NBA.esc(facLabels[k] || k)}</span>
                <div class="fac-bar-track"><div class="fac-bar-fill" style="width:${Math.min(100, Math.abs(v) * 38)}%;background:${v >= 0 ? '#dc2626' : '#0284c7'}"></div></div>
                <span class="num" style="font-weight:700;color:${v >= 0 ? '#b91c1c' : '#0369a1'}">${v >= 0 ? '大' : '小'} ${NBA.fmtSigned(v, 2)}</span>
              </div>`).join('')}
          </div>
        </div>`
      : '';

    // Hover Popover #1: 關鍵解盤依據 + 盤勢重析
    const popRationaleHtml = `
      <div class="pop-wrap">
        <button type="button" class="gc-pill-btn">💡 解盤依據</button>
        <div class="pop-card">
          <div class="pop-card-title">💡 關鍵解盤依據 & 盤勢分析</div>
          ${reanalysisHtml ? `<div style="margin-bottom:7px">${reanalysisHtml}</div>` : ''}
          <div>${NBA.esc(p.rationale_zh || '等待開盤後產生解盤依據')}</div>
          ${(p.guardrails || []).length ? `<div style="margin-top:6px;color:#b45309;font-size:11.5px">🛡️ 防呆護欄：${NBA.esc(p.guardrails.join('；'))}</div>` : ''}
          ${pretipHtml}
        </div>
      </div>`;

    // Hover Popover #2: 傷兵
    const popInjHtml = allInj.length
      ? `<div class="pop-wrap">
          <button type="button" class="gc-pill-btn inj">🏥 傷兵 (${allInj.length})</button>
          <div class="pop-card">
            <div class="pop-card-title">🏥 傷兵與明日出賽機率</div>
            <div class="inj-strip">
              ${allInj.map((it) => {
                const cls = it.play_prob_next === 0 ? '' : it.play_prob_next <= 60 ? 'gtd' : 'prob';
                return `<span class="inj-pill ${cls}" title="${NBA.esc(it.short_comment || it.status_zh)}">${NBA.esc(it.sideZh)}·${NBA.esc(it.player_name)} (${it.play_prob_next}%)</span>`;
              }).join('')}
            </div>
          </div>
        </div>`
      : `<span class="gc-pill-btn ok" title="雙方核心主將目前皆無重大傷兵報告">✅ 無重大傷兵</span>`;

    // Hover Popover #3: 盤口 / 銳利盤 / 裁判
    const popMarketHtml = `
      <div class="pop-wrap">
        <button type="button" class="gc-pill-btn">⚡ 盤口/裁判</button>
        <div class="pop-card">
          <div class="pop-card-title">⚡ 盤口明細 · 銳利盤 · 裁判</div>
          <div style="display:flex;flex-direction:column;gap:5px">
            <div><strong>讓分：</strong>${spHome != null ? `主 ${NBA.esc(h.zh)} ${NBA.fmtSpread(spHome)} / 客 ${NBA.fmtSpread(spAway)}` : '待開盤'} ${renderSpreadMove(g.open_spread_home, spHome, h.zh, a.zh, lockStr)}</div>
            <div><strong>大小：</strong>${g.close_total ? `${g.close_total} 分` : '待開盤'} ${g.over_odds ? `(大${NBA.fmtOdds(g.over_odds)}/小${NBA.fmtOdds(g.under_odds)})` : ''} ${renderTotalMove(g.open_total, g.close_total, lockStr)}</div>
            <div><strong>獨贏 / BPI：</strong>${g.home_ml != null ? `客 ${NBA.fmtOdds(g.away_ml)} / 主 ${NBA.fmtOdds(g.home_ml)}` : '待更新'}${g.bpi_home_win_pct != null ? ` · BPI 主勝 ${g.bpi_home_win_pct}%` : ''}</div>
            ${sharpParts.length ? `<div style="padding-top:5px;border-top:1px dashed #cbd5e1">${sharpParts.join('')}</div>` : ''}
            ${refLineHtml}
          </div>
        </div>
      </div>`;

    const centerHtml = g.status !== 'SCHEDULED' && g.away_score != null
      ? `<div class="score-big">${g.away_score} : ${g.home_score}</div>`
      : spHome != null || g.close_total
      ? `<div class="vs-line-pill" title="目前鎖定盤口（滑鼠移到下方「盤口/裁判」看完整變盤與 BPI）">
           <div>主 ${NBA.fmtSpread(spHome)}</div>
           <span>總 ${g.close_total || '—'}</span>
         </div>`
      : `<div class="vs-tag">客 @ 主</div>`;

    return `
      <article class="game-card ${hasStrong ? 'has-strong' : ''}">
        <div class="gc-top">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            ${stChip}
            ${lockBadge}
            ${frozenBadge}
          </div>
          <div style="display:flex;align-items:center;gap:6px">
            ${g.status === 'FINAL' ? `<button type="button" class="btn btn-soft btn-sm" style="padding:2px 8px;font-size:11px" data-boxscore-gid="${NBA.esc(g.game_id)}">📊 球員數據</button>` : ''}
            ${!NBA.isStatic && NBA.health.ai ? `<button type="button" class="btn btn-soft btn-sm" style="padding:2px 8px;font-size:11px" onclick="NBA.openAiGameDive('${NBA.esc(g.game_id)}')">🤖 AI 解盤</button>` : ''}
            <span style="font-weight:700;color:#94a3b8" title="模型版本 ${NBA.esc(p.model_version || '')} · 盤口來源 ${NBA.esc(g.odds_provider || 'DraftKings')}">${NBA.esc(p.model_version || '')}</span>
          </div>
        </div>

        <div class="gc-teams">
          <div class="tm-side away tm-link" data-team-link="${NBA.esc(a.abbr)}" title="點擊查看 ${NBA.esc(a.zh)} 球隊戰績、運彩過盤與球員數據">
            <img decoding="async" class="tm-logo" src="${NBA.esc(a.logo)}" alt="${NBA.esc(a.zh)}" loading="lazy">
            <div style="min-width:0">
              <div class="tm-name">${NBA.esc(a.zh)} <span style="font-weight:600;font-size:12px;color:#64748b">${NBA.esc(a.abbr)} ›</span></div>
              <div class="tm-meta">
                <span>${NBA.esc(g.away_record || a.record)} · 過盤 ${a.ats_w || 0}-${a.ats_l || 0}</span>
                ${aRest ? `<span class="chip ${aRest.includes('⚠️') ? 'warn' : 'muted'}">${NBA.esc(aRest)}</span>` : ''}
              </div>
            </div>
          </div>

          <div class="vs-center">${centerHtml}</div>

          <div class="tm-side home tm-link" data-team-link="${NBA.esc(h.abbr)}" title="點擊查看 ${NBA.esc(h.zh)} 球隊戰績、運彩過盤與球員數據">
            <img decoding="async" class="tm-logo" src="${NBA.esc(h.logo)}" alt="${NBA.esc(h.zh)}" loading="lazy">
            <div style="min-width:0">
              <div class="tm-name"><span style="font-weight:600;font-size:12px;color:#64748b">‹ ${NBA.esc(h.abbr)}</span> ${NBA.esc(h.zh)}</div>
              <div class="tm-meta">
                ${hRest ? `<span class="chip ${hRest.includes('⚠️') ? 'warn' : 'muted'}">${NBA.esc(hRest)}</span>` : ''}
                <span>${NBA.esc(g.home_record || h.record)} · 過盤 ${h.ats_w || 0}-${h.ats_l || 0}</span>
              </div>
            </div>
          </div>
        </div>

        <div class="pick-box">
          <div class="pick-cell tier-${atsWatch ? 'WATCH' : p.ats_tier}">
            <div class="pick-hdr">
              <span>🎯 讓分建議</span>
              <div style="display:flex;gap:4px;flex-wrap:wrap">
                ${tierBadge(p.ats_tier, atsWatch)}
                ${fac.selective_promo && fac.selective_promo.ats ? '<span class="chip info" title="讓分 [0.50, 0.60) 且 ≥2 個獨立因子同向各 ≥0.20 分（無銳利盤反向），安全升格次推">共振升格</span>' : ''}
                ${sharpBadge(sc.ats_status, sc.ats_align, sc.ats_boost)}
                ${p.ats_pick !== 'PASS' && fac.calibration ? (fac.calibration.ats_tw_playable ? `<span class="chip ok" title="校準勝率達台彩 1.75x 損益線 (57.14%) 以上">台彩+EV</span>` : (NBA.PUBLIC ? `<span class="chip muted" title="校準勝率未達台彩 1.75x 損益兩平門檻 (57.14%)">未達台彩門檻</span>` : `<span class="chip muted" title="僅達國際盤 52.38% 門檻，台彩 1.75x 建議觀望">僅國際盤</span>`)) : ''}
                ${fac.calibration && fac.calibration.clv_ats != null ? `<span class="chip ${fac.calibration.clv_ats >= 0 ? 'info' : 'warn'}" title="相較開賽前收盤線之 CLV 價差">CLV ${NBA.fmtSigned(fac.calibration.clv_ats, 1)}</span>` : ''}
                ${g.status === 'FINAL' ? resultBadge(p.ats_result) : ''}
              </div>
            </div>
            <div class="pick-target">${NBA.esc(atsTargetTxt)}</div>
            <div class="pick-edge">
              合理盤 主 ${NBA.fmtSpread(p.fair_spread_home)} · Edge <strong>+${Number(p.ats_edge || 0).toFixed(2)}</strong>
              ${p.rec_units_ats > 0 ? ` · <strong>${p.rec_units_ats}u</strong> (${fac.calibration && fac.calibration.ats_win_prob ? fac.calibration.ats_win_prob : p.ats_conf}%)` : atsWatch ? ' · 次選觀察' : ''}
              ${spMoveTag}
            </div>
            ${fmtFrozenDiff(fzAts, p.ats_tier, p.ats_pick !== 'PASS' ? p.ats_pick : p.ats_lean_side, 'ATS')}
          </div>

          <div class="pick-cell tier-${ouWatch ? 'WATCH' : p.ou_tier}">
            <div class="pick-hdr">
              <span>↕️ 大小分建議</span>
              <div style="display:flex;gap:4px;flex-wrap:wrap">
                ${tierBadge(p.ou_tier, ouWatch)}
                ${sharpBadge(sc.ou_status, sc.ou_align, sc.ou_boost)}
                ${p.ou_pick !== 'PASS' && fac.calibration ? (fac.calibration.ou_tw_playable ? `<span class="chip ok" title="校準勝率達台彩 1.75x 損益線 (57.14%) 以上">台彩+EV</span>` : (NBA.PUBLIC ? `<span class="chip muted" title="校準勝率未達台彩 1.75x 損益兩平門檻 (57.14%)">未達台彩門檻</span>` : `<span class="chip muted" title="僅達國際盤 52.38% 門檻，台彩 1.75x 建議觀望">僅國際盤</span>`)) : ''}
                ${fac.calibration && fac.calibration.clv_ou != null ? `<span class="chip ${fac.calibration.clv_ou >= 0 ? 'info' : 'warn'}" title="相較開賽前收盤線之 CLV 價差">CLV ${NBA.fmtSigned(fac.calibration.clv_ou, 1)}</span>` : ''}
                ${g.status === 'FINAL' ? resultBadge(p.ou_result) : ''}
              </div>
            </div>
            <div class="pick-target">${NBA.esc(ouTargetTxt)}</div>
            <div class="pick-edge">
              預估總分 <strong>${p.pred_total != null ? Number(p.pred_total).toFixed(1) : '—'}</strong> · Edge <strong>+${Number(p.ou_edge || 0).toFixed(2)}</strong>
              ${p.rec_units_ou > 0 ? ` · <strong>${p.rec_units_ou}u</strong> (${fac.calibration && fac.calibration.ou_win_prob ? fac.calibration.ou_win_prob : p.ou_conf}%)` : ouWatch ? ' · 次選觀察' : ''}
              ${totMoveTag}
            </div>
            ${fmtFrozenDiff(fzOu, p.ou_tier, p.ou_pick !== 'PASS' ? p.ou_pick : p.ou_lean_side, 'OU')}
          </div>
        </div>

        <div class="gc-foot">
          <div class="gc-pills">
            ${popRationaleHtml}
            ${popInjHtml}
            ${popMarketHtml}
            ${pretipHtml ? `<span class="chip warn" title="06:40 賽前有臨場異動，請移至「解盤依據」或展開詳細查看">⏰ 06:40 異動</span>` : ''}
          </div>
        </div>

        <details class="gc-details">
          <summary><span class="gc-chev">▾</span> 展開詳細分析（盤口明細 · 先發名單 · 模型因子）</summary>
          <div class="gc-drawer-body">
            ${rationaleContentHtml}
            ${reanalysisHtml}
            ${oddsStripHtml}
            ${sharpRefHtml}
            ${injHtml}
            ${lineupInlineHtml}
            ${factorBarsHtml}
          </div>
        </details>
      </article>`;
  }

  NBA.pages.picks = function (root) {
    const snap = NBA.snap;
    const meta = snap.meta || {};
    const dates = snap.dates || [];
    const activeDate = NBA.state.picksDate || meta.default_picks_date;

    const quickDates = dates.slice(-6);
    const dayGames = (snap.games || []).filter((g) => g.tw_date === activeDate);

    const strongCnt = dayGames.filter((g) => g.pred.ats_tier === 'STRONG' || g.pred.ou_tier === 'STRONG').length;
    const atsRecCnt = dayGames.filter((g) => g.pred.ats_pick !== 'PASS').length;
    const ouRecCnt = dayGames.filter((g) => g.pred.ou_pick !== 'PASS').length;
    const pl = snap.pick_ledger || {};
    const fzStrong = (pl.groups && pl.groups.STRONG) || {};
    const oddsReadyCnt = dayGames.filter((g) => g.close_spread_home != null || g.close_total).length;

    const watchlistTop2 = [];
    if (atsRecCnt === 0 && ouRecCnt === 0 && oddsReadyCnt > 0) {
      for (const g of dayGames) {
        const h = NBA.teamOf(g.home_abbr);
        const a = NBA.teamOf(g.away_abbr);
        const p = g.pred || {};
        if (g.close_spread_home != null && Number(p.ats_edge || 0) > 0) {
          const side = p.ats_lean_side || 'HOME';
          const tm = side === 'HOME' ? h : a;
          const line = side === 'HOME' ? Number(g.close_spread_home) : -Number(g.close_spread_home);
          watchlistTop2.push({
            game_id: g.game_id,
            market: 'ATS',
            matchup: `${a.zh}@${h.zh}`,
            label: `${tm.zh} ${NBA.fmtSpread(line)}（${line < 0 ? '讓分' : line > 0 ? '受讓' : 'PK'}）`,
            edge: Number(p.ats_edge || 0),
          });
        }
        if (g.close_total && Number(p.ou_edge || 0) > 0) {
          const side = p.ou_lean_side || 'OVER';
          watchlistTop2.push({
            game_id: g.game_id,
            market: 'OU',
            matchup: `${a.zh}@${h.zh}`,
            label: `${a.zh}@${h.zh} ${side === 'OVER' ? '大分 OVER' : '小分 UNDER'} ${g.close_total}`,
            edge: Number(p.ou_edge || 0),
          });
        }
      }
      watchlistTop2.sort((x, y) => y.edge - x.edge);
    }
    const topWatch = watchlistTop2.slice(0, 2);

    const f = ['ALL', 'STRONG', 'ATS', 'OU'].includes(NBA.state.picksFilter) ? NBA.state.picksFilter : 'ALL';
    const q = (NBA.state.picksSearch || '').trim().toLowerCase();
    const filtered = dayGames.filter((g) => {
      if (f === 'STRONG' && !(g.pred.ats_tier === 'STRONG' || g.pred.ou_tier === 'STRONG')) return false;
      if (f === 'ATS' && g.pred.ats_pick === 'PASS') return false;
      if (f === 'OU' && g.pred.ou_pick === 'PASS') return false;
      if (q) {
        const h = NBA.teamOf(g.home_abbr);
        const a = NBA.teamOf(g.away_abbr);
        const hay = `${g.home_abbr} ${g.away_abbr} ${h.zh} ${a.zh} ${h.en} ${a.en}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const ptSup = snap.pretipoff_supplemental || {};
    const ptDayEvents = (ptSup.events || []).filter((ev) => ev.tw_date === activeDate);

    root.innerHTML = `
      <div class="sec-hdr">
        <div>
          <h1 class="sec-title">🎯 今日／明日解盤</h1>
          <div class="sec-sub">
            每日 18:00 初盤 / 23:00 定盤 · 更新：${NBA.esc(meta.generated_at_tw || '')}
          </div>
        </div>
        <input class="inp" id="picksSearchInp" placeholder="搜尋球隊（例：塞爾提克 / LAL / 勇士）…" value="${NBA.esc(NBA.state.picksSearch)}" style="min-width:240px">
      </div>

      <div class="date-bar">
        <span style="font-size:12.5px;font-weight:700;color:#475569">📅 台灣開賽日：</span>
        ${quickDates.map((d) => `
          <button type="button" class="date-pill ${d.tw_date === activeDate ? 'active' : ''}" data-dt="${NBA.esc(d.tw_date)}">
            <span>${NBA.esc(d.tw_date.slice(5))} ${NBA.esc(dateRoleLabel(d.tw_date, meta))}</span>
            <span class="cnt">${d.total}場</span>
          </button>
        `).join('')}
        <select class="inp" id="picksDateSel" style="margin-left:auto;padding:5px 9px;font-size:12.5px">
          ${dates.map((d) => `<option value="${NBA.esc(d.tw_date)}" ${d.tw_date === activeDate ? 'selected' : ''}>${NBA.esc(d.tw_date)}（${d.total} 場 · 完賽 ${d.final}）</option>`).join('')}
        </select>
      </div>

      <div class="kpi-grid">
        <button type="button" class="kpi-card ${f === 'ALL' ? 'active' : ''}" data-pf="ALL">
          <div class="kpi-lbl"><span>當日總場次</span><span>全部</span></div>
          <div class="kpi-val">${dayGames.length} 場</div>
          <div class="kpi-sub">台灣日期 ${NBA.esc(activeDate)}</div>
        </button>
        <button type="button" class="kpi-card ${f === 'STRONG' ? 'active' : ''}" data-pf="STRONG">
          <div class="kpi-lbl"><span>🔥 強推精選</span><span class="chip strong">首選</span></div>
          <div class="kpi-val">${strongCnt} 場</div>
          <div class="kpi-sub">${fzStrong.n > 0 ? `凍結 ${fzStrong.w}W-${fzStrong.l}L (${fzStrong.win_rate}%)` : `回測 ${snap.kpi.strong_win_rate}%`}</div>
        </button>
        <button type="button" class="kpi-card ${f === 'ATS' ? 'active' : ''}" data-pf="ATS">
          <div class="kpi-lbl"><span>✅ 讓分推薦</span><span>Spread</span></div>
          <div class="kpi-val">${atsRecCnt} 場</div>
          <div class="kpi-sub">已過濾無優勢場次</div>
        </button>
        <button type="button" class="kpi-card ${f === 'OU' ? 'active' : ''}" data-pf="OU">
          <div class="kpi-lbl"><span>↕️ 大小分推薦</span><span>O/U</span></div>
          <div class="kpi-val">${ouRecCnt} 場</div>
          <div class="kpi-sub">結合背靠背與總分回歸</div>
        </button>
      </div>

      ${ptDayEvents.length
        ? `<div class="card" style="background:#fefce8;border-color:#fde047;margin-bottom:14px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <strong style="font-size:13.5px;color:#854d0e">⏰ ${NBA.esc(activeDate.slice(5))} 06:40 賽前臨場異動</strong>
                <span class="chip warn">${ptDayEvents.length} 筆</span>
              </div>
              <span style="font-size:11.5px;color:#a16207">更新：${NBA.esc(ptSup.updated_at || '')}</span>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:8px">
              ${ptDayEvents.map((ev) => {
                const hT = NBA.teamOf(ev.home_abbr);
                const aT = NBA.teamOf(ev.away_abbr);
                const actMap = { NEW_PICK: '🆕 臨場補單', UPGRADED: '⬆️ 升格強推', DOWNGRADED: '⚠️ 臨場降級', FLIPPED: '🔄 方向反轉' };
                const clsMap = { NEW_PICK: 'ok', UPGRADED: 'strong', DOWNGRADED: 'bad', FLIPPED: 'bad' };
                const mLbl = ev.market === 'ATS' ? '讓分' : '大小分';
                const sLbl = ev.market === 'ATS'
                  ? (ev.live_pick === 'HOME' ? `${hT.zh} ${NBA.fmtSpread(ev.live_line)}` : ev.live_pick === 'AWAY' ? `${aT.zh} ${NBA.fmtSpread(ev.live_line != null ? -Number(ev.live_line) : null)}` : '轉觀望')
                  : (ev.live_pick === 'OVER' ? `大分 OVER ${ev.live_line}` : ev.live_pick === 'UNDER' ? `小分 UNDER ${ev.live_line}` : '轉觀望');
                return `<div style="padding:8px 10px;border-radius:8px;background:#fff;border:1px solid #fde68a;font-size:12.5px">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
                    <strong>${NBA.esc(aT.zh)} @ ${NBA.esc(hT.zh)} · ${mLbl}</strong>
                    <span class="chip ${clsMap[ev.action] || 'info'}">${actMap[ev.action] || ev.action}</span>
                  </div>
                  <div style="margin-top:4px;color:#1e293b">06:40 建議：<strong>${NBA.esc(sLbl)}</strong>（${NBA.esc(ev.live_tier)} · Edge +${Number(ev.live_edge || 0).toFixed(2)}，23:00 原為 ${NBA.esc(ev.locked_tier)}）</div>
                </div>`;
              }).join('')}
            </div>
          </div>`
        : ''}

      ${topWatch.length
        ? `<div class="card" style="background:#f8fafc;border-color:#cbd5e1;margin-bottom:14px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <strong style="font-size:13.5px;color:#0f172a">🔭 今日 Top ${topWatch.length} 候選觀察（輕注參考）</strong>
                <span class="chip warn">尚未達正式推薦門檻</span>
              </div>
              <span style="font-size:12px;color:#475569">已開盤 ${oddsReadyCnt}/${dayGames.length} 場</span>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:10px">
              ${topWatch.map((cw, idx) => `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 11px;border-radius:8px;background:#fff;border:1px solid #e2e8f0">
                  <div>
                    <div style="font-size:11.5px;color:#64748b">#${idx + 1} ${NBA.esc(cw.matchup)} · ${cw.market === 'ATS' ? '讓分候選' : '大小分候選'}</div>
                    <div style="font-size:13px;font-weight:700;color:#1e293b;margin-top:2px">${NBA.esc(cw.label)} <span style="color:#2563eb">(Edge +${cw.edge.toFixed(2)})</span></div>
                  </div>
                </div>
              `).join('')}
            </div>
          </div>`
        : ''}

      ${filtered.length
        ? `<div class="games-grid">${filtered.map(renderGameCard).join('')}</div>`
        : `<div class="empty-box">目前篩選條件下沒有符合的 NBA 賽事，請切換上方日期或點擊「當日總場次」檢視全部。</div>`}
    `;

    const dSel = document.getElementById('picksDateSel');
    if (dSel) {
      dSel.onchange = () => {
        NBA.state.picksDate = dSel.value;
        NBA.render();
      };
    }
    NBA.bindLiveSearch('picksSearchInp', (v) => { NBA.state.picksSearch = v; });
  };
})();
