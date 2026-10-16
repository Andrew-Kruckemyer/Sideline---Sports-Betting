export default function TeamBadge({ abbr, color, small = false }: { abbr: string; color: string; small?: boolean }) {
  return <span className={`team-badge ${small ? 'small' : ''}`} style={{ color, backgroundColor: `${color}16`, borderColor: `${color}35` }}>{abbr}</span>
}
