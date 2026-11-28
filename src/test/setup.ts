import "@testing-library/jest-dom";
import { configure } from "@testing-library/dom";

// Consultas e renderizações em CI/Windows compartilhado podem ultrapassar 1s.
configure({ asyncUtilTimeout: 10000 });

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
    dispatchEvent: () => {},
  }),
});
