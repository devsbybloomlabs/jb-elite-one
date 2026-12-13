/** The Microsoft four-square mark (brand colours are fixed hex values by design). One copy for Login and Settings. */
export default function MicrosoftLogo({ size = 16, ...props }) {
  return (
    <svg width={size} height={size} viewBox="0 0 21 21" aria-hidden {...props}>
      <rect width="10" height="10" fill="#f25022" /><rect x="11" width="10" height="10" fill="#7fba00" />
      <rect y="11" width="10" height="10" fill="#00a4ef" /><rect x="11" y="11" width="10" height="10" fill="#ffb900" />
    </svg>
  );
}
