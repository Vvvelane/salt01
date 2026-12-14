import { useEffect, useMemo, useRef, useState } from 'react';
import { Segmented } from '../components/ResearchControls';
import { api } from '../api';
import { useLanguage } from '../i18n';
import type { Product } from '../types';
import { clamp, EMPTY_RULES, indexAt, minuteProfile, priceText, tickAt,
  type BarWindow, type Frequency, type Mark, type Profile, type Rules, type Tool } from './model';
import { ChartEventPanel, chartStages, type EventStage, type useChartEvents } from './ChartEvents';
import { readSaved, save } from './products';
import { eventBarIndex } from './chart-coordinates';
import { TapeChart } from './TapeChart';
import { useBarWindow } from './useBarWindow';

type ViewProps = {
  product: Product; contract?: string; freq: Frequency; anchor?: string; searching: boolean;
  navigate: (freq: Frequency, anchor?: string) => void;
  events: ReturnType<typeof useChartEvents>; toggleEvents: () => void;
};
type SessionProps = ViewProps & {
  tape: BarWindow; load: ReturnType<typeof useBarWindow>['load']; rules: Rules;
};
const tools = [
  ['pointer','选择 / 移动','Select / move','A'], ['pen','画笔','Pen','B'], ['line','直线','Line','L'],
  ['area','矩形','Rectangle','R'], ['profile','区间分布','Volume profile','V'], ['erase','橡皮','Eraser','E'],
] as const;

export function SeriesView(props:ViewProps) {
  const {product,contract,freq,anchor,navigate}=props;
  const {t}=useLanguage();
  const {tape,busy,error,load,retry}=useBarWindow(product.id,contract,freq,anchor);
  const [rules,setRules]=useState<Rules>(),[rulesError,setRulesError]=useState(''),[attempt,setAttempt]=useState(0);
  const [inputDate, setDate] = useState<string>();
  const anchorBar = anchor && anchor.length>10 && tape ? tape.rows[indexAt(tape.rows, anchor)] : undefined;
  const anchorDay = anchorBar?.trading_day ?? anchor?.slice(0,10);
  const date = inputDate ?? anchorDay ?? '';
  const focused = props.events.focusedStage;
  function changeFrequency(next: Frequency) {
    const destination = focused
      ? next === 'daily' ? focused.day : focused.time.replace(' ', 'T')
      : anchorDay;
    navigate(next, destination);
  }
  useEffect(()=>{
    const c=new AbortController();
    setRulesError('');
    api.marketRules(product.id,c.signal).then(r=>{if(!c.signal.aborted)setRules(r);}).catch(e=>{if(!c.signal.aborted)setRulesError(e.message);});
    return ()=>c.abort();
  },[product.id,attempt]);
  const available=contract?product.contract_freqs:product.main_freqs;
  const dateRange=tape?.first && tape.last ? tape.first.slice(0,10)+' – '+tape.last.slice(0,10) : '';
  return <div className="series-view">
    <div className="series-selector">
      <Segmented label={t('K 线周期', 'Bar interval')} value={freq} options={[
        { value: 'daily', label: t('日 K', 'Daily'), disabled: available && !available.includes('daily') },
        { value: '1min', label: t('1 分钟', '1 min'), disabled: available && !available.includes('1min') },
      ]} onChange={value => { if (value !== freq) changeFrequency(value); }}/>
      <form className="date-jump" onSubmit={e=>{e.preventDefault();if(date){props.events.focusStage(undefined);navigate(freq,date);}}}>
        <label><span>{t('定位交易日','Go to trading day')}</span><input aria-label={t('定位日期','Go to date')} type="date" value={date}
          min={tape?.first?.slice(0,10)} max={tape?.last?.slice(0,10)} onChange={e=>setDate(e.target.value)}/></label>
        <button disabled={!date}>{t('定位','Go')}</button></form>
      {tape && <button onClick={()=>{props.events.focusStage(undefined);navigate(freq);}}>{t('最新','Latest')}</button>}
      <span className="data-coverage" title={dateRange}>{busy?t('读取中…','Loading…'):t('本地历史行情','Local history')} {tape?.last?.slice(0,10)}</span>
    </div>
    {error && <div className="market-error" role="alert">{error} <button onClick={retry}>{t('重试','Retry')}</button></div>}
    {rulesError && <div className="market-error" role="alert">{t('合约规则读取失败','Contract rules unavailable')} <button onClick={()=>setAttempt(v=>v+1)}>{t('重试','Retry')}</button></div>}
    {tape?.rows.length ? <ChartSession {...props} tape={tape} load={load} rules={rules??EMPTY_RULES}/> :
      !error && <div className="market-message">{busy||!tape?t('正在读取 K 线…','Loading bars…'):t('这个区间没有行情','No bars in this interval')}</div>}
  </div>;
}

