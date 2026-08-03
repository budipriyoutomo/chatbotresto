import "@testing-library/jest-dom/vitest";

import { afterEach, vi } from "vitest";

afterEach(() => {
  // Every test that stubs fetch gets a clean slate: a leaked stub makes the *next* test pass
  // for the wrong reason, which is worse than a failure.
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
