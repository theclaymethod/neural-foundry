// Loaded as a blocking script so the ground is right before first paint.
document.documentElement.dataset.theme =
  localStorage.getItem('geist-foundry-theme') ||
  (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
