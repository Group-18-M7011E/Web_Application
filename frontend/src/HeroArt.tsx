/** Decorative barbell end behind the page header (drawn, so no photo file is needed). */
export default function HeroArt() {
  const plates = [
    { x: 262, ry: 92 },
    { x: 288, ry: 92 },
    { x: 312, ry: 80 },
  ]
  return (
    <svg className="hero-art" viewBox="0 0 420 220" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
      <defs>
        <radialGradient id="hero-glow" cx="0.7" cy="0.55" r="0.55">
          <stop offset="0" stopColor="#4ade80" stopOpacity="0.28" />
          <stop offset="1" stopColor="#4ade80" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="hero-bar" x1="0" x2="1">
          <stop offset="0" stopColor="#c3d3c9" stopOpacity="0" />
          <stop offset="0.6" stopColor="#c3d3c9" />
        </linearGradient>
        <linearGradient id="hero-plate" x1="0" x2="1">
          <stop offset="0" stopColor="#d6e3db" />
          <stop offset="1" stopColor="#f4f8f5" />
        </linearGradient>
      </defs>
      <rect width="420" height="220" fill="url(#hero-glow)" />
      <rect x="0" y="115" width="250" height="10" rx="3" fill="url(#hero-bar)" />
      <rect x="232" y="98" width="14" height="44" rx="3" fill="#b5c7bc" />
      {plates.map((plate) => (
        <g key={plate.x}>
          <ellipse cx={plate.x} cy="120" rx="15" ry={plate.ry} fill="#c2d3c8" />
          <ellipse cx={plate.x + 5} cy="120" rx="13" ry={plate.ry - 2} fill="url(#hero-plate)" stroke="#bccdc2" />
        </g>
      ))}
      <ellipse cx="317" cy="120" rx="5" ry="22" fill="#c9d8cf" />
      <rect x="318" y="112" width="70" height="16" rx="4" fill="#cbd9d0" />
      <rect x="384" y="109" width="8" height="22" rx="2" fill="#b9cbbf" />
    </svg>
  )
}
