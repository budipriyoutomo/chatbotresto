import { describe, expect, it } from "vitest";

import { canWriteBrandCatalog, navigationFor, NAV_ITEMS } from "@/lib/permissions";
import type { Role } from "@/types/auth";

const ROLES: Role[] = ["super_admin", "tenant_admin", "brand_manager", "outlet_manager"];

function hrefsFor(role: Role): string[] {
  return navigationFor(role).map((item) => item.href);
}

describe("navigationFor", () => {
  it("shows a tenant admin everything they administer", () => {
    expect(hrefsFor("tenant_admin")).toEqual([
      "/brands",
      "/outlets",
      "/catalog",
      "/whatsapp",
      "/conversations",
      "/analytics",
    ]);
  });

  it("hides brands and user administration from an outlet manager (15 §2)", () => {
    const hrefs = hrefsFor("outlet_manager");

    expect(hrefs).not.toContain("/brands");
    expect(hrefs).toContain("/catalog");
    expect(hrefs).toContain("/conversations");
  });

  it("keeps brands readable for a brand manager", () => {
    expect(hrefsFor("brand_manager")).toContain("/brands");
  });

  it("gives every role at least one place to land after login", () => {
    for (const role of ROLES) {
      expect(navigationFor(role).length).toBeGreaterThan(0);
    }
  });

  it("never invents a destination outside the declared nav table", () => {
    const known = new Set(NAV_ITEMS.map((item) => item.href));

    for (const role of ROLES) {
      for (const href of hrefsFor(role)) expect(known.has(href)).toBe(true);
    }
  });
});

describe("canWriteBrandCatalog", () => {
  it("matches 15 §2: an outlet manager may read brand rows but not write them", () => {
    expect(canWriteBrandCatalog("super_admin")).toBe(true);
    expect(canWriteBrandCatalog("tenant_admin")).toBe(true);
    expect(canWriteBrandCatalog("brand_manager")).toBe(true);
    expect(canWriteBrandCatalog("outlet_manager")).toBe(false);
  });
});
