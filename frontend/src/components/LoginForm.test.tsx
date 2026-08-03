import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";
import { clearSession, readSession } from "@/lib/api";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const LOGIN_OK = {
  data: {
    access_token: "tok-1",
    refresh_token: "ref-1",
    token_type: "bearer",
    expires_in: 3600,
    user: { id: "u1", full_name: "Andi", email: "ta@a.io", role: "tenant_admin", tenant_id: "t1" },
  },
  meta: {},
};

const ME_OK = {
  data: {
    user: { id: "u1", full_name: "Andi", email: "ta@a.io", role: "tenant_admin", tenant_id: "t1" },
    brand_ids: [],
    outlet_ids: [],
  },
  meta: {},
};

function renderForm() {
  return render(
    <AuthProvider>
      <LoginForm />
    </AuthProvider>,
  );
}

beforeEach(() => {
  clearSession();
  push.mockClear();
});

describe("LoginForm", () => {
  it("stores the session and lands the user on the dashboard", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(json(LOGIN_OK)).mockResolvedValueOnce(json(ME_OK)),
    );

    renderForm();
    await userEvent.type(screen.getByLabelText("Email"), "ta@a.io");
    await userEvent.type(screen.getByLabelText("Kata sandi"), "kata-sandi-panjang");
    await userEvent.click(screen.getByRole("button", { name: "Masuk" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/"));
    expect(readSession()?.accessToken).toBe("tok-1");
  });

  it("shows one generic message on bad credentials, as the API does (07 §3)", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          json({ error: { code: "AUTH_INVALID_CREDENTIALS", message: "invalid" } }, 401),
        ),
    );

    renderForm();
    await userEvent.type(screen.getByLabelText("Email"), "ta@a.io");
    await userEvent.type(screen.getByLabelText("Kata sandi"), "salah-sekali-panjang");
    await userEvent.click(screen.getByRole("button", { name: "Masuk" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Email atau kata sandi salah.");
    // It must not hint which half was wrong — that is the whole point of the generic 401.
    expect(alert.textContent).not.toMatch(/email tidak terdaftar|kata sandi salah untuk/i);
    expect(push).not.toHaveBeenCalled();
  });

  it("says something useful when the login throttle trips (429)", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(json({ error: { code: "RATE_LIMIT_EXCEEDED", message: "slow" } }, 429)),
    );

    renderForm();
    await userEvent.type(screen.getByLabelText("Email"), "ta@a.io");
    await userEvent.type(screen.getByLabelText("Kata sandi"), "kata-sandi-panjang");
    await userEvent.click(screen.getByRole("button", { name: "Masuk" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Terlalu banyak percobaan/);
  });

  it("never leaves a session behind after a failed attempt", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          json({ error: { code: "AUTH_INVALID_CREDENTIALS", message: "invalid" } }, 401),
        ),
    );

    renderForm();
    await userEvent.type(screen.getByLabelText("Email"), "ta@a.io");
    await userEvent.type(screen.getByLabelText("Kata sandi"), "salah-sekali-panjang");
    await userEvent.click(screen.getByRole("button", { name: "Masuk" }));

    await screen.findByRole("alert");
    expect(readSession()).toBeNull();
  });
});
