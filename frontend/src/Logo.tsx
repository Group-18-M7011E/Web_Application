/** Mark: three slanted bars rising to the right ("lift"), then the wordmark. */
export default function Logo() {
  return (
    <span className="logo" role="img" aria-label="Outlift">
      <svg className="logo-mark" viewBox="0 0 38 32" aria-hidden="true">
        <defs>
          <linearGradient id="logo-green" x1="0" y1="1" x2="1" y2="0">
            <stop offset="0" stopColor="#15803d" />
            <stop offset="1" stopColor="#4ade80" />
          </linearGradient>
        </defs>
        <g transform="skewX(-18)" fill="url(#logo-green)">
          <rect x="10" y="19" width="7" height="11" rx="1.6" />
          <rect x="20" y="11" width="7" height="19" rx="1.6" />
          <rect x="30" y="3" width="7" height="27" rx="1.6" />
        </g>
      </svg>
      <span className="logo-text" aria-hidden="true">
        Outlift
      </span>
    </span>
  )
}
