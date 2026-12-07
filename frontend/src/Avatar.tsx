const COLOURS = ['#c42b2b', '#1e56c8', '#b8860b', '#2f8f4e', '#6b4fbb', '#0f7c86']

/** Initials in a coloured circle; the colour is derived from the name, so it stays the same. */
export default function Avatar({ name }: { name: string }) {
  const initials =
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join('') || '?'
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return (
    <span className="avatar" style={{ background: COLOURS[hash % COLOURS.length] }} aria-hidden="true">
      {initials}
    </span>
  )
}
