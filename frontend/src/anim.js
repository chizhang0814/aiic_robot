import { gsap } from 'gsap'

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
