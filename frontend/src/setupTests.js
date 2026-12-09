// Jest (CRA runs this before every test file). jsdom has no matchMedia, ResizeObserver or IntersectionObserver; the
// motion components (components/ui/motion, P21 H1) feature-test them, but stubs keep their effects quiet in tests.
import "@testing-library/jest-dom";

if (typeof window !== "undefined") {
  if (!window.matchMedia) {
    window.matchMedia = (query) => ({
      matches: false, media: query, onchange: null,
      addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent() { return false; },
    });
  }
  class Observer { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } }
  if (!window.ResizeObserver) window.ResizeObserver = Observer;
  if (!window.IntersectionObserver) window.IntersectionObserver = Observer;
  if (!Element.prototype.scrollIntoView) Element.prototype.scrollIntoView = () => {};
}
