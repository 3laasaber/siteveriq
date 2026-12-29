document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('[data-vote]')
  if (!b) return
  const post = b.closest('[data-post]')
  const r = await fetch(`/api/vote/${post.dataset.post}`, { method: 'POST', body: new URLSearchParams({ way: b.dataset.vote }) })
  if (r.status === 401) {
    location.href = '/signin?next=' + encodeURIComponent(location.pathname + location.search)
    return
  }
  if (!r.ok) return
  const data = await r.json()
  post.querySelector('.n').textContent = data.score
  post.querySelector('[data-vote=up]').setAttribute('aria-pressed', data.mine > 0)
  post.querySelector('[data-vote=down]').setAttribute('aria-pressed', data.mine < 0)
})

document.querySelector('#read-all')?.addEventListener('click', async (ev) => {
  const r = await fetch('/api/notifications/read', { method: 'POST' })
  if (!r.ok) return
  document.querySelector('#badge').hidden = true
  document.querySelectorAll('.notes .new').forEach((li) => {
    li.classList.remove('new')
    li.querySelector('.dot').remove()
  })
  document.querySelector('#read-note').textContent = 'All notifications are marked as read.'
  ev.target.remove()
})
