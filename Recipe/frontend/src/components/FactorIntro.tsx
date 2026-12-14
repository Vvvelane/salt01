import { useEffect, useState } from 'react';
import { useLanguage } from '../i18n';

export const minuteTime = (value: unknown) => value == null ? '—' : String(value).replace('T', ' ').slice(0, 16);

/** Shared architecture, independent of any factor or saved trade. */
export function FactorIntro({ onDismiss }: { onDismiss: () => void }) {
  const { t } = useLanguage();
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setInterval(() => setStep((s) => (s + 1) % 4), 2600);
    return () => window.clearInterval(timer);
  }, []);
  const stages = [
    ['ECONOMIC', '经济层', 'Economic layer', '市场告诉我们什么？', 'What does the market suggest?', '只用当时已知的信息构造 X，提出做多、做空或退出的方向建议。它解释交易的理由，不决定手数，也不知道你的入场价。', 'Build X from information known at the time and propose long, short or flat. This supplies the trade rationale, without choosing size or using your entry price.'],
    ['POSITION', '持仓层', 'Position layer', '我们愿意承担多少？', 'How much risk do we take?', '把方向变成实际规模，并用入场价、持仓路径和风险预算约束持有。止损可以否决持仓，但不能替经济层创造一个方向。', 'Translate direction into size, subject to entry price, position history and risk budget. A stop can veto holding but cannot invent an economic direction.'],
    ['INSTITUTION', '制度层', 'Institutional layer', '市场规则允许吗？', 'Do market rules allow it?', '时段、到期、换月和交易所规则决定能否继续持有或尝试成交。即使信号仍成立，制度约束也可以优先要求平仓。', 'Sessions, expiry, rolls and exchange rules constrain holding and attempted execution. Institutional constraints may require an exit while the signal remains valid.'],
    ['EXECUTION', '执行与摩擦', 'Execution & friction', '最终怎样成交？', 'How does it actually fill?', '把允许的目标转成订单，考虑可成交价格、手续费和滑点。当前回测以已保存的下一 open 执行规则为准，实际配置与限制见各回测页。', 'Turn an allowed target into orders with executable prices, fees and slippage. Saved runs use their next-open execution rules; each results page describes its actual configuration and limitations.'],
  ];
  return <section className="factor-intro framework-intro" role="button" tabIndex={0} aria-label={t('交易框架，点击继续', 'Trading framework, click to continue')} onClick={onDismiss} onKeyDown={(e) => { if (['Enter', ' ', 'Escape'].includes(e.key)) { e.preventDefault(); onDismiss(); } }}>
    <div className="intro-heading"><span className="kicker">FACTORLAB / TRADING FRAMEWORK</span><h1>{t('一个信号，如何成为一笔交易', 'From a signal to a trade')}</h1><p>{t('所有因子共用的交易框架 · 具体信号与示例在因子树卡片中', 'A shared trading framework · Factor-specific signals and examples live in the Factor Tree')}</p></div>
    <div className="layer-pipeline">{stages.map(([code, cn, en, question, english], i) => <div key={code} className={step === i ? 'active' : ''} onClick={(event) => event.stopPropagation()}><span>0{i + 1}</span><b>{t(cn, en)}</b><p>{t(question, english)}</p><small>{code}</small>{i < 3 && <i>→</i>}</div>)}</div>
    <div className="layer-description" key={step}><span className="kicker">0{step + 1} / {stages[step][0]}</span><h2>{t(stages[step][1], stages[step][2])}</h2><p>{t(stages[step][5], stages[step][6])}</p></div>
    <div className="framework-continue">{t('点击任意位置，进入因子回测', 'Click anywhere to enter factor backtests')} <span>↗</span></div>
  </section>;
}
