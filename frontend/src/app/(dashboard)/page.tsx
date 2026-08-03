"use client";

import Link from "next/link";

import { useAuth } from "@/components/AuthProvider";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { navigationFor } from "@/lib/permissions";

const BLURBS: Record<string, string> = {
  "/brands": "Brand dalam tenant ini.",
  "/outlets": "Outlet, jam buka, dan kontaknya.",
  "/catalog": "Menu, FAQ, dan promo — level brand maupun lokal outlet.",
  "/whatsapp": "Daftarkan dan pantau nomor WhatsApp outlet.",
  "/conversations": "Baca percakapan pelanggan (hanya baca).",
  "/users": "Pengguna tenant dan cakupan aksesnya.",
};

export default function DashboardHome() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Halo, {user.user.full_name}</h1>
        <p className="text-sm text-muted-foreground">
          Berikut yang bisa Anda kelola dengan peran Anda.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {navigationFor(user.user.role).map((item) => (
          <Link key={item.href} href={item.href} className="block">
            <Card className="h-full transition-colors hover:bg-muted/50">
              <CardHeader>
                <CardTitle className="text-base">{item.label}</CardTitle>
                <CardDescription>{BLURBS[item.href]}</CardDescription>
              </CardHeader>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
