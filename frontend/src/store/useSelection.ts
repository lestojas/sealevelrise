/**
 * React bindings for the SelectionStore.
 *
 * `SelectionProvider` puts a single SelectionStore instance on React context so
 * the whole app shares one source of truth. `useSelection` subscribes a
 * component to that store via `useSyncExternalStore`, so any selection change
 * re-renders exactly the components that read it — no prop drilling.
 */
import React, {
  createContext,
  useContext,
  useMemo,
  useSyncExternalStore,
} from "react";
import { SelectionStore, type SelectionState } from "./selectionStore";

const SelectionContext = createContext<SelectionStore | null>(null);

export interface SelectionProviderProps {
  children: React.ReactNode;
  /** Optional pre-built store (handy for tests / seeding an initial state). */
  store?: SelectionStore;
}

export function SelectionProvider({ children, store }: SelectionProviderProps) {
  // Create one store per provider instance unless one is injected.
  const value = useMemo(() => store ?? new SelectionStore(), [store]);
  return React.createElement(SelectionContext.Provider, { value }, children);
}

/** Access the shared SelectionStore instance (throws if no provider). */
export function useSelectionStore(): SelectionStore {
  const store = useContext(SelectionContext);
  if (!store) {
    throw new Error("useSelectionStore must be used within a SelectionProvider");
  }
  return store;
}

/**
 * Subscribe to the current selection state. Returns the live `SelectionState`
 * plus the store (so callers can mutate) and the current request generation.
 */
export function useSelection(): {
  state: SelectionState;
  store: SelectionStore;
  generation: number;
} {
  const store = useSelectionStore();
  const state = useSyncExternalStore(store.subscribe, store.getState);
  const generation = useSyncExternalStore(
    store.subscribe,
    store.getGeneration
  );
  return { state, store, generation };
}
