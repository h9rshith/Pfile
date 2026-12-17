/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans Variable"', 'Plus Jakarta Sans', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['"Plus Jakarta Sans Variable"', 'Plus Jakarta Sans', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        serif: ['"Instrument Serif"', 'Georgia', 'serif'],
      },
      colors: {
        ink: {
          950: '#070D1B',
          900: '#0B1B3F',
          800: '#10234D',
          700: '#17306A',
          600: '#1F3F8A',
        },
        brand: {
          50: '#EEF4FF',
          100: '#DBE7FF',
          200: '#BFD3FF',
          300: '#93B4FF',
          400: '#608CFF',
          500: '#2F6BFF',
          600: '#2458E6',
          700: '#1B45BF',
          800: '#173A99',
          900: '#17336F',
        },
        surface: {
          light: '#F6F8FC',
          dark: '#070D1B',
          card: '#0D1628',
        },
      },
      boxShadow: {
        soft: '0 1px 2px rgba(15, 23, 42, 0.04), 0 12px 36px -16px rgba(15, 23, 42, 0.14)',
        lift: '0 2px 4px rgba(15, 23, 42, 0.04), 0 24px 60px -24px rgba(23, 48, 106, 0.32)',
        glow: '0 0 0 1px rgba(47, 107, 255, 0.18), 0 18px 50px -18px rgba(47, 107, 255, 0.55)',
        inset: 'inset 0 1px 0 rgba(255, 255, 255, 0.08)',
      },
      borderRadius: {
        '4xl': '2rem',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'float-slow': {
          '0%, 100%': { transform: 'translateY(0) rotate(var(--tw-rotate, 0deg))' },
          '50%': { transform: 'translateY(-10px) rotate(var(--tw-rotate, 0deg))' },
        },
        'pulse-ring': {
          '0%': { transform: 'scale(0.9)', opacity: '0.6' },
          '100%': { transform: 'scale(1.6)', opacity: '0' },
        },
        'bar-stripes': {
          '0%': { backgroundPosition: '0 0' },
          '100%': { backgroundPosition: '28px 0' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
      },
      animation: {
        'fade-up': 'fade-up 0.6s cubic-bezier(0.22, 1, 0.36, 1) both',
        'float-slow': 'float-slow 7s ease-in-out infinite',
        'pulse-ring': 'pulse-ring 1.8s ease-out infinite',
        'bar-stripes': 'bar-stripes 0.9s linear infinite',
        shimmer: 'shimmer 1.6s linear infinite',
      },
    },
  },
  plugins: [],
};
