import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { api, STATIC_MODE } from '../api';
import { useLanguage } from '../i18n';
import { EventChart, fmt, levelOf, touchText, signed, TIMEFRAMES, type DetailLevel, type EventDomain } from '../components/EventChart';
import type { EventDetail, EventProduct, EventRollOption, EventRow, EventsResponse } from '../types';
import '../research.css';
import './events.css';

type Filters = Record<string, string>;
const EMPTY: Filters = {
  product: '', event_id: '', contract: '', date_from: '', date_to: '', direction: '', label: '',
  roll_day: '', roll_window: '', history_roll: '', label_roll: '',
};
/** 收进「高级」的筛选项；主栏只留品种、交易日区间与 Label。 */
const ADVANCED = ['event_id', 'contract', 'direction', 'roll_day', 'roll_window', 'history_roll', 'label_roll'];
/** 「距最近换月」滑块：0–20 个交易日，滑到最右为不限。 */
const WINDOW_MAX = 20;
const pct = (v: number | null | undefined) => (v == null ? '—' : `${(v * 100).toFixed(3)}%`);

export function Events() {
  const { t } = useLanguage();
  const [products, setProducts] = useState<EventProduct[]>();
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [advanced, setAdvanced] = useState(false);
  const [rolls, setRolls] = useState<EventRollOption[]>([]);
  const [result, setResult] = useState<EventsResponse>();
  const [detail, setDetail] = useState<EventDetail>();
  const [domain, setDomain] = useState<EventDomain>({ lo: 0, hi: 0 });
  const [view, setView] = useState('adj');
  const [tf, setTf] = useState('1');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | undefined>(undefined);
  const listRequest = useRef<AbortController | undefined>(undefined);
  const shown = useRef<string | undefined>(undefined);
  const applied = useRef<Filters>(EMPTY);
  const [nearbyRows, setNearbyRows] = useState<EventRow[]>([]);

  useEffect(() => {
    if (STATIC_MODE) return;
    const ctl = new AbortController();
    api.eventProducts(ctl.signal).then(({products:list}) => setProducts(list)).catch(e => { if(!ctl.signal.aborted)setError(String(e)); });
    return () => ctl.abort();
  }, []);
  useEffect(() => {
    if (STATIC_MODE || !filters.product) { setRolls([]); return; }
    const ctl = new AbortController();
    api.eventRolls(filters.product, ctl.signal).then((r) => setRolls(r.rolls)).catch(() => setRolls([]));
    return () => ctl.abort();
  }, [filters.product]);

  const query = useCallback((current: Filters) => {
    const params: Filters = {};
    Object.entries(current).forEach(([k, v]) => { if (v) params[k] = v; });
    applied.current = current;
    setBusy(true);
    listRequest.current?.abort();
    const ctl = new AbortController(); listRequest.current = ctl;
    api.events(params,ctl.signal).then(r => { if(!ctl.signal.aborted){setResult(r);setError('');} })
      .catch(e => { if(!ctl.signal.aborted)setError(String(e)); })
      .finally(() => { if(!ctl.signal.aborted)setBusy(false); });
  }, []);

  /** 打开事件详情；同一时刻只保留最后一次请求（附近事件里连续按 ↑↓ 时丢弃旧请求）。 */
  const open = useCallback((eventId: string, frame: string, scroll: boolean) => {
    pending.current?.abort();
    const ctl = new AbortController();
    pending.current = ctl;
    setBusy(true);
    api.eventDetail(eventId, frame, ctl.signal).then((d) => {
      if(ctl.signal.aborted)return;
      history.replaceState(null, '', `#salt03/${encodeURIComponent(eventId)}`);
      if (shown.current !== d.event_id) setView('adj');
      shown.current = d.event_id;
      setDetail(d); setDomain(d.tf === '1d' ? eventWindow(d) : { lo: 0, hi: d.bars.length }); setError('');
      if (scroll) requestAnimationFrame(() => document.querySelector('.ev-detail')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    }).catch((e) => { if (e.name !== 'AbortError') setError(String(e)); }).finally(() => { if (pending.current === ctl) setBusy(false); });
  }, []);

  useEffect(() => {
    if(STATIC_MODE)return;
    query(filters);
    const followHash = () => {
      const path=location.hash.match(/^#(?:events|salt03)(?:\/(.+))?$/);
      if(!path)return;
      const id=decodeURIComponent(path[1]??'');
      if(id && id!==shown.current)open(id, tf, true);
      else if(!id){pending.current?.abort();shown.current=undefined;setDetail(undefined);}
    };
    followHash();
    window.addEventListener('hashchange',followHash);
    return () => { window.removeEventListener('hashchange',followHash); pending.current?.abort(); listRequest.current?.abort(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const centerOn = (i: number | null | undefined) => {
    if (i == null || !detail) return;
    const total = detail.bars.length;
    const span = detail.tf === '1d'
      ? Math.min(total, Math.max(16, Math.min(domain.hi - domain.lo, 36)))
      : Math.min(total, Math.max(Math.min(60, total), Math.min(domain.hi - domain.lo, 600)));
    const lo = Math.max(0, Math.min(total - span, Math.round(i - span / 2)));
    setDomain({ lo, hi: lo + span });
  };
  const submit = (e: FormEvent) => { e.preventDefault(); query(filters); };
  const set = (key: string) => (e: { target: { value: string } }) => setFilters((f) => ({ ...f, [key]: e.target.value }));
  /** 选择类控件：改完立即查询；输入类控件（Event ID、合约、日期）按回车或「查询」。 */
  const apply = (patch: Filters) => { const next = { ...filters, ...patch }; setFilters(next); query(next); };
  const switchTf = (frame: string) => { setTf(frame); if (detail) open(detail.event_id, frame, false); };
  const activeAdvanced = ADVANCED.filter((k) => filters[k]).length;
  /** 附近事件：当前筛选条件下该品种的全部事件（不受表格 2000 条上限和「全部品种」混排的影响），按时间正序。 */
  const nearbyKey = detail ? `${detail.product_id}|${JSON.stringify(applied.current)}|${result?.total}` : '';
  useEffect(() => {
    if (!detail) { setNearbyRows([]); return; }
    const params: Filters = { limit: '20000' };
    Object.entries(applied.current).forEach(([k, v]) => { if (v) params[k] = v; });
    params.product = detail.product_id;
    const ctl = new AbortController();
    api.events(params, ctl.signal).then((r) => setNearbyRows([...r.rows].sort((a, b) => a.bar_start.localeCompare(b.bar_start)))).catch(() => {});
    return () => ctl.abort();
  }, [nearbyKey]); // eslint-disable-line react-hooks/exhaustive-deps

  if (STATIC_MODE) {
    return <section className="workspace ev-page"><span className="kicker">SALT03 · EVENT EXPLORER</span><h1>{t('SALT03 · 事件研究', 'SALT03 · Event Explorer')}</h1>
      <p className="ev-note">{t('事件详情需要从本地 salt-data 重建价格过程，仅在本地环境提供。', 'Event detail rebuilds price paths from local salt-data and is only available locally.')}</p></section>;
  }
  const contracts = [...new Set(rolls.flatMap((r) => [r.old_contract, r.new_contract]))];
  const tri = [['', t('全部', 'All')], ['yes', t('是', 'Yes')], ['no', t('否', 'No')]] as [string, string][];
  return (
    <section className="workspace ev-page">
      <header className="ev-head">
        <div><span className="kicker">SALT03 · EVENT EXPLORER</span><h1>{t('SALT03 · 事件研究', 'SALT03 · Event Explorer')}</h1>
          <p className="ev-sub">{t('SUM 状态 → 冻结计划 → 触发 → Label 起点 → 首次触障 / 垂直到期；数据来自各品种 research.json 与 outputs，价格过程按需经 SaltCore 重建。',
            'SUM state → frozen plan → trigger → label start → first touch / vertical expiry; tables come from each product\'s research.json and outputs, price paths are rebuilt from SaltCore on demand.')}</p></div>
      </header>
      {products && !products.length && !error && <p className="ev-note">{t('还没有 SALT03 产物：先运行品种 notebook 或 uv run python -m pipeline。', 'No SALT03 outputs yet: run a product notebook or uv run python -m pipeline first.')}</p>}

      <form className="ev-filters" onSubmit={submit} onReset={() => { setFilters(EMPTY); query(EMPTY); }}>
        <div className="ev-filter-main">
          <label>{t('品种', 'Product')}<select value={filters.product} onChange={(e) => apply({ product: e.target.value, roll_day: '', contract: '' })}><option value="">{t('全部', 'All')}</option>{products?.map((p) => <option key={p.product_id} value={p.product_id}>{`${p.product_id} ${t(p.name_cn, '')}`.trim()}</option>)}</select></label>
          <label>{t('交易日 从', 'From')}<input type="date" value={filters.date_from} onChange={set('date_from')} /></label>
          <label>{t('至', 'To')}<input type="date" value={filters.date_to} onChange={set('date_to')} /></label>
          <label>Label<select value={filters.label} onChange={(e) => apply({ label: e.target.value })}><option value="">{t('全部', 'All')}</option><option value="1">{t('+1 先触及 Upper / 到期收益 ≥ 0', '+1 upper / expiry return ≥ 0')}</option><option value="-1">{t('−1 先触及 Lower / 收益为负', '−1 lower / negative return')}</option><option value="na">{t('未确定', 'Undetermined')}</option></select></label>
          <button type="submit" disabled={busy}>{t('查询', 'Search')}</button>
          <button type="reset" className="ghost">{t('清空', 'Clear')}</button>
          <button type="button" className={`ghost ev-adv-toggle${advanced ? ' on' : ''}`} aria-expanded={advanced} onClick={() => setAdvanced((v) => !v)}>
            {`${t('高级', 'Advanced')}${activeAdvanced ? ` · ${activeAdvanced}` : ''} ${advanced ? '▴' : '▾'}`}</button>
        </div>
        {advanced && <div className="ev-advanced">
          <fieldset><legend>{t('定位', 'Locate')}</legend>
            <label>Event ID<input value={filters.event_id} onChange={set('event_id')} placeholder="CZCE.AP.2026…" /></label>
            <label>{t('合约', 'Contract')}<input value={filters.contract} onChange={set('contract')} placeholder={contracts.at(-1) ?? 'AP2701'} size={9} list="ev-contracts" />
              <datalist id="ev-contracts">{contracts.map((c) => <option key={c} value={c} />)}</datalist></label>
            <small>{t('输入后按回车或「查询」', 'Press Enter or Search')}</small>
          </fieldset>
          <fieldset><legend>{t('方向', 'Direction')}</legend>
            <Segmented label={t('方向', 'Direction')} value={filters.direction} onChange={(v) => apply({ direction: v })}
              options={[['', t('全部', 'All')], ['1', '▲ +1 U'], ['-1', '▼ −1 L']]} />
          </fieldset>
          <fieldset className="wide"><legend>{t('换月', 'Roll')}</legend>
            <label>{t('最近的换月', 'Nearest roll')}{filters.product
              ? <select value={filters.roll_day} onChange={(e) => apply({ roll_day: e.target.value })}><option value="">{t('全部', 'All')}</option>
                {[...rolls].reverse().map((r) => <option key={r.effective_trading_day} value={r.effective_trading_day}>{`${r.effective_trading_day}  ${r.old_contract}→${r.new_contract}  G ${r.roll_gap == null ? '—' : signed(r.roll_gap)}`}</option>)}</select>
              : <input type="date" value={filters.roll_day} onChange={set('roll_day')} title={t('先选品种可从换月台账里选', 'Pick a product to choose from its roll ledger')} />}</label>
            <label className="ev-range">{`${t('距最近换月', 'Days to nearest roll')} ${filters.roll_window ? `≤ ${filters.roll_window} ${t('个交易日', 'days')}` : t('不限', 'any')}`}
              <input type="range" min={0} max={WINDOW_MAX + 1} step={1} value={filters.roll_window === '' ? WINDOW_MAX + 1 : Number(filters.roll_window)}
                onChange={(e) => setFilters((f) => ({ ...f, roll_window: Number(e.target.value) > WINDOW_MAX ? '' : e.target.value }))}
                onPointerUp={() => query(filters)} onKeyUp={() => query(filters)} /></label>
            <div className="ev-field"><span>{t('SUM / 特征窗口跨换月', 'History spans a roll')}</span><Segmented label={t('历史跨换月', 'History roll')} value={filters.history_roll} onChange={(v) => apply({ history_roll: v })} options={tri} /></div>
            <div className="ev-field"><span>{t('Label 期间跨换月', 'Label spans a roll')}</span><Segmented label={t('Label 跨换月', 'Label roll')} value={filters.label_roll} onChange={(v) => apply({ label_roll: v })} options={tri} /></div>
          </fieldset>
        </div>}
      </form>
      {error && <div className="error-banner">{error}</div>}
      {result && <Summary result={result} />}
      {result && <EventTable rows={result.rows} total={result.total} active={detail?.event_id} onOpen={(row) => open(row.event_id, tf, true)} />}
      {detail && <Detail detail={detail} view={view} onView={setView} tf={tf} onTf={switchTf} domain={domain} onDomain={setDomain} onFocus={centerOn}
        nearby={nearbyRows} onOpen={(id) => open(id, tf, false)} busy={busy} onClose={() => { pending.current?.abort(); shown.current = undefined; setDetail(undefined); history.replaceState(null, '', '#salt03'); }} />}
    </section>
  );
}

function Segmented({ label, value, options, onChange }: { label: string; value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return <div className="ev-seg" role="group" aria-label={label}>
    {options.map(([v, text]) => <button key={v} type="button" aria-pressed={value === v} className={value === v ? 'on' : ''} onClick={() => onChange(v)}>{text}</button>)}
  </div>;
}

function Summary({ result }: { result: EventsResponse }) {
  const { t } = useLanguage();
  const s = result.summary, n = s.events || 0;
  const share = (k: string) => (n ? `${(((s.label?.[k] ?? 0) / n) * 100).toFixed(1)}%` : '');
  const chip = (title: string, value: string, note?: string) => <div className="ev-chip"><span>{title}</span><b>{value}</b>{note && <small>{note}</small>}</div>;
  return <div className="ev-summary">
    {chip('EVENTS', fmt(n, 0), `${t('方向', 'Direction')} +1 ${s.direction?.['+1'] ?? 0} · −1 ${s.direction?.['-1'] ?? 0}`)}
    {chip('LABEL +1', fmt(s.label?.['+1'] ?? 0, 0), share('+1'))}
    {chip('LABEL −1', fmt(s.label?.['-1'] ?? 0, 0), share('-1'))}
    {chip(t('未确定', 'UNDETERMINED'), fmt(s.label?.NA ?? 0, 0), t('未成熟 / 数据不足', 'immature / missing data'))}
    {chip(t('触障方式', 'TOUCH'), `${s.touch?.upper ?? 0} / ${s.touch?.lower ?? 0} / ${s.touch?.vertical ?? 0}`, t('Upper / Lower / 垂直到期', 'upper / lower / vertical'))}
    <div className="ev-chip years"><span>{t('按年', 'BY YEAR')}</span><b>{Object.entries(s.by_year ?? {}).map(([y, c]) => `${y} ${c}`).join('  ') || '—'}</b></div>
  </div>;
}

function EventTable({ rows, total, active, onOpen }: { rows: EventRow[]; total: number; active?: string; onOpen: (row: EventRow) => void }) {
  const { t } = useLanguage();
  return <div className="panel">
    <div className="trade-scroll ev-table"><table>
      <thead><tr><th>Event ID</th><th>{t('交易日', 'Trading day')}</th><th>{t('触发时间 · 逻辑点', 'Trigger · point')}</th><th>{t('合约', 'Contract')}</th><th>{t('方向', 'Direction')}</th>
        <th className="num">{t('冻结触发价', 'Frozen level')}</th><th className="num">H</th><th>Label</th><th>{t('Label 起点 → 结束', 'Label start → end')}</th><th>{t('换月', 'Roll')}</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.event_id} tabIndex={0} className={r.event_id === active ? 'active' : ''} onClick={() => onOpen(r)} onKeyDown={(e) => { if (e.key === 'Enter') onOpen(r); }}>
        <td>{r.event_id}</td><td>{r.trading_day}</td><td>{`${r.bar_start} · ${r.price_point}${r.gap_cross ? ' · gap' : ''}`}</td><td>{r.contract}</td>
        <td>{r.direction > 0 ? '▲ +1' : '▼ −1'}</td><td className="num">{fmt(r.trigger_level)}</td><td className="num">{fmt(r.event_h)}</td>
        <td>{r.y == null ? <span className="ev-pill na">{r.label_status ?? '—'}</span> : <span className="ev-pill">{`${signed(r.y)} ${touchText(r.touch, t)}`}</span>}</td>
        <td>{`${r.label_start_bar ?? '—'} → ${r.t1_actual_bar ?? '—'}`}</td>
        <td>{r.roll_status}{r.days_to_roll != null && Math.abs(r.days_to_roll) <= 5 ? ` · ${t('距换月', 'to roll')} ${signed(r.days_to_roll)}d` : ''}</td>
      </tr>)}</tbody>
    </table></div>
    <div className="source-line">{t(`显示 ${rows.length} / ${total} 条（按触发时间倒序）· 换月列：SUM = SUM Cycle 跨换月，FEAT = 特征窗口跨换月，LABEL = Label 期间 Forward Roll`,
      `Showing ${rows.length} / ${total} (latest first) · Roll: SUM = SUM cycle spans a roll, FEAT = feature window spans a roll, LABEL = forward roll during the label`)}</div>
  </div>;
}

/** 当前筛选结果里同品种的事件，按时间正序；点选或在列表上按 ↑↓ 切换。 */
function EventNav({ rows, active, onOpen }: { rows: EventRow[]; active: string; onOpen: (eventId: string) => void }) {
  const { t } = useLanguage();
  const list = useRef<HTMLDivElement>(null);
  const k = rows.findIndex((r) => r.event_id === active);
  useEffect(() => { list.current?.querySelector('.active')?.scrollIntoView({ block: 'nearest' }); }, [active, rows]);
  const move = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    const next = rows[Math.max(0, Math.min(rows.length - 1, Math.max(k, 0) + (e.key === 'ArrowDown' ? 1 : -1)))];
    if (next && next.event_id !== active) onOpen(next.event_id);
  };
  return <div className="ev-nav">
    <div className="ev-nav-head"><b>{t('附近事件', 'Nearby events')}</b><small>{`${k >= 0 ? `${k + 1} / ` : ''}${rows.length} · ↑↓`}</small></div>
    <div className="ev-nav-list" ref={list} tabIndex={0} role="listbox" aria-label={t('附近事件', 'Nearby events')} onKeyDown={move}>
      {rows.map((r) => <button key={r.event_id} type="button" role="option" aria-selected={r.event_id === active} className={r.event_id === active ? 'active' : ''} onClick={() => onOpen(r.event_id)}>
        <span>{r.bar_start}</span><b className={r.direction > 0 ? 'up' : 'down'}>{r.direction > 0 ? '▲' : '▼'}</b>
        <i>{r.y == null ? (r.label_status ?? '—') : `${signed(r.y)} ${r.touch === 'vertical' ? t('到期', 'exp') : r.touch === 'upper' ? 'U' : 'L'}`}</i>
      </button>)}
      {!rows.length && <p className="ev-note">{t('当前筛选结果里没有该品种的事件。', 'No events of this product in the current results.')}</p>}
    </div>
    <small className="ev-nav-foot">{t('来自当前筛选结果', 'From the current results')}</small>
  </div>;
}

const LEVEL_NOTE: Record<DetailLevel, [string, string]> = {
  rank: ['1 分钟：全部标记与文字；同一分钟内的标记按假设顺序（阳线 O→L→H→C，阴线 O→H→L→C）横向错位。',
    '1m: all markers and text; markers within one minute are offset by the assumed order (up O→L→H→C, down O→H→L→C).'],
  full: ['每 N 根 1 分钟合成一根（按交易日内的顺序，可跨 Session、不跨交易日，当日最后一根不满就保持不满）：标记画在所在 K 线中心，不再按分钟内顺序错位；线与文字全部保留。',
    'Every N one-minute bars form a candle (counted within the trading day: may cross sessions, never a day; the last candle of a day stays short): markers sit at the candle centre with no intraminute offset; all lines and text are kept.'],
  lines: ['每 N 根 1 分钟合成一根（可跨 Session、不跨交易日，当日最后一根不满就保持不满）。冻结边界只覆盖事件日少数几根 K 线，图内说明文字会互相遮挡：只保留线、①–④ 标记与右侧数值。',
    'Every N one-minute bars form a candle (may cross sessions, never a day; the last candle of a day stays short). Frozen bounds cover only a few candles of the event day and in-plot text would overlap: only lines, markers ①–④ and right-side values are kept.'],
  minimal: ['日线默认聚焦事件。上方四行按交易日对齐，可看到重合在同一根日 K 的阶段。切到 1 分钟可核对实际时点。点「全部窗口」可以向前查看日线背景。',
    'Daily starts focused on the event. The four rows align by trading day and show stages that share a candle. Switch to 1m for exact times, or choose Full window for context.'],
};

function eventWindow(detail: EventDetail): EventDomain {
  const cycle = detail.cycles.find(c => c.is_event_cycle);
  const indexes = [cycle?.start_i, detail.trigger.i, detail.label.start_i, detail.label.t1_i ?? detail.label.vertical_i]
    .filter((i): i is number => i != null);
  if (!indexes.length) return { lo: 0, hi: detail.bars.length };
  return { lo: Math.max(0, Math.min(...indexes) - 4), hi: Math.min(detail.bars.length, Math.max(...indexes) + 5) };
}

type DetailProps = {
  detail: EventDetail; view: string; onView: (v: string) => void; tf: string; onTf: (tf: string) => void;
  domain: EventDomain; onDomain: (d: EventDomain) => void; onFocus: (i: number | null | undefined) => void;
  nearby: EventRow[]; onOpen: (eventId: string) => void; busy: boolean; onClose: () => void;
};
function Detail({ detail, view, onView, tf, onTf, domain, onDomain, onFocus, nearby, onOpen, busy, onClose }: DetailProps) {
  const { t, language } = useLanguage();
  const { plan: pl, trigger: tr, label: lab } = detail;
  const cyc = detail.cycles.find((c) => c.is_event_cycle);
  const at = (i: number | null | undefined) => (i == null ? undefined : detail.bars[i]?.t);
  const reason = (r: string) => ({ init: t('首个 Cycle', 'first cycle'), internal_event: t('内部 Event 后 Reset', 'reset after internal event'), roll_unavailable: t('价格链断开后重开', 'restart after chain break'), open: t('运行中', 'running') } as Record<string, string>)[r] ?? r;
  const side = tr.direction > 0 ? 'A⁺' : 'A⁻', bound = tr.direction > 0 ? 'U' : 'L', diff = tr.observed - tr.level;
  const steps: [string, number | null | undefined, string][] = [
    [t('① 参考点', '① Reference point'), tr.anchor_i, `${tr.anchor_time} · ${side} ${fmt(tr.anchor)}\n${cyc ? `C${cyc.id} ${t('起点', 'start')} ${cyc.start_time} · P_base ${fmt(cyc.p_base_raw)} (${cyc.start_contract})\nQ_E ${pct(cyc.q_e)} → H ${fmt(cyc.h)}${detail.window.cycle_truncated ? `\n${t('起点早于窗口，已截断', 'starts before the window')}` : ''}` : '—'}`],
    [t('② 冻结计划', '② Frozen plan'), pl.asof_i, `${pl.plan_asof} ${t('收盘', 'close')} · ${pl.contract}\n${bound} ${fmt(tr.level)} = ${side} ${fmt(tr.anchor)} ${tr.direction > 0 ? '+' : '−'} H ${fmt(pl.h)}`],
    [t('③ 事件触发 · Label 起点', '③ Trigger · label start'), tr.i, `${tr.time} · ${tr.field} (rank ${tr.rank})\n${t('方向', 'Direction')} ${signed(tr.direction)} · ${t('触发价', 'trigger')} ${fmt(tr.observed)} (${t('较', 'vs')} ${bound} ${diff >= 0 ? '+' : '−'}${fmt(Math.abs(diff))})${tr.gap_cross ? ' · gap_cross' : ''}\n${t('入场', 'Entry')} ${fmt(lab.reference_price)} (${lab.rule}) · trgt ${pct(lab.trgt)}\nUpper ${fmt(lab.upper)} · Lower ${fmt(lab.lower)}`],
    [t('④ 首次触障 / 垂直到期', '④ First touch / vertical'), lab.t1_i ?? lab.vertical_i, lab.t1_i != null
      ? `${lab.t1_time} · ${lab.t1_point} (rank ${lab.t1_rank})\n${touchText(lab.touch, t)} → y = ${signed(lab.y)}\n${t('退出价', 'exit')} ${fmt(lab.t1_price)} · ${t('收益', 'return')} ${pct(lab.ret)} · ${t('Label 期间换月', 'rolls in label')} ${lab.rolls ?? 0}`
      : `${t('状态', 'Status')} ${lab.status}\n${t('未确定 y', 'y undetermined')}`],
  ];
  const contracts = [...new Set(detail.bars.map((b) => b.k))];
  const note = LEVEL_NOTE[levelOf(tf)];
  return <div className="panel ev-detail">
    <div className="ev-detail-head">
      <div><span className="kicker">EVENT DETAIL</span><h2>{`${detail.event_id}  ${t(detail.name_cn, '')}`.trim()}</h2>
        <p className="ev-sub">{`${tr.contract} · ${t('方向', 'direction')} ${signed(tr.direction)} · H ${fmt(tr.h)} · Label ${lab.y == null ? lab.status : `y = ${signed(lab.y)}`} · `}
          <span className={detail.checks.sum_replay_consistent ? 'ev-ok' : 'ev-warn'}>{detail.checks.sum_replay_consistent ? t('SUM 重放与冻结计划一致', 'SUM replay matches the frozen plan') : t('SUM 重放与冻结计划不一致', 'SUM replay differs from the frozen plan')}</span></p></div>
      <div className="ev-actions">
        <label>{t('价格视图', 'Price view')}<select value={view} onChange={(e) => onView(e.target.value)}>
          <option value="adj">{`${t('拼接', 'Stitched')} · ${detail.coordinate.anchor_contract}`}</option>
          {contracts.map((c) => <option key={c} value={c}>{`${t('原始', 'Raw')} · ${c}`}</option>)}</select></label>
        {detail.tf === '1d' && <button type="button" onClick={() => onDomain(eventWindow(detail))}>{t('聚焦事件','Focus event')}</button>}
        <button type="button" onClick={() => onDomain({ lo: 0, hi: detail.bars.length })}>{t('全部窗口', 'Full window')}</button>
        <button type="button" className="ghost" onClick={onClose}>{t('关闭', 'Close')}</button>
      </div>
    </div>
    <div className="ev-toolbar">
      <div className="ev-field"><span>{t('观察周期', 'Timeframe')}</span><Segmented label={t('观察周期', 'Timeframe')} value={tf} onChange={onTf}
        options={TIMEFRAMES.map((f) => [f.id, language === 'en' ? f.en : f.zh])} /></div>
      <p className="ev-tf-note">{busy ? t('加载中…', 'Loading…') : t(note[0], note[1])}</p>
    </div>
    <div className="ev-body">
      <EventNav rows={nearby} active={detail.event_id} onOpen={onOpen} />
      <div className="ev-main">
        <div className="ev-legend">
          <span><i className="up" />{t('K 线 阳', 'Up candle')}</span><span><i className="down" />{t('K 线 阴', 'Down candle')}</span>
          <span><i className="plan dash" />{t('U / L 冻结边界', 'U / L frozen bounds')}</span><span><i className="plan dot" />{t('① → ② 参考点价 A⁺ / A⁻', '① → ② reference price A⁺ / A⁻')}</span>
          <span><i className="label" />Upper / Lower</span><span><i className="label dash" />{t('垂直障碍', 'Vertical barrier')}</span>
          {detail.close15.length > 0 && <span><i className="close15" />{t('15 分钟收盘连线', '15m close line')}</span>}
          <span><i className="roll dash" />{t('换月参考点 r⁻', 'Roll reference r⁻')}</span><span><i className="spos" />S⁺</span><span><i className="sneg" />S⁻</span><span><i className="muted dash" />±H</span>
        </div>
        <EventChart detail={detail} view={view} domain={domain} onDomain={onDomain} />
        <ol className="ev-steps">{steps.map(([title, i, text]) => <li key={title} tabIndex={0} onClick={() => onFocus(i)} onKeyDown={(e) => { if (e.key === 'Enter') onFocus(i); }}><b>{title}</b><span>{text}</span></li>)}</ol>
        <p className="source-line">{view === 'adj'
          ? t(`价格坐标：${detail.coordinate.anchor_contract} 合约价格。事件前按 Backward Alignment、事件后按 Forward Alignment，换月价差不计为涨跌。入场与退出价按 tick：盘中穿线取越线方向上第一个 tick，开盘跳过取开盘价。拖拽平移 · 滚轮缩放 · 双击复位 · 点击上方步骤定位。`,
            `Price coordinate: ${detail.coordinate.anchor_contract}. Backward alignment before the event, forward alignment after it; roll gaps are not counted as returns. Entry and exit prices sit on ticks: an intraminute cross takes the first tick beyond the line, a gap takes the open. Drag to pan · scroll to zoom · double-click to reset · click a step above to focus.`)
          : t(`原始价格：只画 ${view} 自身的 K 线，不与其他合约连成曲线；冻结边界与障碍只在拼接视图显示。`, `Raw prices: only ${view}'s own candles are drawn and never joined to another contract; bounds and barriers appear in the stitched view.`)}</p>
      </div>
    </div>
    <div className="ev-grid">
      <div><h3>SUM Cycle</h3><div className="trade-scroll ev-small"><table>
        <thead><tr><th>Cycle</th><th>{t('起点', 'Start')}</th><th>{t('起因', 'Reason')}</th><th>{t('结束', 'End')}</th><th className="num">H</th><th className="num">Q_E</th><th>{t('Q 交付日', 'Q as of')}</th></tr></thead>
        <tbody>{detail.cycles.map((c) => <tr key={c.id}><td>{`C${c.id}${c.is_event_cycle ? ' ★' : ''}`}</td><td>{c.start_time}</td><td>{reason(c.start_reason)}</td>
          <td>{c.end_time ? `${c.end_time} ${c.end_direction ? signed(c.end_direction) : reason(c.end_reason)}` : reason('open')}</td><td className="num">{fmt(c.h)}</td><td className="num">{pct(c.q_e)}</td><td>{c.q_asof_day}</td></tr>)}</tbody>
      </table></div></div>
      <div><h3>Roll Ledger</h3><div className="trade-scroll ev-small"><table>
        <thead><tr><th>{t('生效日', 'Effective')}</th><th>{t('旧 → 新', 'Old → new')}</th><th>r⁻</th><th className="num">P^X</th><th className="num">P^Y</th><th className="num">G_r</th><th>{t('状态', 'Status')}</th></tr></thead>
        <tbody>{detail.rolls.map((r) => <tr key={`${r.effective_day}${r.new}`}><td>{r.effective_day}</td><td>{`${r.old} → ${r.new}`}</td><td>{r.ref_bar ?? '—'}</td>
          <td className="num">{fmt(r.ref_old)}</td><td className="num">{fmt(r.ref_new)}</td><td className="num">{r.gap == null ? '—' : `${r.gap >= 0 ? '+' : '−'}${fmt(Math.abs(r.gap))}`}</td>
          <td>{r.status}{r.deferred_days ? ` · ${t('顺延', 'deferred')} ${r.deferred_days}d` : ''}</td></tr>)}</tbody>
      </table></div></div>
    </div>
    {at(lab.t1_i) == null && lab.status !== 'ok' && <p className="ev-note">{t('该事件的 Label 尚未确定（未成熟或数据不足），不赋值。', 'This label is undetermined (immature or missing data) and is left unassigned.')}</p>}
  </div>;
}
