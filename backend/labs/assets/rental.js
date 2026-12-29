const $ = (s) => document.querySelector(s)
const el = (tag, cls, text) => {
  const n = document.createElement(tag)
  if (cls) n.className = cls
  if (text !== undefined) n.textContent = text
  return n
}

document.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()))
$('#open-filters').addEventListener('click', () => $('#filters').showModal())

function heart(home) {
#if fixed
  const h = el('button', 'heart')
  h.type = 'button'
  h.setAttribute('aria-label', `Save ${home.name}`)
#else
  const h = el('div', 'heart')
#end
  const paint = (on) => {
    h.textContent = on ? '♥' : '♡'
    h.classList.toggle('on', on)
#if fixed
    h.setAttribute('aria-pressed', on)
#end
  }
  paint(home.saved)
  h.addEventListener('click', async () => {
    const r = await fetch(`/api/saved/${home.slug}`, { method: 'POST' })
    if (r.ok) paint((await r.json()).saved)
  })
  return h
}

function card(home) {
  const li = el('li', 'card')
  const img = el('img')
  img.src = `/img/${home.slug}.svg`
  img.alt = ''
  img.width = 200
  img.height = 120
  const text = el('div')
  const h2 = el('h2')
  const a = el('a', '', home.name)
  a.href = home.url
  h2.append(a)
  text.append(h2, el('p', '', `${home.area}, sleeps ${home.sleeps}, score ${home.score}`), el('p', 'price', `€${home.price} a night`))
  li.append(img, text, heart(home))
  return li
}

function preview(home) {
  $('#pt').textContent = home.name
  const img = el('img', 'big')
  img.src = `/img/${home.slug}.svg`
  img.alt = ''
  const a = el('a', 'go', 'See this home')
  a.href = home.url
  $('#preview-body').replaceChildren(img, el('p', '', home.text), el('p', 'price', `€${home.price} a night`), a)
  $('#preview').showModal()
}

function pins(homes) {
  const order = [...homes].sort((a, b) => a.y - b.y)
  order.forEach((home, i) => {
    const b = el('button', 'pin', `€${home.price}`)
    b.type = 'button'
    b.setAttribute('aria-label', `${home.name}, €${home.price} a night`)
    b.style.left = `${home.x}%`
    b.style.top = `${home.y}%`
#if fixed
    b.addEventListener('click', () => preview(order[i]))
#else
    b.addEventListener('click', () => preview(homes[i]))
#end
    $('#map').append(b)
  })
}

async function load() {
  const r = await fetch('/api/homes' + location.search)
  const data = await r.json()
  if (data.error) {
    $('#summary').textContent = data.error
    return
  }
  const homes = data.homes
#if fixed
  if (!homes.length) {
    $('#summary').textContent = 'No homes match. Try other dates or fewer filters.'
    return
  }
#end
  const low = homes.reduce((a, b) => (a.price < b.price ? a : b)).price
  $('#summary').textContent = `${homes.length} ${homes.length === 1 ? 'home' : 'homes'}, from €${low} a night`
  $('#homes').append(...homes.map(card))
  pins(homes)
}

load()
