import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CatalogPage from "@/app/(dashboard)/catalog/page";
import { AuthProvider } from "@/components/AuthProvider";
import { clearSession, storeSession } from "@/lib/api";
import type { Role } from "@/types/auth";

const BRAND = { id: "b1", tenant_id: "t1", name: "Kopi Kita", slug: "kopi", description: null, status: "active" };
const OUTLET = {
  id: "o1",
  tenant_id: "t1",
  brand_id: "b1",
  name: "Sudirman",
  slug: "sudirman",
  address: null,
  city: null,
  phone: null,
  timezone: "Asia/Jakarta",
  status: "active",
  opening_hours: {},
};
const BRAND_ROW = {
  id: "m1",
  brand_id: "b1",
  outlet_id: null,
  name: "Es Kopi Susu",
  category: null,
  description: null,
  price: "24000.00",
  currency: "IDR",
  is_available: true,
};
const OUTLET_ROW = { ...BRAND_ROW, id: "m2", outlet_id: "o1", name: "Kopi Lokal" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Routes each call by URL so the page's three parallel loads all resolve correctly. */
function stubApi(role: Role, overrides: Record<string, () => Response> = {}) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    void init;
    const path = new URL(url).pathname;
    for (const [fragment, make] of Object.entries(overrides)) {
      if (path.includes(fragment)) return make();
    }
    if (path.endsWith("/auth/me")) {
      return json({
        data: {
          user: { id: "u1", full_name: "Andi", email: "x@a.io", role, tenant_id: "t1" },
          brand_ids: [],
          outlet_ids: role === "outlet_manager" ? ["o1"] : [],
        },
        meta: {},
      });
    }
    if (path.endsWith("/brands")) return json({ data: [BRAND], meta: {} });
    if (path.endsWith("/outlets")) return json({ data: [OUTLET], meta: {} });
    if (path.endsWith("/menus")) return json({ data: [BRAND_ROW, OUTLET_ROW], meta: {} });
    return json({ data: null, meta: {} });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function renderAs(role: Role, overrides?: Record<string, () => Response>) {
  storeSession({ accessToken: "tok", refreshToken: "ref" });
  const fetchMock = stubApi(role, overrides);
  render(
    <AuthProvider>
      <CatalogPage />
    </AuthProvider>,
  );
  await screen.findByText("Es Kopi Susu");
  return fetchMock;
}

beforeEach(() => clearSession());

describe("CatalogPage", () => {
  it("marks which rows are brand-wide and which belong to one outlet (14 §5)", async () => {
    await renderAs("tenant_admin");

    // Scoped to the table: "Sudirman" is also an option in the form's outlet picker.
    const table = within(screen.getByRole("table"));
    expect(table.getByText("Semua outlet")).toBeInTheDocument();
    expect(table.getByText("Sudirman")).toBeInTheDocument();
  });

  it("does not offer an outlet manager the brand-wide option (E3-S4)", async () => {
    await renderAs("outlet_manager");

    const scope = screen.getByLabelText("Berlaku untuk");
    expect(scope).not.toHaveTextContent("Semua outlet brand");
    expect(scope).toHaveTextContent("Sudirman");
  });

  it("offers a tenant admin the brand-wide option", async () => {
    await renderAs("tenant_admin");

    expect(screen.getByLabelText("Berlaku untuk")).toHaveTextContent("Semua outlet brand");
  });

  it("sends outlet_id null for a brand-wide row", async () => {
    const fetchMock = await renderAs("tenant_admin");

    await userEvent.selectOptions(screen.getByLabelText("Brand"), "b1");
    await userEvent.type(screen.getByLabelText("Nama"), "Teh Manis");
    await userEvent.type(screen.getByLabelText("Harga"), "12000");
    await userEvent.click(screen.getByRole("button", { name: "Tambah menu" }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
      expect(post).toBeDefined();
      expect(JSON.parse(post![1]!.body as string)).toMatchObject({
        brand_id: "b1",
        outlet_id: null,
        name: "Teh Manis",
      });
    });
  });

  it("shows the API's own message when a write is rejected, without inventing one", async () => {
    await renderAs("tenant_admin", {
      "/menus": () => json({ data: [BRAND_ROW, OUTLET_ROW], meta: {} }),
    });

    // Now make the next POST fail with a domain error the API worded itself.
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST") {
          return json(
            { error: { code: "VALIDATION_ERROR", message: "Harga tidak boleh negatif" } },
            400,
          );
        }
        const path = new URL(url).pathname;
        if (path.endsWith("/menus")) return json({ data: [BRAND_ROW], meta: {} });
        return json({ data: [], meta: {} });
      }),
    );

    await userEvent.selectOptions(screen.getByLabelText("Brand"), "b1");
    await userEvent.type(screen.getByLabelText("Nama"), "X");
    await userEvent.type(screen.getByLabelText("Harga"), "-1");
    await userEvent.click(screen.getByRole("button", { name: "Tambah menu" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Harga tidak boleh negatif");
  });

  it("surfaces a failed list instead of rendering an empty table as if it were empty", async () => {
    storeSession({ accessToken: "tok", refreshToken: "ref" });
    stubApi("tenant_admin", {
      "/menus": () => json({ error: { code: "INTERNAL_ERROR", message: "Server bermasalah" } }, 500),
    });

    render(
      <AuthProvider>
        <CatalogPage />
      </AuthProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Server bermasalah");
    expect(screen.queryByText("Belum ada menu.")).not.toBeInTheDocument();
  });
});
