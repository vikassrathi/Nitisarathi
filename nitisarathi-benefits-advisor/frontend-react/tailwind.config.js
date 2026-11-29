/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          orange: '#E67E22',
          'orange-light': '#F5A623',
          'orange-dark': '#D35400',
        },
        text: {
          dark: '#2C3E50',
          muted: '#5D6D7E',
          light: '#95A5A6',
        },
        bg: {
          cream: '#FDF6E9',
          white: '#FFFFFF',
          light: '#F8F9FA',
        },
        border: {
          light: '#E5E5E5',
          DEFAULT: '#D5D8DC',
        },
        success: '#27AE60',
        warning: '#F39C12',
        error: '#E74C3C',
        info: '#3498DB',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        'card': '0 2px 8px rgba(0, 0, 0, 0.08)',
        'card-hover': '0 4px 12px rgba(0, 0, 0, 0.12)',
        'navbar': '0 2px 4px rgba(0, 0, 0, 0.04)',
      },
      borderRadius: {
        'xl': '12px',
        '2xl': '16px',
      }
    },
  },
  plugins: [],
}
