// House style: "Blueprint". Deep navy paper, chalk-white lines, one warm accent.
export const theme = {
  bg: '#0E1A2B',
  grid: 'rgba(255,255,255,0.05)',
  ink: '#F4F1E8',
  accent: '#FFC845',
  accent2: '#FF6B5B',
  cool: '#5BC0EB',
  muted: '#8AA0B8',
  font: '"Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif',
};
export const palette: Record<string, string> = {
  accent: theme.accent, coral: theme.accent2, blue: theme.cool, ink: theme.ink, muted: theme.muted,
};
export const color = (c?: string) => (c && palette[c]) || c || theme.ink;
