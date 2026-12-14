import { useEffect, useState } from 'react';
import { api } from '../api';
import { useLanguage } from '../i18n';
import { useStageNames, type StageKind } from '../components/EventStageRail';
import type { EventDetail, EventMarker } from '../types';
import { minuteText, priceText } from './model';

export type EventStage = {
  kind: StageKind;
  time: string;
  day: string;
  price: number | null;
  contract: string;
};

const EMPTY_MARKERS: EventMarker[] = [];

export function useChartEvents(product: string, enabled: boolean) {
  const [selected, setSelected] = useState<EventMarker>();
  const [focusedStage, focusStage] = useState<EventStage>();
  const [markers, setMarkers] = useState<EventMarker[]>(EMPTY_MARKERS);
  const [markersError, setMarkersError] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [result, setResult] = useState<{ id: string; detail?: EventDetail }>();
  const [attempt, retry] = useState(0);
  const id = enabled ? selected?.event_id : undefined;
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setLoaded(false);
    setMarkersError(false);
    api.eventMarkers(product, controller.signal).then(({ rows }) => {
      if (!controller.signal.aborted) { setMarkers(rows); setLoaded(true); }
    }).catch(() => { if (!controller.signal.aborted) setMarkersError(true); });
    return () => controller.abort();
  }, [product, enabled, attempt]);
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    api.eventDetail(id, '1d', controller.signal).then(detail => {
      if (!controller.signal.aborted) setResult({ id, detail });
    }).catch(() => { if (!controller.signal.aborted) setResult({ id }); });
    return () => controller.abort();
  }, [id, attempt]);
  const matching = id && result?.id === id ? result : undefined;
  return {
    enabled, markers: enabled ? markers : EMPTY_MARKERS, loaded, markersError, selected: enabled ? selected : undefined,
    detail: matching?.detail, detailError: Boolean(matching && !matching.detail),
    focusedStage: enabled ? focusedStage : undefined, focusStage,
    select: (event: EventMarker) => { setSelected(event); focusStage(undefined); }, retry: () => { setResult(undefined); retry(n => n + 1); },
    close: () => { setSelected(undefined); focusStage(undefined); setResult(undefined); },
  };
}

export function chartStages(detail: EventDetail | undefined, event?: EventMarker): EventStage[] {
  if (!detail || !event) return [];
  const { trigger, label, bars } = detail;
  const cycle = detail.cycles.find(c => c.is_event_cycle);
  const stages: EventStage[] = [];
  function append(kind: EventStage['kind'], index: number | null, time: string | null, price: number | null, raw = false) {
    const bar = index == null ? undefined : bars[index];
    if (!bar || !time) return;
    const rawPrice = raw || price == null ? price : bar.off == null ? null : price - bar.off;
    stages.push({ kind, time, day: bar.d.slice(0, 10), price: rawPrice, contract: bar.k });
  }
  if (cycle) append('start', cycle.start_i, cycle.start_time, cycle.p_base_raw, true);
  append('trigger', trigger.i, trigger.time, trigger.observed, true);
  append('entry', label.start_i, label.start_time ?? event.label_start_bar, label.reference_price, true);
  append('outcome', label.t1_i, label.t1_time, label.t1_price);
  return stages;
}

export function ChartEventPanel({ events, stages, locate, inspectMinute }: {
  events: ReturnType<typeof useChartEvents>; stages: EventStage[]; locate: (stage: EventStage) => void; inspectMinute?: (stage: EventStage) => void;
}) {
  const { t } = useLanguage();
  const names = useStageNames();
  const { selected, detail, detailError } = events;
  if (!selected) return null;
  const target = events.focusedStage ?? stages.find(stage => stage.kind === "trigger");
  const y = detail?.label.y;
  const labelState = y == null
    ? detail?.label.status === 'immature' ? t('Label 尚未到期', 'Label pending') : t('暂无 Label 结果', 'Label unavailable')
    : 'Label y = ' + (y > 0 ? '+' : '') + y;
  return <section className="chart-event-panel" aria-label={t('SALT03 事件详情', 'SALT03 event details')}>
    <header><strong>{selected.event_id}</strong>
      {inspectMinute && target && <button onClick={() => inspectMinute(target)}>{t('查看分钟','Inspect minute')}</button>}<a href={'#salt03/' + encodeURIComponent(selected.event_id)}>{t('完整研究 ↗', 'Full study ↗')}</a>
      <button onClick={events.close} aria-label={t('关闭事件详情', 'Close event details')}>×</button></header>
    {detail ? <div className="chart-event-stages">
      {stages.map(stage => <button className={'chart-stage ' + stage.kind} key={stage.kind} onClick={() => locate(stage)} title={t('定位到 K 线', 'Locate this bar')}>
        <b>{names[stage.kind]}</b>
        <span className="stage-trading-day">{t('交易日','Trading day')} <time>{stage.day}</time></span>
        <span>{t('实际时间','Actual time')} <time dateTime={stage.time.replace(' ','T')}>{minuteText(stage.time)}</time></span>
        <span>{stage.contract} · {priceText(stage.price)}</span>
      </button>)}
      <div className="chart-label-result"><b>{labelState}</b>{detail.label.touch && <span>{({
        upper:t('上障碍', 'Upper barrier'), lower:t('下障碍', 'Lower barrier'), vertical:t('垂直到期', 'Vertical barrier'),
      } as Record<string, string>)[detail.label.touch] ?? detail.label.touch}</span>}
        {detail.label.ret != null && <span>{(detail.label.ret * 100).toFixed(2)}%</span>}</div>
    </div> : <div className="chart-events-status">{detailError ? <>{t('事件详情读取失败', 'Could not load event details')} <button onClick={events.retry}>{t('重试', 'Retry')}</button></> : t('正在读取事件…', 'Loading event…')}</div>}
  </section>;
}
