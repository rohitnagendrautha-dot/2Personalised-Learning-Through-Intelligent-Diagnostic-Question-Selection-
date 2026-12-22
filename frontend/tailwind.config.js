/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        display: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      colors: {
        // Graphite neutral ramp (calm, exact, scholarly)
        deepest: '#0f0f10',
        canvas: '#141415',
        surface: '#19191b',
        raised: '#232325',
        hover: '#2b2b2e',
        hairline: 'rgba(237, 237, 237, 0.08)',
        'hairline-strong': 'rgba(237, 237, 237, 0.14)',
        ink: '#ededed',
        'ink-secondary': '#a1a1a6',
        'ink-muted': '#85858b',
        // Single calm accent + toned semantic colors
        accent: {
          DEFAULT: '#4cc38a',
          soft: 'rgba(76, 195, 138, 0.12)',
          border: 'rgba(76, 195, 138, 0.30)',
        },
        warn: {
          DEFAULT: '#d99b26',
          soft: 'rgba(217, 155, 38, 0.12)',
          border: 'rgba(217, 155, 38, 0.30)',
        },
        danger: {
          DEFAULT: '#e5484d',
          soft: 'rgba(229, 72, 77, 0.12)',
          border: 'rgba(229, 72, 77, 0.30)',
        },
      },
      transitionTimingFunction: {
        ui: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
    },
  },
  plugins: [],
};
