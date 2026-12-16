/** Shared vitest setup: jsdom APIs antd needs. */
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;

// rc-virtual-list (antd dropdowns) calls scroll APIs jsdom lacks, and
// retrying them can spin the event loop — stub them out.
Element.prototype.scrollIntoView = () => {};
window.scrollTo = () => {};
Element.prototype.scrollTo = function scrollTo() {};

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});
