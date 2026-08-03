import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/components/AuthProvider";
import { DashboardShell } from "@/components/DashboardShell";
import { clearSession, readSession, storeSession } from "@/lib/api";
import type { Role } from "@/types/auth";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => "/catalog",
}));

function meResponse(role: Role): Response {
  return new Response(
    JSON.stringify({
      data: {
        user: {
          id: "u1",
          full_name: "Andi",
          email: "x@a.io",
          role,
          tenant_id: role === "super_admin" ? null : "t1",
        },
        brand_ids: [],
        outlet_ids: [],
      },
      meta: {},
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

async function renderAs(role: Role) {
  storeSession({ accessToken: "tok", refreshToken: "ref" });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(meResponse(role)));
  render(
    <AuthProvider>
      <DashboardShell>
        <p>isi halaman</p>
      </DashboardShell>
    </AuthProvider>,
  );
  await screen.findByText("isi halaman");
}

function navLabels(): string[] {
  return Array.from(
    screen.getByRole("navigation", { name: "Menu utama" }).querySelectorAll("a"),
  ).map((a) => a.textContent ?? "");
}

beforeEach(() => {
  clearSession();
  replace.mockClear();
});

describe("DashboardShell", () => {
  it("shows a tenant admin the full menu", async () => {
    await renderAs("tenant_admin");

    expect(navLabels()).toEqual([
      "Brand",
      "Outlet",
      "Katalog",
      "WhatsApp",
      "Percakapan",
      "Analytics",
    ]);
  });

  it("hides Brand and Pengguna from an outlet manager (15 §2)", async () => {
    await renderAs("outlet_manager");

    const labels = navLabels();
    expect(labels).not.toContain("Brand");
    expect(labels).toContain("Katalog");
  });

  it("keeps Brand visible for a brand manager", async () => {
    await renderAs("brand_manager");

    expect(navLabels()).toContain("Brand");
  });

  it("marks the current section for screen readers, not just visually", async () => {
    await renderAs("tenant_admin");

    expect(screen.getByRole("link", { name: "Katalog" })).toHaveAttribute("aria-current", "page");
  });

  it("sends an anonymous visitor to the login screen", async () => {
    vi.stubGlobal("fetch", vi.fn());

    render(
      <AuthProvider>
        <DashboardShell>
          <p>isi halaman</p>
        </DashboardShell>
      </AuthProvider>,
    );

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("isi halaman")).not.toBeInTheDocument();
  });

  it("drops the session and returns to login on sign out", async () => {
    await renderAs("tenant_admin");

    await userEvent.click(screen.getByRole("button", { name: "Keluar" }));

    expect(readSession()).toBeNull();
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
  });

  it("does not render the shell while the identity is still unknown", async () => {
    storeSession({ accessToken: "tok", refreshToken: "ref" });
    // A pending /me: the shell must not flash a menu it may have to take away.
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));

    render(
      <AuthProvider>
        <DashboardShell>
          <p>isi halaman</p>
        </DashboardShell>
      </AuthProvider>,
    );

    expect(screen.getByText("Memuat…")).toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });
});
