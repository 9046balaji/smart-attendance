import type { Config } from 'tailwindcss';

/**
 * Every value here resolves to a CSS variable declared in src/styles/tokens.css.
 * That is deliberate: it means light/dark/compact all work without `dark:`
 * variants on individual utilities, and there is exactly one place to change a
 * colour.
 *
 * Do not add a raw hex to this file. eslint `no-restricted-syntax` blocks them
 * in src/pages/** for the same reason.
 */
export default {
  // `dark:` variants in ~50 unmigrated pages key off the .dark class, while
  // tokens.css keys off [data-theme]. applyTheme() in utils/theme.ts always
  // sets both together, so the two systems can never disagree.
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ground: 'var(--sc-ground)',
        surface: {
          DEFAULT: 'var(--sc-surface)',
          2: 'var(--sc-surface-2)',
          3: 'var(--sc-surface-3)',
        },
        line: {
          DEFAULT: 'var(--sc-line)',
          soft: 'var(--sc-line-soft)',
          strong: 'var(--sc-line-strong)',
        },
        content: {
          DEFAULT: 'var(--sc-text)',
          2: 'var(--sc-text-2)',
          3: 'var(--sc-text-3)',
          inverse: 'var(--sc-text-inverse)',
        },

        // Brand. Never used to express state.
        accent: {
          DEFAULT: 'var(--sc-accent)',
          hover: 'var(--sc-accent-hover)',
          2: 'var(--sc-accent-2)',
          soft: 'var(--sc-accent-soft)',
          line: 'var(--sc-accent-line)',
          text: 'var(--sc-accent-text)',
        },

        // Scrim behind modals and loading overlays. Already a real rgba in
        // tokens.css, but it was never exposed as a colour — so pages reached
        // for `bg-navy/50` instead, and that emits NOTHING: `navy` is a bare
        // `var(--sc-ground)`, and Tailwind cannot compute an opacity modifier
        // on a bare var(). The overlay silently had no background at all.
        overlay: 'var(--sc-overlay)',

        // Semantic state. Never used as a brand accent.
        ok: {
          DEFAULT: 'var(--sc-ok)',
          soft: 'var(--sc-ok-soft)',
          line: 'var(--sc-ok-line)',
        },
        attention: {
          DEFAULT: 'var(--sc-attention)',
          soft: 'var(--sc-attention-soft)',
          line: 'var(--sc-attention-line)',
        },
        critical: {
          DEFAULT: 'var(--sc-critical)',
          soft: 'var(--sc-critical-soft)',
          line: 'var(--sc-critical-line)',
        },
        neutral: {
          DEFAULT: 'var(--sc-neutral)',
          soft: 'var(--sc-neutral-soft)',
          line: 'var(--sc-neutral-line)',
        },
        info: {
          DEFAULT: 'var(--sc-info)',
          soft: 'var(--sc-info-soft)',
          line: 'var(--sc-info-line)',
        },

        /* ── DEPRECATED compat aliases ────────────────────────────────────
           The pre-token palette, remapped onto tokens so the ~50 unmigrated
           pages keep rendering correctly instead of silently losing their
           colours. Delete each entry as Phase 7 migrates its last usage.
           Verified in-use: text-primary, text-muted, bg-navy, bg/text-success,
           text-warning, text-danger.                                        */
        primary: 'var(--sc-accent)',
        muted: 'var(--sc-text-3)',
        navy: 'var(--sc-ground)',
        success: 'var(--sc-ok)',
        warning: 'var(--sc-attention)',
        danger: 'var(--sc-critical)',
        'vignan-blue': '#003087',

        viz: {
          1: 'var(--sc-viz-1)',
          2: 'var(--sc-viz-2)',
          3: 'var(--sc-viz-3)',
          4: 'var(--sc-viz-4)',
          5: 'var(--sc-viz-5)',
          6: 'var(--sc-viz-6)',
          grid: 'var(--sc-viz-grid)',
          axis: 'var(--sc-viz-axis)',
        },
      },

      fontFamily: {
        display: ['var(--sc-font-display)'],
        sans: ['var(--sc-font-body)'],
        data: ['var(--sc-font-data)'],
        // Legacy aliases kept so the ~50 existing pages keep compiling during
        // the migration. Remove once Phase 7 lands.
        sora: ['var(--sc-font-display)'],
        mono: ['var(--sc-font-data)'],
      },

      fontSize: {
        '2xs': ['var(--sc-text-2xs)', { lineHeight: 'var(--sc-leading-snug)' }],
        xs: ['var(--sc-text-xs)', { lineHeight: 'var(--sc-leading-snug)' }],
        sm: ['var(--sc-text-sm)', { lineHeight: 'var(--sc-leading-base)' }],
        md: ['var(--sc-text-md)', { lineHeight: 'var(--sc-leading-base)' }],
        lg: ['var(--sc-text-lg)', { lineHeight: 'var(--sc-leading-base)' }],
        xl: ['var(--sc-text-xl)', { lineHeight: 'var(--sc-leading-snug)' }],
        '2xl': ['var(--sc-text-2xl)', { lineHeight: 'var(--sc-leading-tight)' }],
        '3xl': ['var(--sc-text-3xl)', { lineHeight: 'var(--sc-leading-tight)' }],
      },

      spacing: {
        s1: 'var(--sc-space-1)',
        s2: 'var(--sc-space-2)',
        s3: 'var(--sc-space-3)',
        s4: 'var(--sc-space-4)',
        s6: 'var(--sc-space-6)',
        s8: 'var(--sc-space-8)',
        s12: 'var(--sc-space-12)',
      },

      borderRadius: {
        control: 'var(--sc-radius-control)',
        card: 'var(--sc-radius-card)',
        modal: 'var(--sc-radius-modal)',
        pill: 'var(--sc-radius-pill)',
      },

      boxShadow: {
        e1: 'var(--sc-e1)',
        e2: 'var(--sc-e2)',
        e3: 'var(--sc-e3)',
        e4: 'var(--sc-e4)',
        focus: 'var(--sc-focus-ring)',
      },

      // Icon sizes as first-class utilities: size-icon-state etc. The scale has
      // a hard 32px ceiling — anything larger is a graphic, not a glyph.
      //
      // `size-*` reads theme.size, NOT theme.width/height — defining only the
      // latter compiles fine and emits no CSS, leaving every icon unsized.
      size: {
        'icon-inline': 'var(--sc-icon-inline)',
        'icon-control': 'var(--sc-icon-control)',
        'icon-section': 'var(--sc-icon-section)',
        'icon-tile': 'var(--sc-icon-tile)',
        'icon-state': 'var(--sc-icon-state)',
      },
      width: {
        'icon-inline': 'var(--sc-icon-inline)',
        'icon-control': 'var(--sc-icon-control)',
        'icon-section': 'var(--sc-icon-section)',
        'icon-tile': 'var(--sc-icon-tile)',
        'icon-state': 'var(--sc-icon-state)',
        sidebar: 'var(--sc-sidebar-w)',
        'sidebar-collapsed': 'var(--sc-sidebar-w-collapsed)',
      },
      height: {
        'icon-inline': 'var(--sc-icon-inline)',
        'icon-control': 'var(--sc-icon-control)',
        'icon-section': 'var(--sc-icon-section)',
        'icon-tile': 'var(--sc-icon-tile)',
        'icon-state': 'var(--sc-icon-state)',
        header: 'var(--sc-header-h)',
      },
      maxWidth: {
        page: 'var(--sc-page-max)',
        prose: '68ch',
      },

      transitionTimingFunction: {
        out: 'var(--sc-ease-out)',
        inout: 'var(--sc-ease-inout)',
        spring: 'var(--sc-ease-spring)',
      },
      transitionDuration: {
        micro: 'var(--sc-dur-micro)',
        transition: 'var(--sc-dur-transition)',
        entrance: 'var(--sc-dur-entrance)',
      },

      keyframes: {
        'sc-rise': {
          from: { opacity: '0', transform: 'translateY(8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'sc-fade': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'sc-pulse': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.45' },
        },
        'sc-ring': {
          '0%': { transform: 'scale(0.92)', opacity: '0.7' },
          '70%': { transform: 'scale(1.25)', opacity: '0' },
          '100%': { transform: 'scale(0.92)', opacity: '0' },
        },
        'sc-shimmer': {
          from: { transform: 'translateX(-100%)' },
          to: { transform: 'translateX(100%)' },
        },
      },
      animation: {
        rise: 'sc-rise var(--sc-dur-entrance) var(--sc-ease-out) both',
        fade: 'sc-fade var(--sc-dur-transition) var(--sc-ease-out) both',
        pulse: 'sc-pulse var(--sc-dur-ambient) var(--sc-ease-inout) infinite',
        ring: 'sc-ring var(--sc-dur-ambient) var(--sc-ease-out) infinite',
        shimmer: 'sc-shimmer 1.4s var(--sc-ease-inout) infinite',

        // DEPRECATED compat — in use by Skeleton, MetricCard, AppLayout,
        // Overview, SubjectBars. Remapped onto the 4-tier motion system.
        'fade-in': 'sc-rise var(--sc-dur-entrance) var(--sc-ease-out) both',
        'glow-pulse': 'sc-pulse var(--sc-dur-ambient) var(--sc-ease-inout) infinite',
        'pulse-red': 'sc-pulse var(--sc-dur-ambient) var(--sc-ease-inout) infinite',
        'ring-pulse': 'sc-ring var(--sc-dur-ambient) var(--sc-ease-out) infinite',
        float: 'sc-pulse var(--sc-dur-ambient) var(--sc-ease-inout) infinite',
      },
    },
  },
  plugins: [
    function ({ addUtilities, addBase }: {
      addUtilities: (u: Record<string, Record<string, string>>) => void;
      addBase: (b: Record<string, Record<string, string>>) => void;
    }) {
      addBase({
        // Digits stop jittering when data refetches.
        'th, td, .tabular': { 'font-variant-numeric': 'tabular-nums' },
      });

      addUtilities({
        // Elevation 3+ only. Glass on every card means nothing is emphasised.
        '.glass': {
          background: 'var(--sc-glass-bg)',
          'backdrop-filter': 'blur(var(--sc-glass-blur))',
          '-webkit-backdrop-filter': 'blur(var(--sc-glass-blur))',
          border: '1px solid var(--sc-glass-line)',
        },
        '.focus-ring': {
          outline: 'none',
          'box-shadow': 'var(--sc-focus-ring)',
        },
        '.text-gradient-brand': {
          background: 'linear-gradient(100deg, var(--sc-accent), var(--sc-accent-2))',
          '-webkit-background-clip': 'text',
          'background-clip': 'text',
          color: 'transparent',
        },
        // Eyebrow / uppercase label — needs the letter-spacing to be legible.
        // DEPRECATED compat — .glass-card and .text-gradient are referenced by
        // GlassCard, PageHeader and Overview. Remapped onto the token system;
        // note the old build shipped .text-gradient undefined, so this is the
        // first time those headings actually receive a gradient.
        '.glass-card': {
          background: 'var(--sc-surface)',
          border: '1px solid var(--sc-line)',
          'border-radius': 'var(--sc-radius-card)',
          'box-shadow': 'var(--sc-e2)',
        },
        '.glass-card-hover': {
          transition: 'box-shadow var(--sc-dur-micro) var(--sc-ease-out), border-color var(--sc-dur-micro) var(--sc-ease-out)',
        },
        '.glass-card-hover:hover': {
          'border-color': 'var(--sc-accent-line)',
          'box-shadow': 'var(--sc-e3)',
        },
        '.text-gradient': {
          background: 'linear-gradient(100deg, var(--sc-accent), var(--sc-accent-2))',
          '-webkit-background-clip': 'text',
          'background-clip': 'text',
          color: 'transparent',
        },
        '.glow-violet-btn': {
          background: 'linear-gradient(100deg, var(--sc-accent), var(--sc-accent-2))',
          color: 'var(--sc-accent-text)',
          transition: 'filter var(--sc-dur-micro) var(--sc-ease-out)',
        },
        '.glow-violet-btn:hover': { filter: 'brightness(1.08)' },

        '.eyebrow': {
          'font-family': 'var(--sc-font-data)',
          'font-size': 'var(--sc-text-2xs)',
          'font-weight': '600',
          'letter-spacing': '0.08em',
          'text-transform': 'uppercase',
          color: 'var(--sc-text-3)',
        },
      });
    },
  ],
} satisfies Config;
