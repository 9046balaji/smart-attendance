import type { Config } from 'tailwindcss';

export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bgSpace: '#0A0E1A',
        violetPrimary: '#6C63FF',
        cyanGlow: '#00D4FF',
        coralAlert: '#FF6B6B',
        mintSuccess: '#00E896',
        navy: '#0A0E1A',
        slate: '#0f172a',
        cyan: '#00D4FF',
        violet: '#6C63FF',
        'vignan-blue': '#003087',
        success: '#00E896',
        warning: '#f59e0b',
        danger: '#FF6B6B',
        muted: '#64748b',
        primary: '#6C63FF',
      },
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
        sora: ['Sora', 'sans-serif'],
        dmsans: ['DM Sans', 'sans-serif'],
      },
      borderRadius: {
        'card': '16px',
        'modal': '24px',
      },
      animation: {
        'glow-pulse': 'glow-pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'pulse-red': 'pulseRed 2s infinite',
        'fade-in': 'fadeIn 0.4s ease-out',
        float: 'float 3s ease-in-out infinite',
        shimmer: 'shimmer 1.5s ease-in-out infinite',
        'ring-pulse': 'ringPulse 2s cubic-bezier(0, 0, 0.2, 1) infinite',
      },
      keyframes: {
        'glow-pulse': {
          '0%, 100%': { opacity: '0.6' },
          '50%': { opacity: '1' },
        },
        pulseRed: {
          '0%, 100%': { borderColor: 'rgba(255, 107, 107, 0.8)', boxShadow: '0 0 20px rgba(255, 107, 107, 0.4)' },
          '50%': { borderColor: 'rgba(255, 107, 107, 0.2)', boxShadow: '0 0 5px rgba(255, 107, 107, 0.1)' },
        },
        fadeIn: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-4px)' },
        },
        shimmer: {
          '0%': { transform: 'translateX(-100%)' },
          '100%': { transform: 'translateX(100%)' },
        },
        ringPulse: {
          '0%': { transform: 'scale(0.95)', boxShadow: '0 0 0 0 rgba(108, 99, 255, 0.7)' },
          '70%': { transform: 'scale(1)', boxShadow: '0 0 0 15px rgba(108, 99, 255, 0)' },
          '100%': { transform: 'scale(0.95)', boxShadow: '0 0 0 0 rgba(108, 99, 255, 0)' },
        },
      },
    },
  },
  plugins: [
    function({ addUtilities }: { addUtilities: (utilities: Record<string, Record<string, string>>, variants?: string[]) => void }) {
      const newUtilities = {
        '.glass-card': {
          background: 'rgba(255, 255, 255, 0.05)',
          'backdrop-filter': 'blur(20px)',
          border: '1px solid rgba(255, 255, 255, 0.1)',
          'border-radius': '16px',
          'box-shadow': '0 20px 40px rgba(0, 0, 0, 0.3)',
        },
        '.glass-card-hover': {
          transition: 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
        },
        '.glass-card-hover:hover': {
          background: 'rgba(255, 255, 255, 0.08)',
          'border-color': 'rgba(108, 99, 255, 0.4)',
          'box-shadow': '0 0 25px rgba(108, 99, 255, 0.25)',
          transform: 'translateY(-2px)',
        },
        '.glow-violet-btn': {
          background: 'linear-gradient(135deg, #6C63FF 0%, #00D4FF 100%)',
          transition: 'all 0.3s ease',
        },
        '.glow-violet-btn:hover': {
          'box-shadow': '0 0 25px rgba(108, 99, 255, 0.6)',
          transform: 'translateY(-1px)',
        },
        '.text-gradient-hero': {
          background: 'linear-gradient(135deg, #6C63FF 0%, #00D4FF 100%)',
          '-webkit-background-clip': 'text',
          '-webkit-text-fill-color': 'transparent',
        },
      };
      addUtilities(newUtilities, ['responsive']);
    },
  ],
} as Config;