// Vitest global test setup: adds jest-dom matchers (e.g. toBeInTheDocument).
import "@testing-library/jest-dom/vitest";

// jsdom has no ResizeObserver, which Recharts' ResponsiveContainer relies on.
// Provide a minimal no-op polyfill so charts can mount in the test environment.
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (!("ResizeObserver" in globalThis)) {
  (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver =
    ResizeObserverMock;
}
