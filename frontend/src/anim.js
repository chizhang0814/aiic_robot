import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)

export const reducedMotion = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

// 元素进场：淡入上移
export function reveal(el) {
  if (!el || reducedMotion()) return
  gsap.killTweensOf(el)
  gsap.from(el, { opacity: 0, y: 8, duration: 0.3, ease: 'power2.out' })
}

// 数字滚动到 to
export function countUp(el, to) {
  if (!el) return
  if (reducedMotion()) { el.textContent = String(to); return }
  const obj = { v: 0 }
  gsap.to(obj, { v: to, duration: 0.9, ease: 'power2.out',
    onUpdate: () => { el.textContent = String(Math.round(obj.v)) } })
}

// 幕进场：滚动到该幕时，子元素 stagger 淡入上移（reduced-motion 直接到位）
export function actReveal(sectionEl) {
  if (!sectionEl) return undefined
  const items = sectionEl.querySelectorAll('[data-reveal]')
  if (reducedMotion()) { gsap.set(items, { opacity: 1, y: 0 }); return undefined }
  gsap.set(items, { opacity: 0, y: 16 })
  return ScrollTrigger.create({
    trigger: sectionEl, start: 'top 70%',
    onEnter: () => gsap.to(items, { opacity: 1, y: 0, duration: 0.5,
      stagger: 0.08, ease: 'power2.out' }),
  })
}
