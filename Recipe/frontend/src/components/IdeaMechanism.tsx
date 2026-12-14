import { useEffect, useMemo, useState } from 'react';
import katex from 'katex';
import { api } from '../api';
import { useLanguage } from '../i18n';
import type { FactorCard, PracticedStrategy, Replay, Strategy } from '../types';
import { SearchChoice, Segmented } from './ResearchControls';
import { SignalFormula, signalDescription } from './ResearchRules';
import { minuteTime } from './FactorIntro';
import { COLORS, formatValue, linePath } from './PerformanceChart';
import './idea-mechanism.css';

export function summarySentence(value: string) {
  return value.split(/\n|。|(?<=[a-z])\.\s/)[0].trim().replace(/[;；].*$/, '');
}

function RegistryFormula({ card }: { card: FactorCard }) {
  const { t } = useLanguage();
  const source = (card.mathematical_construction ?? '').split(/###|建议补充|明确区分/)[0];
  const formulas = [...source.matchAll(/\$([^$]+)\$/g)].map((match) => match[1]).filter((s) => /[=\\]/.test(s)).slice(0, 3);
  return <>
    {formulas.length ? formulas.map((formula, i) => <div className="registry-formula" key={i} dangerouslySetInnerHTML={{ __html: katex.renderToString(formula, { output: 'mathml', displayMode: true, throwOnError: false, trust: false, strict: 'ignore' }) }}/>) : <><div className="registry-formula" dangerouslySetInnerHTML={{ __html: katex.renderToString('X_t = f(\\mathcal{F}_t)', { output: 'mathml', displayMode: true }) }}/><p className="subtle">{t('该卡片尚未登记完整公式；f 表示待定义的经济映射。', 'This card has no complete registered formula; f denotes its pending economic mapping.')}</p></>}
    <p>{t('构造来源：NaCl 卡片定义。窗口与执行参数以未来注册版本为准。', 'Construction source: the NaCl card definition. Windows and execution parameters require a registered implementation.')}</p>
  </>;
}

/** Actual OHLC and saved fill markers; never interpolate an intrabar price path. */
export function EntryReplay({ replay, progress }: { replay: Replay; progress: number }) {
  const { t } = useLanguage();
  const trade = replay.trade;
  if (!trade) return <p>{t('暂无已保存开仓样本', 'No saved entry example')}</p>;
  const entry = String(trade.entry_time ?? trade.execution_time);
  const signal = String(trade.entry_signal_time ?? replay.ranking?.signal_time ?? trade.signal_date);
  const all = replay.bars.filter((b) => [b.open, b.high, b.low, b.close].every((v) => v != null && Number.isFinite(v)));
  const entryIndex = all.findIndex((b) => minuteTime(b.ts) >= minuteTime(entry));
  const bars = all.slice(Math.max(0, entryIndex - 26), Math.max(0, entryIndex) + 14);
  if (!bars.length) return <p>{t('此样本缺少对应行情', 'Source bars are unavailable for this example')}</p>;
  const fill = Number(trade.entry_price ?? trade.price);
  const min = Math.min(fill, ...bars.map((b) => Number(b.low))), max = Math.max(fill, ...bars.map((b) => Number(b.high))), span = max - min || 1;
  const x = (i: number) => 28 + i / Math.max(1, bars.length - 1) * 488;
  const y = (v: number) => 207 - (v - min) / span * 144;
  const visible = Math.max(1, Math.ceil(progress * bars.length));
  const locate = (time: string) => bars.findIndex((b) => minuteTime(b.ts) >= minuteTime(time));
  const at = locate(entry), known = locate(signal);
  return <><div className="replay-caption"><b>{String(trade.contract)} · {String(trade.side)}</b><span>{minuteTime(bars[Math.min(visible - 1, bars.length - 1)].ts)}</span></div>
    <svg viewBox="0 0 560 258" role="img" aria-label={t('真实开仓蜡烛图，标记信号与实际成交', 'Actual entry candles with signal and saved fill markers')}>
      {[.25, .5, .75].map((v) => <line key={v} x1="20" x2="540" y1={50 + v * 164} y2={50 + v * 164} stroke="#213630"/>)}
      {bars.slice(0, visible).map((bar, i) => { const rising = Number(bar.close) >= Number(bar.open), color = rising ? '#8ed9b5' : '#d78d9c'; return <g key={bar.ts}><line x1={x(i)} x2={x(i)} y1={y(Number(bar.high))} y2={y(Number(bar.low))} stroke={color}/><rect x={x(i) - Math.min(4, 165 / bars.length)} y={Math.min(y(Number(bar.open)), y(Number(bar.close)))} width={Math.min(8, 330 / bars.length)} height={Math.max(1.5, Math.abs(y(Number(bar.open)) - y(Number(bar.close))))} fill={color}/></g>; })}
      {known >= 0 && known < visible && <g className="signal-marker"><line x1={x(known)} x2={x(known)} y1="42" y2="221" stroke="#c4d7a0" strokeDasharray="3 5"/><text x={Math.max(52, Math.min(475, x(known)))} y="29" textAnchor="middle">{t('信号已知', 'SIGNAL KNOWN')}</text></g>}
      {at >= 0 && at < visible && <g className="fill-marker"><line x1={x(at)} x2="540" y1={y(fill)} y2={y(fill)} stroke="#69e6d2" strokeDasharray="4 3"/><circle cx={x(at)} cy={y(fill)} r="6" fill="#07191b" stroke="#69e6d2" strokeWidth="2"/><text x="535" y={y(fill) - 10} textAnchor="end">{t('开仓', 'ENTRY')} {formatValue(fill, false, 2)}</text></g>}
      <text x="24" y="247">{minuteTime(bars[0].ts)}</text><text x="535" y="247" textAnchor="end">{minuteTime(bars.at(-1)!.ts)}</text>
    </svg><div className="entry-timeline"><span>{t('信号', 'Signal')} <b>{minuteTime(signal)}</b>{trade.entry_signal != null && <b>X = {formatValue(Number(trade.entry_signal), false, 3)}</b>}</span><span>{t('成交', 'Fill')} <b>{minuteTime(entry)}</b></span></div></>;
}

/** Rank trajectories are saved cross-sections, not normalized price curves. */
export function RankingReplay({ replay, progress }: { replay: Replay; progress: number }) {
  const { t } = useLanguage();
  const history = replay.ranking_history ?? [];
  if (!history.length) return <p>{t('此快照尚无截面排名轨迹，请更新公开快照。', 'This snapshot has no rank history; refresh the exported snapshot.')}</p>;
  const dates = [...new Set(history.map((r) => String(r.trading_date)))].sort();
  const products = [...new Set(history.map((r) => String(r.product_id)))];
  const index = Math.min(dates.length - 1, Math.floor(progress * dates.length));
  const date = dates[index];
  const current = history.filter((r) => r.trading_date === date && r.rank != null).sort((a, b) => Number(a.rank) - Number(b.rank));
  const x = (i: number) => 32 + i / Math.max(1, dates.length - 1) * 335;
  const y = (rank: number) => 38 + (rank - 1) / Math.max(1, products.length - 1) * 170;
  return <><div className="replay-caption"><b>{t('横截面排名 · 1 为最强', 'Cross-sectional rank · 1 is strongest')}</b><span>{date}</span></div>
    <svg viewBox="0 0 560 255" role="img" aria-label={t('真实商品排名随交易日演变', 'Saved commodity ranks over trading dates')}>
      {[1, products.length].map((rank) => <g key={rank}><line x1="28" x2="375" y1={y(rank)} y2={y(rank)} stroke="#314637"/><text x="12" y={y(rank) + 4}>{rank}</text></g>)}
      {products.map((product, i) => { const rows = dates.slice(0, index + 1).map((d) => history.find((r) => r.product_id === product && r.trading_date === d)); return <path key={product} d={linePath(rows.map((r, j) => ({ x: x(j), y: r?.rank == null ? null : y(Number(r.rank)) })))} stroke={COLORS[i % COLORS.length]} fill="none" strokeWidth={product === replay.trade?.product_id ? 3 : 1.4} opacity={product === replay.trade?.product_id ? 1 : .65}/>; })}
      {current.map((r) => <g key={String(r.product_id)}><circle cx="392" cy={y(Number(r.rank))} r="3" fill={COLORS[products.indexOf(String(r.product_id)) % COLORS.length]}/><text x="403" y={y(Number(r.rank)) + 4}>{String(r.product_id)} {Number(r.target_weight) > 0 ? '+' : Number(r.target_weight) < 0 ? '−' : ''}</text></g>)}
      <text x="30" y="242">{dates[0]}</text><text x="370" y="242" textAnchor="end">{dates.at(-1)}</text>
    </svg><p className="entry-timeline">{t('收盘排序 → 持仓筛选 → 下一交易日日盘开仓', 'Close-time ranking → position selection → next trading-date day-open entry')}</p><p>{String(replay.trade?.product_id ?? '')} · {String(replay.trade?.side ?? '')} · {minuteTime(replay.trade?.execution_time)}{replay.ranking?.g != null && <> · g = {Number(replay.ranking.g).toFixed(2)}</>}</p></>;
}

/** Unregistered cards show an abstract causal sketch, never a fabricated trade. */
export function MechanismSketch({ card, progress }: { card: FactorCard; progress: number }) {
  const { t } = useLanguage();
  const rank = card.structure.scope === 'cross_section';
  const conditional = card.structure.type === 'conditional';
  const reversal = card.family === 'REV' || card.factor_id.startsWith('FRV') || card.factor_id.startsWith('FRL');
  const n = Math.max(2, Math.ceil(progress * 33));
  return <><svg viewBox="0 0 560 258" role="img" aria-label={t('机制示意，无真实成交', 'Conceptual mechanism, no saved trade')}>
    <line x1="30" x2="528" y1="130" y2="130" stroke="#40533a" strokeDasharray="4 5"/>
    {Array.from({ length: rank ? 4 : conditional ? 2 : 1 }, (_, i) => {
      const points = Array.from({ length: n }, (_, k) => ({ x: 32 + k * 15, y: rank ? 128 + (i - 1.5) * k * 1.3 + Math.sin(k * .4 + i) * 13 : conditional ? 122 + Math.sin(k * .26 + i) * (i ? 25 : 60) : reversal ? 130 - 60 * Math.sin(k / 32 * Math.PI) : 180 - k * 3 + Math.sin(k * .7) * 9 }));
      return <path key={i} d={linePath(points)} stroke={COLORS[i]} fill="none" strokeWidth="2"/>;
    })}
    <text x="30" y="30">{card.structure.data.join(' · ')}</text><text x="30" y="243">{t('已知观测', 'KNOWN OBSERVATIONS')}</text><text x="530" y="243" textAnchor="end">{rank ? t('相对排序', 'RELATIVE RANK') : conditional ? t('状态 / 条件', 'STATE / CONDITION') : t('经济表达', 'ECONOMIC EXPRESSION')}</text>
  </svg><p>{t('概念示意 · 非真实行情、非回测；曲线仅说明输入与表达的关系。', 'Conceptual illustration, not market data or a backtest. Curves show the relationship between inputs and the expression.')}</p></>;
}

export function IdeaMechanism({ card, strategies }: { card: FactorCard; strategies: PracticedStrategy[] }) {
  const { t } = useLanguage();
  const [selected, setSelected] = useState(strategies[0]?.strategy_id ?? '');
  const [data, setData] = useState<{ strategy: Strategy; replay: Replay }>();
  const [error, setError] = useState('');
  const [progress, setProgress] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 0);
  const [playing, setPlaying] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController(); setData(undefined); setError(''); setPlaying(!window.matchMedia('(prefers-reduced-motion: reduce)').matches); setProgress(window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 0);
    Promise.all([api.results(selected, controller.signal), api.replay(selected, controller.signal)]).then(([result, replay]) => { if (!controller.signal.aborted) setData({ strategy: result.strategy, replay }); }).catch((e) => { if (!controller.signal.aborted) setError(String(e)); });
    return () => controller.abort();
  }, [selected]);
  useEffect(() => {
    if (!playing || (selected && !data)) return;
    const timer = window.setInterval(() => setProgress((p) => Math.min(1, p + .025)), 160);
    return () => window.clearInterval(timer);
  }, [playing, selected, data]);
  useEffect(() => { if (progress >= 1) setPlaying(false); }, [progress]);
  const description = useMemo(() => data ? signalDescription(data.strategy) : null, [data]);
  const options = strategies.map(run => ({ value: run.strategy_id, label: t(run.name), search: run.name }));
  const configuration = { label: t('演示配置', 'Example configuration'), value: selected, options, onChange: setSelected };
  return <div className="idea-mechanism"><div className="mechanism-toolbar"><span className="kicker">{t('信号构造与演示', 'SIGNAL & MECHANISM')}</span>
    {options.length > 4 ? <SearchChoice {...configuration}/> : options.length > 1 && <Segmented {...configuration}/>}</div>
    <div className="intro-columns"><article className="model-primer"><span className="kicker">{data ? t('已完成回测的信号定义', 'SAVED RUN / SIGNAL') : 'NaCl / ECONOMIC EXPRESSION'}</span>{data ? <><SignalFormula strategy={data.strategy}/><p>{description && t(...description)}</p><p className="subtle">{t('数值取自该次回测保存的配置；不同注册变体可能采用不同尺度。', 'Parameters come from this saved run. Registered variants may use different scales.')}</p></> : <RegistryFormula card={card}/>}<div className="mechanism-inputs"><small>{t('输入', 'INPUT')}</small><b>{card.structure.data.join(' · ')}</b><small>{t('结构', 'STRUCTURE')}</small><b>{card.tags.join(' · ')}</b></div></article>
      <article className="ledger-replay"><header><span className="kicker">{selected ? t('真实开仓样本', 'SAVED ENTRY EXAMPLE') : t('机制示意', 'CONCEPTUAL MECHANISM')}</span><button className="quiet-button" aria-label={playing ? t('暂停演示', 'Pause example') : t('播放演示', 'Play example')} onClick={() => { if (progress >= 1) setProgress(0); setPlaying(!playing); }}>{playing ? 'Ⅱ' : '▷'}</button></header>
        {error ? <p className="error-banner">{error}</p> : selected && !data ? <p>{t('读取已保存的信号与开仓记录…', 'Loading saved signals and entries…')}</p> : data ? data.strategy.unit === 'return' ? <RankingReplay replay={data.replay} progress={progress}/> : <EntryReplay replay={data.replay} progress={progress}/> : <MechanismSketch card={card} progress={progress}/>}
        <input aria-label={t('演示进度', 'Example progress')} type="range" min="0" max="1" step=".01" value={progress} onChange={(e) => { setProgress(Number(e.target.value)); setPlaying(false); }}/>
        {data && <p className="subtle">{t('只回放已保存记录；不重算信号，也不推断 bar 内价格路径。', 'Replays saved records only; signals and intrabar paths are not reconstructed.')}{data.replay.sampled && t(' 长序列已抽样。', ' Long sequences are sampled.')}</p>}
      </article></div>
  </div>;
}
