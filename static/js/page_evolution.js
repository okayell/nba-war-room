/* Page 4: 🧠 模型賽後檢討 ＆ 自我進化中心 (#/evolution) */
(function () {
  'use strict';
  const NBA = window.NBA;

  function renderEvoSvg(timeline) {
    if (!timeline || !timeline.length) return '<div class="empty-box">尚無完賽進化紀錄</div>';
    const W = 760;
    const H = 220;
    const padL = 46;
    const padR = 24;
    const padT = 22;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const yMin = 35;
    const yMax = 75;
    const yOf = (pct) => padT + plotH - ((Math.max(yMin, Math.min(yMax, pct)) - yMin) / (yMax - yMin)) * plotH;
    const xOf = (i) => padL + (timeline.length === 1 ? plotW / 2 : (i / (timeline.length - 1)) * plotW);

    const beY = yOf(52.38);
    const strongPts = timeline.map((t, i) => `${xOf(i).toFixed(1)},${yOf(t.cum_strong_win_rate).toFixed(1)}`).join(' ');
    const basePts = timeline.map((t, i) => `${xOf(i).toFixed(1)},${yOf(t.cum_all_win_rate).toFixed(1)}`).join(' ');

    return `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
        ${[40, 50, 60, 70].map((v) => `
          <line x1="${padL}" y1="${yOf(v)}" x2="${W - padR}" y2="${yOf(v)}" stroke="#e2e8f0" stroke-width="1"/>
          <text x="${padL - 8}" y="${yOf(v) + 4}" text-anchor="end" font-size="11" fill="#64748b">${v}%</text>
        `).join('')}
        <!-- 52.38% Sportsbook Vig Breakeven Line -->
        <line x1="${padL}" y1="${beY}" x2="${W - padR}" y2="${beY}" stroke="#dc2626" stroke-dasharray="5,4" stroke-width="1.5"/>
        <text x="${W - padR - 4}" y="${beY - 5}" text-anchor="end" font-size="11" font-weight="700" fill="#dc2626">52.38% 運彩損益兩平線 (-110 水錢)</text>

        <!-- Naive Baseline Polyline -->
        <polyline fill="none" stroke="#94a3b8" stroke-width="2" stroke-dasharray="3,3" points="${basePts}"/>
        <!-- Evolved Strong Win Rate Polyline -->
        <polyline fill="none" stroke="#2563eb" stroke-width="3" points="${strongPts}"/>

        ${timeline.map((t, i) => `
          <circle cx="${xOf(i)}" cy="${yOf(t.cum_strong_win_rate)}" r="4.5" fill="#2563eb" stroke="#fff" stroke-width="1.5">
            <title>${t.et_date} (${t.model_version})：強推累積勝率 ${t.cum_strong_win_rate}%</title>
          </circle>
          <text x="${xOf(i)}" y="${H - 10}" text-anchor="middle" font-size="10.5" fill="#475569">${NBA.esc(t.model_version)}</text>
        `).join('')}
      </svg>`;
  }

  function renderFactorRows(list) {
    return list.map((f) => {
      const delta = Number(f.delta_w || 0);
      const dChip = delta > 0.005
        ? `<span class="chip ok">▲ +${delta.toFixed(3)} 調升</span>`
        : delta < -0.005
        ? `<span class="chip warn">▼ ${delta.toFixed(3)} 調降</span>`
        : `<span class="chip muted">持平</span>`;
      const hrColor = f.trials === 0 ? '#64748b' : f.hit_rate >= 54 ? '#15803d' : f.hit_rate < 49 ? '#b45309' : '#334155';
      return `
        <tr>
          <td><span class="chip ${f.market.includes('ATS') ? 'info' : 'strong'}">${NBA.esc(f.market)}</span></td>
          <td>
            <strong>${NBA.esc(f.name_zh)}</strong>
            <div style="font-size:11.5px;color:#64748b">${NBA.esc(f.desc_zh)}</div>
          </td>
          <td class="num">${f.init_w.toFixed(3)}</td>
          <td class="num"><strong>${f.cur_w.toFixed(3)}</strong></td>
          <td>${dChip}</td>
          <td class="num">${f.trials > 0 ? `${f.hits}/${f.trials}` : '待賽前觸發'}</td>
          <td class="num"><strong style="color:${hrColor}">${f.trials > 0 ? f.hit_rate.toFixed(1) + '%' : '—'}</strong></td>
        </tr>`;
    }).join('');
  }

  function renderFrozenLedgerCard(pl) {
    const groups = (pl && pl.groups) || {};
    const replay = (pl && pl.replay_groups) || {};
    const recent = (pl && pl.recent) || [];
    const wMin = (pl && pl.watch_min_edge) || { ATS: 0.4, OU: 0.6 };
    const promoN = (pl && pl.promote_min_graded) || 100;
    const promoWr = (pl && pl.promote_min_win_rate) || 57.14;
    const wg = groups.WATCH || { w: 0, l: 0, p: 0, void: 0, pending: 0, n: 0, win_rate: null };
    const progPct = Math.min(100, Math.round(((wg.n || 0) / promoN) * 100));

    const fmtRec = (g) => {
      if (!g) return '0勝 0敗';
      const parts = [`${g.w || 0}勝 ${g.l || 0}敗`];
      if (g.p) parts.push(`${g.p}走`);
      if (g.void) parts.push(`${g.void}作廢`);
      if (g.pending) parts.push(`待完賽 ${g.pending}`);
      return parts.join(' · ');
    };
    const fmtWr = (g) => {
      if (!g || !g.n || g.win_rate == null) return '<span style="color:#64748b">待完賽</span>';
      const clr = g.win_rate >= promoWr ? '#15803d' : g.win_rate >= 52.38 ? '#2563eb' : '#b45309';
      return `<strong style="color:${clr}">${Number(g.win_rate).toFixed(1)}%</strong>`;
    };
    const fmtReplay = (g) => {
      if (!g || !g.n || g.win_rate == null) return '—';
      return `${g.w}勝 ${g.l}敗（${Number(g.win_rate).toFixed(1)}%）`;
    };

    const rowsSpec = [
      { key: 'STRONG', label: '🔥 強推精選 (STRONG)', sub: '正式主推', chip: 'strong' },
      { key: 'LEAN', label: '✅ 共振推薦 (LEAN)', sub: '正式次推（≥2 因子同向）', chip: 'info' },
      { key: 'REC', label: '📊 正式推薦合計', sub: 'STRONG ＋ LEAN', chip: 'ok', bold: true },
      { key: 'WATCH', label: '🔭 次選觀察組（合計）', sub: `不計入主勝率 · 讓分≥${wMin.ATS.toFixed(2)} / 大小≥${wMin.OU.toFixed(2)}`, chip: 'watch' },
      { key: 'WATCH_ATS', label: '　└ 觀察組 · 讓分 (ATS)', sub: `Edge ≥ ${wMin.ATS.toFixed(2)} 的觀望盤口`, chip: 'muted' },
      { key: 'WATCH_OU', label: '　└ 觀察組 · 大小分 (O/U)', sub: `Edge ≥ ${wMin.OU.toFixed(2)} 的觀望盤口`, chip: 'muted' },
      { key: 'PASS', label: '⚖️ 其餘觀望 (PASS)', sub: '對照基準（照模型微偏方向）', chip: 'muted' },
    ];

    const tierChip = (t) => {
      if (t === 'STRONG') return '<span class="chip strong">🔥 強推</span>';
      if (t === 'LEAN') return '<span class="chip info">✅ 共振</span>';
      if (t === 'WATCH') return '<span class="chip watch">🔭 次選觀察</span>';
      return '<span class="chip muted">⚖️ 觀望</span>';
    };
    const resChip = (r) => {
      if (r === 'WIN') return '<span class="chip ok">✅ 過盤</span>';
      if (r === 'LOSS') return '<span class="chip bad">❌ 未過</span>';
      if (r === 'PUSH') return '<span class="chip warn">➖ 走水</span>';
      if (r === 'VOID') return '<span class="chip muted">作廢</span>';
      return '<span class="chip frozen">待完賽</span>';
    };
    const fmtSideLine = (r) => {
      const h = NBA.teamOf(r.home_abbr);
      const a = NBA.teamOf(r.away_abbr);
      if (r.market === 'ATS') {
        const tm = r.side === 'HOME' ? h : a;
        const ln = r.side === 'HOME' ? Number(r.line) : -Number(r.line);
        return `${tm.zh} ${NBA.fmtSpread(ln)}`;
      }
      return `${r.side === 'OVER' ? '大分' : '小分'} ${r.line}`;
    };

    const promoStatus = wg.n >= promoN
      ? (wg.win_rate >= promoWr
        ? `✅ 已達 ${promoN} 場且勝率 ${wg.win_rate}% ≥ ${promoWr}%，可人工評估升格`
        : `⚠️ 已滿 ${promoN} 場但勝率 ${wg.win_rate}% < ${promoWr}%，維持不升格`)
      : `累積進度 ${wg.n || 0} / ${promoN} 場（待完賽 ${wg.pending || 0} 場；未達標前絕不自動併入正式推薦）`;

    return `
      <div class="card" style="margin-bottom:14px;border-color:#a5f3fc;background:#f8feff">
        <div class="sec-hdr" style="margin-bottom:10px">
          <div>
            <h3 class="sec-title" style="font-size:15px">🧊 賽前凍結實戰帳本（零回溯改寫）＆ 🔭 次選觀察組</h3>
            <div class="sec-sub">
              每晚 23:00 定盤當下將推薦與次選觀察寫入唯讀帳本（含雜湊防竄改），後續改版絕不覆寫；與右側全季回測分開統計
              ${pl && pl.started_tw ? ` · 起始日 <strong>${NBA.esc(pl.started_tw)}</strong>（已凍結 ${pl.games || 0} 場／${pl.rows || 0} 盤口）` : ' · 將於今晚 23:00 定盤自動寫入首批凍結紀錄'}
            </div>
          </div>
          <span class="chip frozen">🔒 Insert-Only 帳本</span>
        </div>

        <div class="tbl-wrap" style="margin-bottom:10px">
          <table class="data-tbl">
            <thead>
              <tr>
                <th>分組</th>
                <th>🧊 賽前凍結戰績（實戰）</th>
                <th class="num">凍結勝率</th>
                <th>📈 全季回測對照</th>
              </tr>
            </thead>
            <tbody>
              ${rowsSpec.map((rs) => {
                const fg = groups[rs.key];
                const rg = replay[rs.key];
                return `
                  <tr${rs.bold ? ' style="background:#f0fdfa;font-weight:700"' : ''}>
                    <td>
                      <div><strong>${NBA.esc(rs.label)}</strong></div>
                      <div style="font-size:11.5px;color:#64748b">${NBA.esc(rs.sub)}</div>
                    </td>
                    <td>${NBA.esc(fmtRec(fg))}</td>
                    <td class="num">${fmtWr(fg)}</td>
                    <td style="color:#475569">${NBA.esc(fmtReplay(rg))}</td>
                  </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>

        <div style="background:#faf5ff;border:1px solid #ddd6fe;border-radius:8px;padding:9px 12px;font-size:12px;color:#4c1d95">
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <strong>🔭 次選觀察組升格評估門檻（滿 ${promoN} 場且勝率 ≥ 台彩損益線 ${promoWr}%）</strong>
            <span>${NBA.esc(promoStatus)}</span>
          </div>
          <div class="watch-bar-track"><span class="watch-bar-fill" style="width:${progPct}%"></span></div>
        </div>

        ${recent.length ? `
          <details style="margin-top:10px;font-size:12.5px"${recent.length <= 10 ? ' open' : ''}>
            <summary style="cursor:pointer;font-weight:700;color:#0e7490">📋 展開近期賽前凍結明細（正式推薦 ＋ 次選觀察，最新 ${recent.length} 筆）</summary>
            <div class="tbl-wrap" style="margin-top:8px">
              <table class="data-tbl">
                <thead>
                  <tr>
                    <th>台灣日</th>
                    <th>對戰</th>
                    <th>市場</th>
                    <th>凍結級別</th>
                    <th>凍結方向與盤口</th>
                    <th class="num">Edge</th>
                    <th>凍結時間</th>
                    <th>結果</th>
                  </tr>
                </thead>
                <tbody>
                  ${recent.map((r) => {
                    const a = NBA.teamOf(r.away_abbr);
                    const h = NBA.teamOf(r.home_abbr);
                    return `
                      <tr>
                        <td>${NBA.esc(String(r.tw_date || '').slice(5))}</td>
                        <td><strong>${NBA.esc(a.zh)} @ ${NBA.esc(h.zh)}</strong></td>
                        <td>${r.market === 'ATS' ? '讓分' : '大小分'}</td>
                        <td>${tierChip(r.tier)}</td>
                        <td><strong>${NBA.esc(fmtSideLine(r))}</strong></td>
                        <td class="num">+${Number(r.edge || 0).toFixed(2)}</td>
                        <td style="font-size:11.5px;color:#64748b">${NBA.esc(String(r.frozen_at || '').slice(5, 16))}</td>
                        <td>${resChip(r.result)}</td>
                      </tr>`;
                  }).join('')}
                </tbody>
              </table>
            </div>
          </details>` : ''}
      </div>`;
  }

  NBA.pages.evolution = function (root) {
    const snap = NBA.snap;
    const evo = snap.evolution || {};
    const pl = snap.pick_ledger || {};
    const k = snap.kpi || {};
    const bc = evo.baseline_comparison || {};
    const cal = evo.calibration_summary || {};
    const clv = evo.clv_summary || {};
    const allFactors = [...(evo.ats_factors || []), ...(evo.ou_factors || [])];
    const memo = evo.ai_coach_memo;

    const memoHtml = memo
      ? `
        <div class="card" style="background:#f8fbff;border-color:#bfdbfe;margin-bottom:14px">
          <div class="sec-hdr" style="margin-bottom:8px">
            <div>
              <strong style="font-size:15px;color:#1e40af">🤖 AI 進化教練最新檢討報告：${NBA.esc(memo.headline || '')}</strong>
              <div class="sec-sub">產生時間：${NBA.esc(memo.generated_at || '')}</div>
            </div>
            ${!NBA.isStatic && NBA.health.ai ? `<button type="button" class="btn btn-soft btn-sm" id="runAiCoachBtn">↻ 重新執行 AI 賽後深度檢討</button>` : ''}
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;font-size:13px">
            <div>
              <strong>🔍 近期敗因與優勢歸納：</strong>
              <ul style="margin:6px 0 0;padding-left:18px;color:#334155">
                ${(memo.reflection_points || []).map((x) => `<li>${NBA.esc(x)}</li>`).join('')}
              </ul>
            </div>
            <div>
              <strong>⚙️ 下注紀律與權重優化策略：</strong>
              <ul style="margin:6px 0 0;padding-left:18px;color:#334155">
                ${(memo.strategy_upgrades || []).map((x) => `<li>${NBA.esc(x)}</li>`).join('')}
              </ul>
            </div>
            <div>
              <strong>🎯 隔日最值得鎖定切入點：</strong>
              <ul style="margin:6px 0 0;padding-left:18px;color:#334155">
                ${(memo.tomorrow_best_angles || []).map((x) => `<li>${NBA.esc(x)}</li>`).join('')}
              </ul>
            </div>
          </div>
        </div>`
      : (!NBA.isStatic && NBA.health.ai
        ? `<div class="card" style="background:#f8fbff;border-color:#bfdbfe;margin-bottom:14px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
            <div>
              <strong style="color:#1e40af">🤖 AI 賽後檢討與進化教練（Jetski Connect-RPC）</strong>
              <div class="sec-sub">讓 AI 深度檢視近期過盤失誤場次、各因子命中率高低，產出明日具體進場與避雷策略並永久保存。</div>
            </div>
            <button type="button" class="btn btn-primary btn-sm" id="runAiCoachBtn">🤖 立即執行 AI 賽後深度檢討</button>
          </div>`
        : '');

    root.innerHTML = `
      <div class="sec-hdr">
        <div>
          <h1 class="sec-title">🧠 盤口模型賽後檢討 ＆ 自我進化中心 (${NBA.esc(snap.meta.model_version)})</h1>
          <div class="sec-sub">每日 14:15 完賽後自動逐場復盤對獎：調升實戰高勝率因子權重、調降失準雜訊因子，並啟動防呆護欄持續拉高精選勝率</div>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card static-kpi">
          <div class="kpi-lbl"><span>① 未進化初階基準（場均分差全買）</span></div>
          <div class="kpi-val" style="color:#64748b">${bc.static_win_rate || 50.0}%</div>
          <div class="kpi-sub">${bc.static_w || 0}勝 ${bc.static_l || 0}敗（低於水錢線，長期必虧）</div>
        </div>
        <div class="kpi-card static-kpi">
          <div class="kpi-lbl"><span>② 全季回測 · 全部推薦（強推＋共振）</span></div>
          <div class="kpi-val" style="color:#2563eb">${k.rec_win_rate}%</div>
          <div class="kpi-sub">${k.rec_w}勝 ${k.rec_l}敗（站上 52.38% 損益兩平線）</div>
        </div>
        <div class="kpi-card static-kpi" style="border-color:#86efac;background:#f0fdf4">
          <div class="kpi-lbl"><span>③ 🔥 全季回測 · 強推精選 (STRONG)</span><span class="chip ok">回測對照</span></div>
          <div class="kpi-val" style="color:#15803d">${k.strong_win_rate}%</div>
          <div class="kpi-sub">${k.strong_w}勝 ${k.strong_l}敗 · 累積淨利 ${NBA.fmtSigned(k.units_pnl, 2)}u (ROI ${NBA.fmtSigned(k.roi_pct, 2)}%)</div>
        </div>
        <div class="kpi-card static-kpi">
          <div class="kpi-lbl"><span>④ 台彩 1.75x 門檻 ＆ CLV 校準</span></div>
          <div class="kpi-val">${cal.tw_playable_win_rate != null ? `${cal.tw_playable_win_rate}%` : `${snap.meta.evolution_steps} 次`}</div>
          <div class="kpi-sub">
            台彩+EV：${cal.tw_playable_w || 0}勝${cal.tw_playable_l || 0}敗 (ROI ${NBA.fmtSigned(cal.tw_playable_roi_pct || 0, 1)}%) · Brier ${(cal.brier_score || 0.25).toFixed(4)}
            ${clv.games_tracked > 0 ? ` · CLV ${NBA.fmtSigned(clv.ats_avg_clv || 0, 2)}分 (${clv.games_tracked}場)` : ' · CLV 06:40 自動追蹤中'}
          </div>
        </div>
      </div>

      ${renderFrozenLedgerCard(pl)}

      ${memoHtml}

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:14px;margin-bottom:14px">
        <div class="card">
          <div class="sec-hdr" style="margin-bottom:6px">
            <div>
              <h3 class="sec-title" style="font-size:15px">📈 Walk-Forward 累積勝率演進曲線（零未來函數回測）</h3>
              <div class="sec-sub">藍實線：🔥 強推精選累積勝率 ｜ 灰虛線：初階基準 ｜ 紅虛線：52.38% 運彩損益兩平門檻</div>
            </div>
          </div>
          ${renderEvoSvg(evo.timeline || [])}
        </div>

        <div class="card">
          <h3 class="sec-title" style="font-size:15px;margin-bottom:8px">🛡️ 失誤歸因統計 ＆ 已自動啟動防呆護欄</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
            ${(evo.error_breakdown || []).map((e) => `<span class="chip warn">${NBA.esc(e.label)} · ${e.count} 場</span>`).join('')}
          </div>
          <div style="display:flex;flex-direction:column;gap:8px">
            ${(evo.guardrails || []).map((g) => `
              <div style="background:#f8fafc;border:1px solid #e2e8f0;border-left:3px solid #16a34a;border-radius:7px;padding:8px 10px">
                <div style="font-weight:700;font-size:12.5px;color:#0f172a">✅ ${NBA.esc(g.title)}</div>
                <div style="font-size:12px;color:#475569;margin-top:2px">${NBA.esc(g.rule)}</div>
              </div>
            `).join('')}
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:14px">
        <div class="sec-hdr">
          <div>
            <h3 class="sec-title" style="font-size:15px">⚖️ 13 大量化解盤因子 · 實戰命中率與自我進化權重表</h3>
            <div class="sec-sub">系統於每個比賽日完賽後自動檢驗各因子方向是否與真實過盤一致，自動調升 >54% 高準度因子並壓低雜訊因子權重</div>
          </div>
        </div>
        <div class="tbl-wrap">
          <table class="data-tbl">
            <thead>
              <tr>
                <th>市場</th>
                <th>量化因子名稱 ＆ 邏輯說明</th>
                <th class="num">初始權重</th>
                <th class="num">進化後權重</th>
                <th>進化調整幅度</th>
                <th class="num">觸發命中 / 總場數</th>
                <th class="num">單因子實戰命中率</th>
              </tr>
            </thead>
            <tbody>${renderFactorRows(allFactors)}</tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 class="sec-title" style="font-size:15px;margin-bottom:10px">📜 每日賽後檢討與版本升級日誌 (Evolution Log)</h3>
        <div class="tbl-wrap">
          <table class="data-tbl">
            <thead>
              <tr>
                <th>美東比賽日</th>
                <th>升級版本</th>
                <th class="num">對獎場數</th>
                <th class="num">當日推薦戰績</th>
                <th class="num">累積強推勝率</th>
                <th>自動檢討與權重修正摘要</th>
              </tr>
            </thead>
            <tbody>
              ${(evo.timeline || []).slice().reverse().map((t) => `
                <tr>
                  <td><strong>${NBA.esc(t.et_date)}</strong></td>
                  <td><span class="chip info">${NBA.esc(t.model_version)}</span></td>
                  <td class="num">${t.games_graded} 場</td>
                  <td class="num">讓分 ${t.ats_wins}-${t.ats_losses} · 大小 ${t.ou_wins}-${t.ou_losses}</td>
                  <td class="num"><strong style="color:${t.cum_strong_win_rate >= 52.4 ? '#15803d' : '#b45309'}">${t.cum_strong_win_rate}%</strong></td>
                  <td style="font-size:12.5px;color:#334155">${NBA.esc(t.summary_zh)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;

    const coachBtn = document.getElementById('runAiCoachBtn');
    if (coachBtn) {
      coachBtn.onclick = async () => {
        coachBtn.disabled = true;
        coachBtn.textContent = '⏳ AI 教練深度復盤中（約 12–20 秒）…';
        try {
          const st = await NBA.apiPost('/api/ai/start', { kind: 'coach_postmortem' });
          for (let i = 0; i < 55; i++) {
            await new Promise((r) => setTimeout(r, 1300));
            const tk = await NBA.apiGet(`/api/ai/task?id=${encodeURIComponent(st.task)}`);
            if (tk.status === 'done') {
              await NBA.refreshAllData();
              NBA.toast('✅ AI 進化教練已完成最新賽後檢討與策略更新！');
              return;
            }
            if (tk.status === 'error') throw new Error(tk.error || 'AI 執行失敗');
          }
          throw new Error('AI 回覆逾時');
        } catch (e) {
          coachBtn.disabled = false;
          coachBtn.textContent = '🤖 立即執行 AI 賽後深度檢討';
          NBA.toast('⚠️ ' + e.message);
        }
      };
    }
  };
})();
