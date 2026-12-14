import { useLanguage } from '../i18n';

export type StageKind = 'start' | 'trigger' | 'entry' | 'outcome';
export type StageOnRail = { kind: StageKind; x: number; day: string; time: string };
export const EVENT_RAIL_HEIGHT = 68;

export function useStageNames() {
  const { t } = useLanguage();
  return {
    start: t('Cycle 起点', 'Cycle start'),
    trigger: t('事件触发', 'Event trigger'),
    entry: t('Label 起点', 'Label start'),
    outcome: t('Label 结果', 'Label end'),
  };
}

export function EventStageRail({ stages, left, right, top, focused }: {
  stages: StageOnRail[]; left: number; right: number; top: number; focused?: StageKind;
}) {
  const { t } = useLanguage();
  const names = useStageNames();
  const positions = new Map(stages.map(stage => [stage.kind, stage]));
  return <g className="event-stage-rail" aria-label={t('事件时间线，横轴为交易日', 'Event timeline on the trading-day axis')}>
    {(Object.keys(names) as StageKind[]).map((kind, row) => {
      const stage = positions.get(kind);
      const middle = top + 8 + row * 16;
      const onScreen = stage && stage.x >= left && stage.x <= right;
      const edge = onScreen && stage.x >= right - 42;
      return <g key={kind} className={'rail-stage ' + kind + (focused === kind ? ' is-focused' : '')}>
        <rect className="rail-background" x={left} y={middle - 8} width={right - left} height={16}/>
        <text className="rail-name" x={right + 7} y={middle + 3}>{names[kind]}</text>
        {onScreen && <g className="rail-point" data-trading-day={stage.day}>
          <title>{names[kind]} · {t('交易日','Trading day')} {stage.day} · {stage.time}</title>
          <line className="rail-pin" x1={stage.x} x2={stage.x} y1={middle - 7} y2={middle + 7}/>
          <circle cx={stage.x} cy={middle} r={focused === kind ? 5 : 4}/>
          <text x={stage.x + (edge ? -8 : 8)} y={middle + 3} textAnchor={edge ? 'end' : 'start'}>{stage.day.slice(5)}</text>
        </g>}
      </g>;
    })}
  </g>;
}
