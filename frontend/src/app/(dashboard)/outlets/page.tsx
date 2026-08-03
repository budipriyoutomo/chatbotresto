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
import { createOutlet, listBrands, listOutlets, updateOutlet } from "@/lib/resourceService";
import type { Brand, Outlet } from "@/types/api";

export default function OutletsPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const outlets = useApiList<Outlet>(() => listOutlets(), [role]);
  // An outlet_manager cannot read brands at all (15 §2), so do not even ask.
  const brands = useApiList<Brand>(
    () => (role === "outlet_manager" ? Promise.resolve({ data: [], meta: {} }) : listBrands()),
    [role],
  );

  const canCreate = role === "super_admin" || role === "tenant_admin";
  // 15 §2 "U terbatas": an outlet manager keeps their own outlet's phone current, nothing else.
  const canEditPhone = canCreate || role === "outlet_manager";

  const [brandId, setBrandId] = useState("");
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    setPending(true);
    try {
      await createOutlet({ brand_id: brandId, name, slug });
      setName("");
      setSlug("");
      outlets.reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal menyimpan outlet.");
    } finally {
      setPending(false);
    }
  }

  async function onPhoneBlur(outlet: Outlet, phone: string) {
    if (phone === (outlet.phone ?? "")) return;
    try {
      await updateOutlet(outlet.id, { phone });
      outlets.reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal memperbarui telepon.");
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Outlet</h1>

      {canCreate ? (
        <form onSubmit={onCreate} className="flex flex-wrap items-end gap-3 rounded-lg border p-4">
          <div className="space-y-2">
            <Label htmlFor="outlet-brand">Brand</Label>
            <select
              id="outlet-brand"
              className="h-9 rounded-md border bg-transparent px-3 text-sm"
              value={brandId}
              onChange={(e) => setBrandId(e.target.value)}
              required
            >
              <option value="">Pilih brand…</option>
              {brands.items.map((brand) => (
                <option key={brand.id} value={brand.id}>
                  {brand.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="outlet-name">Nama</Label>
            <Input
              id="outlet-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="outlet-slug">Slug</Label>
            <Input
              id="outlet-slug"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              required
            />
          </div>
          <Button type="submit" disabled={pending}>
            {pending ? "Menyimpan…" : "Tambah outlet"}
          </Button>
        </form>
      ) : null}

      {formError ? (
        <p role="alert" className="text-sm text-red-600">
          {formError}
        </p>
      ) : null}

      <DataState
        loading={outlets.loading}
        error={outlets.error}
        empty={outlets.items.length === 0}
        emptyLabel="Belum ada outlet."
      />
      {!outlets.loading && !outlets.error && outlets.items.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nama</TableHead>
              <TableHead>Timezone</TableHead>
              <TableHead>Telepon</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {outlets.items.map((outlet) => (
              <TableRow key={outlet.id}>
                <TableCell>{outlet.name}</TableCell>
                <TableCell className="text-muted-foreground">{outlet.timezone}</TableCell>
                <TableCell>
                  {canEditPhone ? (
                    <Input
                      aria-label={`Telepon ${outlet.name}`}
                      defaultValue={outlet.phone ?? ""}
                      onBlur={(e) => void onPhoneBlur(outlet, e.target.value)}
                      className="h-8 max-w-[12rem]"
                    />
                  ) : (
                    (outlet.phone ?? "—")
                  )}
                </TableCell>
                <TableCell>{outlet.status}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
