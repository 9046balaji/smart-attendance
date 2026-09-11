import js from '@eslint/js'
import tseslint from '@typescript-eslint/eslint-plugin'
import tsParser from '@typescript-eslint/parser'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'

export default [
  {
    ignores: ['dist/**', 'node_modules/**', 'scripts/**'],
  },
  {
    files: ['scripts/**/*.cjs'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'commonjs',
      globals: {
        __dirname: 'readonly',
        console: 'readonly',
        module: 'readonly',
        process: 'readonly',
        require: 'readonly',
      },
    },
  },
  js.configs.recommended,
  {
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      parser: tsParser,
      ecmaVersion: 'latest',
      sourceType: 'module',
      parserOptions: {
        ecmaFeatures: {
          jsx: true,
        },
      },
    },
    plugins: {
      '@typescript-eslint': tseslint,
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...tseslint.configs.recommended.rules,
      ...reactHooks.configs.recommended.rules,
      'react-refresh/only-export-components': [
        'warn',
        { allowConstantExport: true },
      ],
      'no-undef': 'off',
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': [
        'warn',
        {
          argsIgnorePattern: '^_',
          varsIgnorePattern: '^_',
        },
      ],
      'no-useless-catch': 'off',
      'react-hooks/incompatible-library': 'off',
      'react-hooks/purity': 'off',
      'react-hooks/set-state-in-effect': 'off',
      'react-hooks/static-components': 'off',
      '@typescript-eslint/no-explicit-any': 'warn',
    },
  },
  {
    // T1.5 — raw colour literals are banned in pages and components.
    //
    // The whole reason the app shipped with two rival palettes (violet/cyan in
    // the Tailwind config, sky/indigo hardcoded in pages) is that nothing
    // stopped a hex from being typed inline. Colour must come from
    // src/styles/tokens.css via a Tailwind token.
    //
    // Currently 'warn': ~50 unmigrated pages still contain literals, and
    // failing the build today would just get the rule disabled. Flip to
    // 'error' when Phase 7 lands and the count reaches zero.
    files: ['src/pages/**/*.{ts,tsx}', 'src/components/**/*.{ts,tsx}'],
    ignores: ['src/mocks/**'],
    rules: {
      'no-restricted-syntax': [
        'warn',
        {
          selector: 'Literal[value=/#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\\b/]',
          message:
            'Raw hex colour. Use a design token instead (bg-surface, text-content-2, border-accent-line, …). See src/styles/tokens.css.',
        },
        {
          selector: 'TemplateElement[value.raw=/#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\\b/]',
          message:
            'Raw hex colour in a template literal. Use a design token instead. See src/styles/tokens.css.',
        },
        {
          selector: 'Literal[value=/\\b(?:rgb|rgba|hsl|hsla)\\s*\\(/]',
          message:
            'Raw colour function. Use a design token instead. See src/styles/tokens.css.',
        },
      ],
    },
  },
]