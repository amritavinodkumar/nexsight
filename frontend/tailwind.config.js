/** NexSight design tokens: every colour is a CSS variable (RGB triplet) so dark/light themes swap at runtime. */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: ["class"],
  theme: {
    extend: {
      colors: {
        canvas: v("canvas"), surface: v("surface"), raised: v("raised"), sunken: v("sunken"),
        line: v("line"), "line-strong": v("line-strong"),
        ink: v("ink"), muted: v("muted"), faint: v("faint"),
        lav: v("lav"), "on-accent": v("on-accent"), cyan: v("cyan"), azure: v("azure"), amber: v("amber"), rose: v("rose"), mint: v("mint"),
        brand: v("lav"),
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans Variable"', "system-ui", "sans-serif"],
        sans: ['"Inter Variable"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "monospace"],
      },
      fontSize: { "2xs": ["0.6875rem", "1rem"] },
      opacity: { 8: "0.08", 12: "0.12", 15: "0.15", 35: "0.35" },
      borderRadius: { xl: "0.875rem", "2xl": "1.125rem", "3xl": "1.375rem" },
      boxShadow: {
        panel: "0 1px 0 rgb(255 255 255 / 0.04) inset, 0 18px 40px -24px rgb(var(--shadow) / 0.45)",
        pop: "0 24px 60px -20px rgb(var(--shadow) / 0.55)",
      },
      keyframes: {
        rise: { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
        pulseDot: { "0%,100%": { opacity: 1 }, "50%": { opacity: 0.35 } },
        slideIn: { from: { transform: "translateX(24px)", opacity: 0 }, to: { transform: "none", opacity: 1 } },
      },
      animation: {
        rise: "rise .38s cubic-bezier(.2,.7,.2,1) both",
        shimmer: "shimmer 1.4s infinite",
        pulseDot: "pulseDot 2s ease-in-out infinite",
        slideIn: "slideIn .28s cubic-bezier(.2,.7,.2,1) both",
      },
    },
  },
  safelist: [{ pattern: /^(text|bg|border|ring)-(lav|cyan|azure|amber|rose|mint)$/ }],
  plugins: [],
};
