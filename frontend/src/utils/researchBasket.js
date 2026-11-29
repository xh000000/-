import { computed, reactive } from 'vue';
import { user } from '../store/session';

const baskets = reactive(new Map());
const MAX_ITEMS = 30;

export function useResearchBasket() {
  const key = computed(() => user.value?.id ? 'research.basket.' + user.value.id : '');
  const entries = computed(() => {
    if (!key.value) return [];
    if (!baskets.has(key.value)) {
      try {
        const saved = JSON.parse(sessionStorage.getItem(key.value));
        return Array.isArray(saved) ? saved : [];
      } catch {
        return [];
      }
    }
    return baskets.get(key.value);
  });
  function replace(next) {
    if (!key.value) throw new Error('请登录后使用素材篮');
    sessionStorage.setItem(key.value, JSON.stringify(next));
    baskets.set(key.value, next);
  }
  function add(kind, snapshots) {
    const next = [...entries.value];
    const known = new Set(next.map(item => JSON.stringify(item.snapshot)));
    for (const snapshot of snapshots) {
      const serialized = JSON.stringify(snapshot);
      if (known.has(serialized)) continue;
      known.add(serialized);
      next.push({ id: crypto.randomUUID(), kind, snapshot });
    }
    const added = next.length - entries.value.length;
    if (next.length > MAX_ITEMS) throw new Error('素材篮最多保存 30 项，请先移除部分素材');
    if (added) replace(next);
    return added;
  }
  function remove(id) {
    replace(entries.value.filter(item => item.id !== id));
  }
  function move(id, offset) {
    const next = [...entries.value];
    const index = next.findIndex(item => item.id === id);
    const target = index + offset;
    if (index < 0 || target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    replace(next);
  }
  return { entries, add, remove, move };
}
