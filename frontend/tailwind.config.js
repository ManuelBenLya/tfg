/** @type {import('tailwindcss').Config} */

// Los colores salen de variables CSS (src/app/globals.css) con los canales RGB por separado,
// para que funcionen los modificadores de opacidad (p. ej. bg-danger/10) en los dos temas.
const color = (nombre) => `rgb(var(--c-${nombre}) / <alpha-value>)`;

module.exports = {
  darkMode: 'class',
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        main: color('main'),
        'on-main': color('on-main'),
        title: color('title'),
        text: color('text'),
        light: color('light'),
        body: color('body'),
        sidebar: color('sidebar'),
        surface: color('surface'),
        raised: color('raised'),
        border: color('border'),
        ok: color('ok'),
        warn: color('warn'),
        danger: color('danger'),
      },
      fontFamily: {
        sans: ['var(--font-sans)', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['var(--font-mono)', 'JetBrains Mono', 'ui-monospace', 'monospace'],
      },
    },
  },
  plugins: [],
};
