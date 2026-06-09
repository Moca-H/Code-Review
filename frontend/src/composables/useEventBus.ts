import { onMounted, onUnmounted } from 'vue'

/**
 * Subscribe to a custom event pushed from the Python backend via
 * ``window.dispatchEvent(new CustomEvent('py:<event>', { detail }))``.
 *
 * Auto-cleans on component unmount.
 */
export function useEventBus<T>(event: string, handler: (data: T) => void): void {
  const listener = (e: Event) => handler((e as CustomEvent<T>).detail)
  onMounted(() => window.addEventListener(`py:${event}`, listener))
  onUnmounted(() => window.removeEventListener(`py:${event}`, listener))
}
