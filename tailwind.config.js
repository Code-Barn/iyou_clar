/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    './templates/**/*.html',
    './apps/**/*.html',
    './apps/**/*.py',
    './static/**/*.js',
    './apps/**/static/**/*.js',
  ],
  theme: {
    extend: {
      colors: {
        onyx: '#0B0F19',
        emerald: {
          50: '#ECFDF5',
          100: '#D1FAE5',
          200: '#A7F3D0',
          300: '#6EE7B7',
          400: '#34D399',
          500: '#10B981',
          600: '#059669',
          700: '#047857',
          800: '#065F46',
          900: '#064E3B',
          950: '#022C22',
        },
      },
    },
  },
  plugins: [],
}
