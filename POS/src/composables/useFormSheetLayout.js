import { onBeforeUnmount, onMounted, ref } from "vue"

const TOUCH_SHEET_QUERY =
	"(max-width: 1023px), (max-width: 1024px) and (pointer: coarse)"

export function useFormSheetLayout() {
	const query = globalThis.matchMedia?.(TOUCH_SHEET_QUERY)
	const matches = ref(Boolean(query?.matches))

	const sync = () => {
		matches.value = Boolean(query?.matches)
	}

	onMounted(() => query?.addEventListener?.("change", sync))
	onBeforeUnmount(() => query?.removeEventListener?.("change", sync))

	return matches
}