function useProfile(tape:BarWindow, rules:Rules, selection:Mark|undefined) {
  const range=selection?[selection.a.ts,selection.b.ts].sort():undefined;
  const start=range?.[0];
  const end=range?.[1];
  const product=tape.product.id,contract=tape.contract??undefined;
  const key=start&&end&&start<=end?[product,contract,tape.freq,start,end].join('/'):'';
  const tick=useMemo(()=>{
    const specs=contract?[rules.contracts[contract]]:Object.values(rules.contracts);
    const ticks=specs.map(s=>s?.tick).concat(rules.tick.filter(([,d])=>end&&d<=end.slice(0,10)).map(([v])=>v))
      .filter((v):v is number=>v!=null&&v>0);
    return ticks.length?Math.min(...ticks):null;
  },[rules,contract,end]);
  const local=useMemo(()=>{
    if(!key||!tick||!start||!end||tape.freq!=='1min'||start<tape.rows[0].ts||end>tape.rows.at(-1)!.ts)return;
    const after=indexAt(tape.rows,end);
    return minuteProfile(tape.rows.slice(indexAt(tape.rows,start),after+(tape.rows[after]?.ts===end?1:0)),tick);
  },[key,tick,tape.rows,tape.freq,start,end]);
  const [remote,setRemote]=useState<{key:string;value?:Profile;error?:string}>();
  const [attempt,setAttempt]=useState(0);
  useEffect(()=>{
    if(!key||local||!start||!end)return;
    const c=new AbortController();
    api.volumeProfile({product,freq:tape.freq,start,end,...(contract?{contract}:{})},c.signal)
      .then(value=>{if(!c.signal.aborted)setRemote({key,value});})
      .catch(e=>{if(!c.signal.aborted)setRemote({key,error:e.message});});
    return ()=>c.abort();
  },[key,Boolean(local),product,contract,tape.freq,start,end,attempt]);
  const result=remote?.key===key?remote:undefined;
  return {active:!!key,profile:local??result?.value,error:local?undefined:result?.error,
    retry:()=>{setRemote(undefined);setAttempt(n=>n+1);}};
}


