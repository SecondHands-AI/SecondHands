/**
 * The MotionVitals AI logo: a vitals pulse that rises into a standing person, beside the
 * wordmark. One component so every screen shows the same mark (the file version is
 * `public/motionvitals-mark.svg`, also the browser-tab icon).
 */
export function BrandMark({ size = 32 }: { size?: number }) {
  return <svg viewBox="0 0 240 240" width={size} height={size} role="img" aria-label="MotionVitals AI logo" style={{ flex: 'none', display: 'block' }}>
    <rect width="240" height="240" rx="64" fill="#1f3d36" />
    <path d="M34 150 H78 L94 172 L116 92 L134 150 H150" fill="none" stroke="#f6f1e7" strokeWidth="15" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M168 104 V156 M168 156 L156 194 M168 156 L180 194 M168 120 L150 136 M168 120 L186 136" fill="none" stroke="#f6f1e7" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round" />
    <circle cx="168" cy="78" r="15" fill="#e8754a" />
  </svg>
}

export default function BrandLogo({ size = 32, suffix }: { size?: number; suffix?: string }) {
  return <span style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
    <BrandMark size={size} />
    <span style={{ fontFamily: 'Fraunces, Georgia, "Iowan Old Style", serif', fontWeight: 600, fontSize: size * 0.62, letterSpacing: '-0.02em', whiteSpace: 'nowrap' }}>
      MotionVitals <span style={{ color: '#d9653b' }}>AI</span>{suffix && <span style={{ opacity: 0.6, fontWeight: 500 }}> · {suffix}</span>}
    </span>
  </span>
}
