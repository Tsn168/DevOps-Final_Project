import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// The default 1000 ms is too tight under CI load (Jenkins runs 13 jsdom
// environments in parallel; one page test timed out on the server). Raising the
// global async timeout keeps findBy*/waitFor deterministic without slowing fast
// tests, which resolve as soon as the element appears.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
