export function TruckIllustration() {
  return (
    <svg className="truck-art" viewBox="0 0 920 310" role="img" aria-label="Original container truck illustration">
      <defs>
        <linearGradient id="truckBody" x1="0" x2="1"><stop stopColor="#b0c6df"/><stop offset="1" stopColor="#eef3f5"/></linearGradient>
        <linearGradient id="cargo" x1="0" x2="1"><stop stopColor="#27707f"/><stop offset="1" stopColor="#3e9e94"/></linearGradient>
        <filter id="shadow"><feDropShadow dx="0" dy="12" stdDeviation="12" floodOpacity="0.18"/></filter>
      </defs>
      <g filter="url(#shadow)">
        <rect x="160" y="70" width="585" height="150" rx="18" fill="url(#truckBody)" stroke="#c3b8b1"/>
        <rect x="183" y="90" width="190" height="110" rx="12" fill="#f4f0ec"/>
        <rect x="390" y="90" width="250" height="110" rx="12" fill="url(#cargo)"/>
        <rect x="656" y="90" width="67" height="110" rx="12" fill="#f4f0ec"/>
        <rect x="55" y="120" width="115" height="100" rx="26" fill="#fffdfb" stroke="#c3b8b1"/>
        <path d="M78 136h58l20 32v39H73v-55c0-9 2-13 5-16z" fill="#fffdfb"/>
        <rect x="92" y="145" width="48" height="28" rx="8" fill="#9ebcd9"/>
        <rect x="75" y="204" width="710" height="17" rx="8" fill="#313738"/>
        {[132, 260, 650, 744].map((cx) => <g key={cx}><circle cx={cx} cy="232" r="31" fill="#313738"/><circle cx={cx} cy="232" r="14" fill="#b39985"/></g>)}
      </g>
      <g fill="#fffdfb" opacity="0.92" fontFamily="Inter, sans-serif" fontSize="18" fontWeight="700">
        <text x="475" y="152">78%</text><text x="454" y="177" fontSize="11" fontWeight="500">LOAD UTILIZATION</text>
      </g>
      <g fill="#66737c" fontFamily="Inter, sans-serif" fontSize="12"><text x="205" y="115">AXLE LOAD</text><text x="675" y="115">TEMP</text></g>
    </svg>
  )
}
