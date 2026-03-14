import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: '#0a0d14',
        panel: '#111827',
        muted: '#94a3b8',
        accent: '#38bdf8',
        success: '#22c55e',
        warning: '#f59e0b'
      }
    }
  },
  plugins: []
} satisfies Config;
