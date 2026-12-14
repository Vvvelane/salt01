import { useId } from 'react';

/** Faceted containment hardware around a rounded, optically shaded glass ampoule. */
export function VaultCapsule({ fill, index }: { fill: number; index: number }) {
  const id = useId().replace(/:/g, '');
  const level = 222 - fill * 1.5;
  return <svg className="vault-ampoule" viewBox="0 0 120 290" aria-hidden="true">
    <defs>
      <linearGradient id={`${id}-metal`} x1="0" x2="1"><stop stopColor="#08141a"/><stop offset=".18" stopColor="#829793"/><stop offset=".3" stopColor="#293e44"/><stop offset=".57" stopColor="#09151d"/><stop offset=".82" stopColor="#607875"/><stop offset="1" stopColor="#071015"/></linearGradient>
      <linearGradient id={`${id}-glass`} x1="0" x2="1"><stop stopColor="#02090f"/><stop offset=".13" stopColor="#2b4848"/><stop offset=".24" stopColor="#11242c"/><stop offset=".6" stopColor="#050d17"/><stop offset=".86" stopColor="#1b393d"/><stop offset="1" stopColor="#030a0f"/></linearGradient>
      <linearGradient id={`${id}-fluid`} x1="0" x2="1"><stop stopColor="#041d22"/><stop offset=".23" stopColor="var(--liquid)" stopOpacity=".65"/><stop offset=".48" stopColor="var(--liquid)" stopOpacity=".3"/><stop offset=".75" stopColor="var(--liquid)" stopOpacity=".75"/><stop offset="1" stopColor="#051418"/></linearGradient>
      <radialGradient id={`${id}-surface`}><stop stopColor="#ceffdd" stopOpacity=".8"/><stop offset=".45" stopColor="var(--liquid)"/><stop offset="1" stopColor="#123a34"/></radialGradient>
      <linearGradient id={`${id}-shine`}><stop stopColor="#e6ffef" stopOpacity=".55"/><stop offset="1" stopColor="#e6ffef" stopOpacity="0"/></linearGradient>
      <clipPath id={`${id}-inside`}><path d="M32 52H88V210Q88 239 60 245Q32 239 32 210Z"/></clipPath>
    </defs>
    <ellipse cx="61" cy="270" rx="44" ry="9" fill="#01080c" opacity=".9"/>
    <path d="M26 49 21 66V218L34 250 60 260 87 250 100 218V66L94 49" fill="none" stroke="#254248" strokeWidth="4"/>
    <path d="M29 44H91V209Q91 244 60 252Q29 244 29 209Z" fill={`url(#${id}-glass)`} stroke="#4b7777"/>
    <g clipPath={`url(#${id}-inside)`}>
      <rect className="db-pipe-liquid" x="31" y={level} width="58" height={254 - level} fill={`url(#${id}-fluid)`}/>
      <ellipse className="ampoule-meniscus" cx="60" cy={level} rx="29" ry="8" fill={`url(#${id}-surface)`} stroke="var(--liquid)" strokeWidth=".8"/>
      <path d="M39 215Q50 236 63 236Q81 232 84 216" fill="none" stroke="var(--liquid)" opacity=".45"/>
      <g className="ampoule-secret"><path d="m60 127 11 18-11 26-11-26Z" fill="var(--liquid)" fillOpacity=".2" stroke="var(--liquid)"/><path d="m60 127 0 44m-11-26h22" stroke="#caffdf" strokeOpacity=".6"/><circle cx="60" cy="146" r="2" fill="#e4ffe0"/></g>
      {[0, 1, 2, 3].map((i) => <circle key={i} className="ampoule-bubble" style={{ animationDelay: `${-i * 1.2 - index * .2}s` }} cx={40 + i * 11} cy={221 - i * 8} r={i % 2 ? 1.4 : .9} fill="#c3ffe5"/>) }
    </g>
    <path d="M34 62V204Q34 228 45 234V64Z" fill={`url(#${id}-shine)`}/>
    <path d="M85 63V211Q85 231 71 239" fill="none" stroke="#b8e2d6" strokeOpacity=".36"/>
    <path d="M25 48 18 58V211L25 230V48M95 48l7 10v153l-7 19Z" fill={`url(#${id}-metal)`} stroke="#466161" strokeWidth=".7"/>
    <path d="M21 71v57m78-35v39" stroke="var(--liquid)" strokeWidth="1.4"/>
    <path d="M25 34 36 24H83L95 34V57L84 66H35L25 57Z" fill={`url(#${id}-metal)`} stroke="#71938b" strokeWidth=".8"/>
    <ellipse cx="60" cy="32" rx="29" ry="9" fill="#0b1a22" stroke="#6d9188"/>
    <ellipse cx="60" cy="30" rx="19" ry="5" fill="#081217" stroke="var(--liquid)" strokeOpacity=".6"/>
    <path d="M28 45Q60 57 92 45M28 51Q60 63 92 51" fill="none" stroke="#061015" strokeWidth="2"/>
    <path d="M41 58h37" stroke="var(--liquid)" strokeWidth="2"/>
    <path d="M29 228 34 250 60 264 86 250 91 228 78 239 60 246 42 239Z" fill={`url(#${id}-metal)`} stroke="#5e827c" strokeWidth=".8"/>
    <path d="m41 246 19 9 19-9" fill="none" stroke="var(--liquid)"/>
    <g stroke="#87b4a0" strokeWidth=".7" opacity=".6">{Array.from({length: 11}, (_, i) => <path key={i} d={`M76 ${82 + i * 11}h${i % 5 ? 4 : 7}`}/>)}</g>
    <text x="60" y="88" textAnchor="middle" fill="#b2d0bb" fontSize="5" letterSpacing="2">SALT / {String(index + 1).padStart(2, '0')}</text>
  </svg>;
}
