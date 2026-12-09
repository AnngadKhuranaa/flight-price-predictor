/**
 * When2Fly logo: a plane taking off inside a calendar square ("when" + "fly").
 * Original artwork, drawn in currentColor so it works on the blue header
 * (white) and on white (brand blue). app/icon.svg is the same drawing on a
 * blue tile for the favicon.
 */
export const LOGO_PATHS = {
  // Calendar body, header rule and two binder rings (stroked).
  calendar: "M5.5 4.5h13a2.5 2.5 0 0 1 2.5 2.5v11.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 18.5V7a2.5 2.5 0 0 1 2.5-2.5Z",
  header: "M3 9h18",
  rings: "M8 2.75v3.5M16 2.75v3.5",
  // Top-view plane, nose up; rotated 45° so it climbs to the right (filled).
  plane:
    "M12 10.2 12.8 11.4V13.6L17 16.2V17.2L12.8 15.9V18.4L14.4 19.4V20.1L12 19.5 9.6 20.1V19.4L11.2 18.4V15.9L7 17.2V16.2L11.2 13.6V11.4Z",
  planeTransform: "translate(12 15.1) rotate(45) scale(0.86) translate(-12 -15.2)",
};

export function Logo({ size = 28, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      <g stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">
        <path d={LOGO_PATHS.calendar} />
        <path d={LOGO_PATHS.header} />
        <path d={LOGO_PATHS.rings} />
      </g>
      <path d={LOGO_PATHS.plane} transform={LOGO_PATHS.planeTransform} fill="currentColor" />
    </svg>
  );
}
