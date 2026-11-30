document.documentElement.classList.add('js')

const header = document.querySelector('[data-header]')
const menuToggle = document.querySelector('.menu-toggle')
const mobileNav = document.querySelector('.mobile-nav')
const starField = document.querySelector('.stars')
const tabs = [...document.querySelectorAll('[data-tab]')]
const panels = [...document.querySelectorAll('[data-panel]')]

if (starField) {
  const stars = document.createDocumentFragment()
  for (let index = 0; index < 58; index += 1) {
    const star = document.createElement('i')
    const size = (Math.random() * 1.8 + 0.7).toFixed(2)
    star.style.setProperty('--x', `${(Math.random() * 100).toFixed(2)}%`)
    star.style.setProperty('--y', `${(Math.random() * 78).toFixed(2)}%`)
    star.style.setProperty('--size', `${size}px`)
    star.style.setProperty('--opacity', (Math.random() * 0.55 + 0.18).toFixed(2))
    star.style.setProperty('--duration', `${(Math.random() * 4 + 3).toFixed(2)}s`)
    star.style.setProperty('--delay', `${(Math.random() * 5).toFixed(2)}s`)
    stars.appendChild(star)
  }
  starField.appendChild(stars)
}

const setMenu = open => {
  menuToggle.setAttribute('aria-expanded', String(open))
  menuToggle.setAttribute('aria-label', open ? '关闭导航' : '打开导航')
  mobileNav.classList.toggle('is-open', open)
}

menuToggle.addEventListener('click', () => {
  setMenu(menuToggle.getAttribute('aria-expanded') !== 'true')
})

mobileNav.querySelectorAll('a').forEach(link => {
  link.addEventListener('click', () => setMenu(false))
})

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false)
})

const updateHeader = () => {
  header.classList.toggle('is-scrolled', window.scrollY > 24)
}
updateHeader()
window.addEventListener('scroll', updateHeader, { passive: true })

const revealElements = document.querySelectorAll('.reveal')
if ('IntersectionObserver' in window) {
  const revealObserver = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible')
        revealObserver.unobserve(entry.target)
      }
    })
  }, { threshold: 0.12, rootMargin: '0px 0px -40px' })
  revealElements.forEach(element => revealObserver.observe(element))
} else {
  revealElements.forEach(element => element.classList.add('is-visible'))
}

function activateTab(tab) {
  const name = tab.dataset.tab
  tabs.forEach(item => {
    const active = item === tab
    item.classList.toggle('is-active', active)
    item.setAttribute('aria-selected', String(active))
    item.tabIndex = active ? 0 : -1
  })
  panels.forEach(panel => {
    panel.hidden = panel.dataset.panel !== name
  })
}

tabs.forEach((tab, index) => {
  tab.addEventListener('click', () => activateTab(tab))
  tab.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    let nextIndex = index
    if (event.key === 'ArrowRight') nextIndex = (index + 1) % tabs.length
    if (event.key === 'ArrowLeft') nextIndex = (index - 1 + tabs.length) % tabs.length
    if (event.key === 'Home') nextIndex = 0
    if (event.key === 'End') nextIndex = tabs.length - 1
    activateTab(tabs[nextIndex])
    tabs[nextIndex].focus()
  })
})

const lightbox = document.querySelector('#screenshot-lightbox')
const lightboxImage = document.querySelector('#lightbox-image')
const lightboxTitle = document.querySelector('#lightbox-title')
const lightboxClose = document.querySelector('.lightbox-close')

document.querySelectorAll('[data-lightbox]').forEach(trigger => {
  trigger.addEventListener('click', () => {
    lightboxImage.src = trigger.dataset.lightboxSrc
    lightboxImage.alt = trigger.dataset.lightboxAlt
    lightboxTitle.textContent = trigger.dataset.lightboxTitle
    lightbox.showModal()
  })
})

lightboxClose.addEventListener('click', () => lightbox.close())
lightbox.addEventListener('click', event => {
  if (event.target !== lightbox) return
  const bounds = lightbox.getBoundingClientRect()
  const outside = event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom
  if (outside) lightbox.close()
})

document.querySelectorAll('[data-year]').forEach(element => {
  element.textContent = String(new Date().getFullYear())
})
