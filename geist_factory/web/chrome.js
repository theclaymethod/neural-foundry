import './components.js'

const root = document.documentElement
const control = document.getElementById('theme')
control.value = root.dataset.theme
export const theme = () => root.dataset.theme
export function onTheme(listener) {
  control.addEventListener('valuechange', ({ detail }) => {
    root.dataset.theme = detail.value
    localStorage.setItem('geist-foundry-theme', detail.value)
    listener(detail.value)
  })
}
