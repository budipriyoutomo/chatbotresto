"use client";

import { useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { DataState } from "@/components/DataState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useApiList } from "@/hooks/useApiList";
import { ApiError } from "@/lib/api";
import { createBrand, listBrands } from "@/lib/resourceService";
import type { Brand } from "@/types/api";

export default function BrandsPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const tenantId = user?.user.tenant_id ?? null;
  const { items, error, loading, reload } = useApiList<Brand>(() => listBrands(), [role]);

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // A super_admin has no tenant of their own, so there is nothing to create *into* from this
  // screen; picking a tenant is a platform-ops flow that Sprint 6 does not cover.
  const canCreate = role === "tenant_admin" && tenantId !== null;

  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!tenantId) return;
    setFormError(null);
    setPending(true);
    try {
      await createBrand({ tenant_id: tenantId, name, slug });
      setName("");
      setSlug("");
      reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal menyimpan brand.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Brand</h1>

      {canCreate ? (
        <form onSubmit={onCreate} className="flex flex-wrap items-end gap-3 rounded-lg border p-4">
          <div className="space-y-2">
            <Label htmlFor="brand-name">Nama</Label>
            <Input
              id="brand-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="brand-slug">Slug</Label>
            <Input
              id="brand-slug"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              required
            />
          </div>
          <Button type="submit" disabled={pending}>
            {pending ? "Menyimpan…" : "Tambah brand"}
          </Button>
          {formError ? (
            <p role="alert" className="w-full text-sm text-red-600">
              {formError}
            </p>
          ) : null}
        </form>
      ) : null}

      <DataState
        loading={loading}
        error={error}
        empty={items.length === 0}
        emptyLabel="Belum ada brand."
      />
      {!loading && !error && items.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nama</TableHead>
              <TableHead>Slug</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((brand) => (
              <TableRow key={brand.id}>
                <TableCell>{brand.name}</TableCell>
                <TableCell className="text-muted-foreground">{brand.slug}</TableCell>
                <TableCell>{brand.status}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
