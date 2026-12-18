import { useApp } from "../lib/app";

/** Original NexSight background artwork, drawn in SVG so it scales without image assets.
 *  Dark: luminous ribbons of colour on near-black. Light: a pastel dusk sky over layered hills and mist. */
export function Backdrop() {
  const { theme } = useApp();
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      {theme === "dark" ? <Ribbons /> : <Dusk />}
    </div>
  );
}

function Ribbons() {
  const strands: [string, string, number, number][] = [
    // path, colour, width, opacity
    ["M-120 640 C 220 520, 420 760, 760 600 S 1300 380, 1620 520", "#f45aa0", 3, 0.9],
    ["M-100 700 C 260 600, 480 820, 820 660 S 1320 460, 1640 600", "#5edc78", 2.2, 0.75],
    ["M-140 580 C 200 470, 460 700, 780 540 S 1280 300, 1600 430", "#8092ff", 2.6, 0.85],
    ["M-80 760 C 300 680, 520 880, 880 720 S 1360 540, 1660 680", "#ff6e26", 2.4, 0.8],
    ["M-160 520 C 180 420, 420 640, 740 480 S 1240 240, 1580 360", "#5eb2fa", 1.6, 0.6],
  ];
  return (
    <svg className="h-full w-full" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
      <defs>
        <filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="22" /></filter>
        <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="3" /></filter>
        <radialGradient id="vignette" cx="50%" cy="40%" r="75%">
          <stop offset="55%" stopColor="#070709" stopOpacity="0" /><stop offset="100%" stopColor="#070709" stopOpacity="0.85" />
        </radialGradient>
      </defs>
      <rect width="1440" height="900" fill="#070709" />
      <g filter="url(#glow)" opacity="0.55">{strands.map(([d, c], i) => <path key={i} d={d} stroke={c} strokeWidth={34} fill="none" />)}</g>
      <g filter="url(#soft)">{strands.map(([d, c, w, o], i) => <path key={i} d={d} stroke={c} strokeWidth={w * 3} fill="none" opacity={o * 0.5} />)}</g>
      <g>{strands.map(([d, c, w, o], i) => <path key={i} d={d} stroke={c} strokeWidth={w} fill="none" opacity={o} strokeLinecap="round" />)}</g>
      <rect width="1440" height="900" fill="url(#vignette)" />
    </svg>
  );
}

function Dusk() {
  return (
    <svg className="h-full w-full" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#c9d3f2" /><stop offset="38%" stopColor="#e9d6ea" />
          <stop offset="62%" stopColor="#fbd9cf" /><stop offset="100%" stopColor="#fde8dc" />
        </linearGradient>
        <radialGradient id="sun" cx="68%" cy="58%" r="30%">
          <stop offset="0%" stopColor="#fff3e4" stopOpacity="0.95" /><stop offset="100%" stopColor="#fff3e4" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0" /><stop offset="100%" stopColor="#ffffff" stopOpacity="0.75" />
        </linearGradient>
        <filter id="haze"><feGaussianBlur stdDeviation="2.5" /></filter>
      </defs>
      <rect width="1440" height="900" fill="url(#sky)" />
      <rect width="1440" height="900" fill="url(#sun)" />
      <g filter="url(#haze)">
        <path d="M0 560 L140 500 L260 540 L400 450 L520 520 L660 470 L800 530 L940 440 L1080 510 L1220 460 L1340 520 L1440 480 V900 H0Z" fill="#b9b2d8" opacity="0.55" />
        <path d="M0 640 L120 590 L240 620 L380 560 L520 610 L680 548 L820 616 L980 566 L1120 622 L1280 570 L1440 610 V900 H0Z" fill="#a49ccb" opacity="0.6" />
        <path d="M0 720 L160 670 L300 700 L460 650 L620 700 L780 660 L940 712 L1100 662 L1260 706 L1440 668 V900 H0Z" fill="#8f86b9" opacity="0.6" />
      </g>
      <rect y="520" width="1440" height="380" fill="url(#mist)" />
    </svg>
  );
}