function ChartSession({product, contract, freq, anchor, navigate, searching, tape, load, rules, events, toggleEvents}: SessionProps) {
  const {t} = useLanguage();
  const first = tape.base, last = first + tape.rows.length - 1;
  const initialSpan = freq === 'daily' ? 120 : 200;
  const [target] = useState(() => {
    if (!anchor) return { index: last };
    const row = anchor.length === 10 ? tape.rows.findIndex(b => (b.trading_day ?? b.ts.slice(0,10)) === anchor) : indexAt(tape.rows, anchor);
    return row < 0 || row >= tape.rows.length ? { index: last, missing: true } : { index: first + row, ts: tape.rows[row].ts };
  });
  const [tail, setTail] = useState(() => anchor ? Math.min(last, target.index + Math.floor(initialSpan / 2)) : last);
  const [span, setSpan] = useState(initialSpan);
  const [tool, setTool] = useState<Tool>('pointer');
  const [drawingPanel, setDrawingPanel] = useState(false);
  const drawingKey = ['drawings', product.id, contract ?? 'main', freq].join('.');
  const [marks, setMarks] = useState<Mark[]>(() => {
    const stored = readSaved<Mark[]>(drawingKey, []);
    return Array.isArray(stored) ? stored.filter(m => m?.id && m.a?.ts && m.b?.ts && ['pen','line','area','profile'].includes(m.kind)) : [];
  });
  const undoStack = useRef<Mark[][]>([]);
  const start = Math.max(first, clamp(tail, Math.min(last, first + span - 1), last) - span + 1);
  const end = Math.min(last, start + span - 1);
  const bar = tape.rows[end - first], prev = tape.rows[end - first - 1];
  const vp = useProfile(tape, rules, marks.find(m => m.kind === 'profile'));
  const stages = useMemo(() => chartStages(events.detail, events.selected), [events.detail, events.selected]);
  const reviewed = useRef<string | undefined>(events.detail?.event_id);
  const chartCenter = useRef<(stage?: EventStage) => void>(() => {});
  chartCenter.current = stage => {
    const positions = (stage ? [stage] : stages).map(p => eventBarIndex(tape.rows, freq, p.day, p.time)).filter(i => i >= 0);
    if (!positions.length) return;
    const min = first + Math.min(...positions), max = first + Math.max(...positions);
    const width = max - min + 1;
    const nextSpan = stage ? span : Math.max(freq === 'daily' ? 34 : 150, width + Math.max(12, Math.ceil(width * .2)));
    setSpan(nextSpan);
    setTail(Math.round((min + max + nextSpan - 1) / 2));
  };
  useEffect(() => {
    if (events.detail && events.detail.event_id !== reviewed.current) chartCenter.current();
    reviewed.current = events.detail?.event_id;
  }, [events.detail]);
  function locate(stage: EventStage) {
    events.focusStage(stage);
    if (eventBarIndex(tape.rows, freq, stage.day, stage.time) < 0) {
      navigate(freq, freq === 'daily' ? stage.day : stage.time.replace(' ', 'T'));
    } else {
      chartCenter.current(stage);
    }
  }
  const panRevision = useRef(0);
  function pan(requested: number) {
    const revision = ++panRevision.current;
    setTail(requested);
    const edge = requested - span < first + 32 && tape.has_before ? 'before' : requested > last - 32 && tape.has_after ? 'after' : undefined;
    if (edge) void load(edge).then(page => {
      if (revision !== panRevision.current || !page) return;
      setTail(clamp(requested, Math.min(page.base + page.rows.length - 1, page.base + span - 1), page.base + page.rows.length - 1));
    });
  }
  function zoom(factor: number, anchorX: number) {
    const next = clamp(Math.round(span * factor), 12, Math.max(12, freq === 'daily' ? tape.row_count : 1200));
    setTail(Math.round(start + anchorX * (end - start) + (1 - anchorX) * (next - 1)));
    setSpan(next);
    if (next > span && end - next < first + 32 && tape.has_before) void load('before');
  }
  function changeMarks(next: Mark[]) {
    undoStack.current = [...undoStack.current.slice(-15), marks];
    setMarks(next);
    save(drawingKey, next);
  }
  function undo() {
    const previous = undoStack.current.pop();
    if (previous) { setMarks(previous); save(drawingKey, previous); }
  }
  function chooseTool(next: Tool) { setTool(next); setDrawingPanel(true); }
  function closeTools() { setDrawingPanel(false); setTool('pointer'); }
  const keyAction = useRef<(event: KeyboardEvent) => void>(() => {});
  keyAction.current = event => {
    if (searching || event.defaultPrevented || event.isComposing || event.keyCode === 229 || event.altKey) return;
    if (event.target instanceof Element && event.target.closest('input,select,textarea,dialog,[contenteditable=true]')) return;
    if (event.metaKey || event.ctrlKey) {
      if (event.key.toLowerCase() === 'z' && !event.shiftKey) { event.preventDefault(); undo(); }
      return;
    }
    const match = tools.find(item => event.key.toUpperCase() === item[3]);
    if (match) { event.preventDefault(); chooseTool(match[0]); }
    else if (event.key === 'Escape') closeTools();
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      if (event.target instanceof Element && event.target.closest('button,a')) return;
      event.preventDefault();
      pan(end + (event.key === 'ArrowLeft' ? -1 : 1) * Math.max(1, Math.floor(span / 3)));
    }
  };
  useEffect(() => {
    const handle = (e: KeyboardEvent) => keyAction.current(e);
    window.addEventListener('keydown', handle);
    return () => window.removeEventListener('keydown', handle);
  }, []);
  const delta = bar.close != null && prev?.close != null && prev.close !== 0 ? (bar.close / prev.close - 1) * 100 : null;
  const deltaClass = delta == null || delta === 0 ? '' : delta > 0 ? 'price-up' : 'price-down';
  if (target.missing) return <div className="market-message">{t('所选交易日没有这个周期的行情。可另选日期或查看最新行情。','No bars at this interval for the selected trading day. Choose another date or the latest bars.')}</div>;
  return <section className="series-session">
    <div className="plot-toolbar">
      <div className="bar-quote"><strong className={deltaClass}>{priceText(bar.close)}</strong>
        {delta != null && <small className={deltaClass} title={t('较上一根收盘','Change from previous bar')}>{delta > 0 ? '+' : ''}{delta.toFixed(2)}%</small>}
      </div>
      <button className="event-mode-toggle" aria-pressed={events.enabled} onClick={toggleEvents}>{t('SALT03 事件','SALT03 events')}</button>
      <div className="zoom-tools">
        <button aria-expanded={drawingPanel} aria-controls={drawingPanel ? 'drawing-panel' : undefined} className="drawing-toggle"
          onClick={() => drawingPanel ? closeTools() : setDrawingPanel(true)}>{t('画图','Draw')} ▾</button>
        <button aria-label={t('缩小','Zoom out')} onClick={()=>zoom(1.4,.65)}>−</button>
        <button aria-label={t('放大','Zoom in')} onClick={()=>zoom(.72,.65)}>＋</button>
      </div>
    </div>
    <TapeChart tape={tape} start={start} end={end} span={span} tool={tool} marks={marks} profile={vp.profile}
      stages={stages} events={events.markers} selected={events.selected?.event_id} selectEvent={events.select}
      focusedStage={events.focusedStage?.kind} anchorTs={target.ts} tick={tickAt(rules, bar)}
      pan={pan} zoom={zoom} changeMarks={changeMarks}
      drill={b => { if (product[contract ? 'contract_freqs' : 'main_freqs']?.includes('1min') !== false) {events.focusStage(undefined);navigate('1min', b.trading_day ?? b.ts.slice(0,10));} }}>
      {drawingPanel && <section id="drawing-panel" className="drawing-panel" aria-label={t('画图工具','Drawing tools')}>
        <header><strong>{t('画图工具','Drawing tools')}</strong><button onClick={closeTools} aria-label={t('关闭画图工具','Close drawing tools')}>×</button></header>
        <div className="drawing-tools" role="group" aria-label={t('选择工具','Select a tool')}>
          {tools.map(([id,zh,en,key]) => <button key={id} aria-pressed={tool===id} onClick={()=>chooseTool(id)}>{t(zh,en)}<kbd>{key}</kbd></button>)}
        </div>
        <footer><button onClick={undo} disabled={!undoStack.current.length} title="⌘Z">{t('撤销','Undo')}</button>
          <button onClick={() => changeMarks([])} disabled={!marks.length}>{t('清除全部','Clear all')}</button></footer>
      </section>}
    </TapeChart>
    <div className="chart-status">
      <span>{tool==='erase' ? t('按住拖过标注即可擦除','Drag across drawings to erase') :
        tool==='profile' ? t('横向拖选时间区间','Drag across a time range') :
        tool==='pointer' ? t('拖动标注可移动 · 拖空白处平移 · 滚轮缩放','Drag a drawing to move it · Drag blank space to pan · Scroll to zoom') :
        t('按住鼠标拖画','Drag on the chart to draw')}</span>
      {vp.active && <span className="profile-status">{vp.error ? <>{t('分布读取失败','Profile unavailable')} <button onClick={vp.retry}>{t('重试','Retry')}</button></> :
        vp.profile ? t('区间分布 · 分钟估算','Volume profile · Minute estimate')+' · '+vp.profile.minutes.toLocaleString()+' '+t('根','bars') : t('正在计算区间分布…','Calculating profile…')}</span>}
      {events.enabled && <span className="event-status">{events.markersError ? <>{t('SALT03 事件读取失败','SALT03 events unavailable')} <button onClick={events.retry}>{t('重试','Retry')}</button></> :
        !events.loaded ? t('正在读取 SALT03 事件…','Loading SALT03 events…') :
        events.markers.length ? t('点击图上的事件点','Select an event on the chart') : t('该品种暂无 SALT03 事件','No saved SALT03 events for this instrument')}</span>}
    </div>
    <ChartEventPanel events={events} stages={stages} locate={locate}
      inspectMinute={freq === 'daily' && product[contract ? 'contract_freqs' : 'main_freqs']?.includes('1min') !== false
        ? stage => { events.focusStage(stage); navigate('1min', stage.time.replace(' ', 'T')); } : undefined}/>
  </section>;
}
