import './components.js'

const root = document.documentElement
const control = document.getElementById('theme')
control.pressed = root.dataset.theme === 'dark'
export const theme = () => root.dataset.theme
export function onTheme(listener) {
  control.addEventListener('pressedchange', ({ detail }) => {
    root.dataset.theme = detail.value ? 'dark' : 'light'
    localStorage.setItem('geist-foundry-theme', root.dataset.theme)
    listener(root.dataset.theme)
  })
}
