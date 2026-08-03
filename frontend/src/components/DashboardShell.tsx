"use client";

/**
 * Frame for every signed-in screen: the role-filtered nav, and the redirect to /login.
 *
 * The redirect is convenience, not security. Anyone can render this tree with devtools; what
 * actually stops them is that every request carries a token the server checks (AGENTS §8).
 */

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Button } from "@/components/ui/button";
import { navigationFor, ROLE_LABELS } from "@/lib/permissions";

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const { user, status, signOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);

  if (status === "loading") {
    return <p className="p-8 text-sm text-muted-foreground">Memuat…</p>;
  }
  if (status === "anonymous" || !user) {
    // The effect above is already navigating; rendering nothing avoids a flash of the shell.
    return null;
  }

  const items = navigationFor(user.user.role);

  return (
    <div className="flex min-h-full flex-col">
      <header className="border-b">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
          <Link href="/" className="font-semibold">
            Resto Bot
          </Link>
          <nav aria-label="Menu utama" className="flex flex-wrap gap-1">
            {items.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`rounded-md px-3 py-1.5 text-sm ${
                    active ? "bg-muted font-medium" : "text-muted-foreground hover:bg-muted"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-muted-foreground">
              {user.user.full_name} · {ROLE_LABELS[user.user.role]}
            </span>
            <Button variant="outline" size="sm" onClick={signOut}>
              Keluar
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{children}</main>
    </div>
  );
}
