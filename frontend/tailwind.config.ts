import type { Config } from 'tailwindcss'

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: '#0a0f1e',
        slate: '#0d1530',
        cyan: '#00d4ff',
        violet: '#7c3aed',
        'vignan-blue': '#003087',
        success: '#10b981',
        warning: '#f59e0b',
        danger: '#ef4444',
        muted: '#94a3b8',
        primary: '#f1f5f9',
      },
      fontFamily: {
        sora: ['Sora', 'sans-serif'],
        dmsans: ['DM Sans', 'sans-serif'],
      },
      animation: {
        'glow-pulse': 'glow-pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'fade-in': 'fadeIn 0.5s ease-out',
        float: 'float 3s ease-in-out infinite',
        shimmer: 'shimmer 1.5s ease-in-out infinite',
      },
      keyframes: {
        'glow-pulse': {
          '0%, 100%': { opacity: '0.6' },
          '50%': { opacity: '1' },
        },
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-4px)' },
        },
        shimmer: {
          '0%': { transform: 'translateX(-100%)' },
          '100%': { transform: 'translateX(100%)' },
        },
      },
    },
  },
  plugins: [
    function({ addUtilities }: { addUtilities: (utilities: Record<string, Record<string, string>>, variants?: string[]) => void }) {
      const newUtilities = {
        '.glass': {
          background: 'rgba(255,255,255,0.04)',
          'backdrop-filter': 'blur(20px)',
          border: '1px solid rgba(255,255,255,0.08)',
          'border-radius': '16px',
        },
        '.glass-hover': {
          transition: 'all 0.2s',
        },
        '.glass-hover:hover': {
          background: 'rgba(255,255,255,0.07)',
        },
        '.glow-cyan': {
          'box-shadow': '0 0 20px rgba(0,212,255,0.3)',
        },
        '.glow-violet': {
          'box-shadow': '0 0 20px rgba(124,58,237,0.3)',
        },
        '.glow-green': {
          'box-shadow': '0 0 20px rgba(16,185,129,0.3)',
        },
        '.glow-red': {
          'box-shadow': '0 0 20px rgba(239,68,68,0.3)',
        },
        '.text-gradient': {
          background: 'linear-gradient(135deg, #00d4ff, #7c3aed)',
          '-webkit-background-clip': 'text',
          '-webkit-text-fill-color': 'transparent',
        },
        '.bg-mesh': {
          background: 'radial-gradient(ellipse at 20% 50%, rgba(0,212,255,0.08) 0%, transparent 50%), radial-gradient(ellipse at 80% 20%, rgba(124,58,237,0.08) 0%, transparent 50%), #0a0f1e',
        },
      }
      addUtilities(newUtilities, ['responsive'])
    },
  ],
} as Config