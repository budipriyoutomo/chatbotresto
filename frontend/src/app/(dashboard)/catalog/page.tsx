"use client";

/**
 * E7-S3 — menu management.
 *
 * The one rule this screen has to make visible is the brand/outlet split (14 §5, E3-S4): a row
 * with no outlet is the brand-wide default every outlet inherits; a row with an outlet is that
 * outlet's local override. An outlet manager may write only the latter, so the form defaults
 * to their own outlet and the brand-wide option is not offered to them.
 *
 * Validation is not duplicated here. The API owns the rules (price scale, currency, slug), and
 * a second copy in the browser is how the two quietly diverge — so errors are shown as the API
 * words them (07 §4).
 */

import { useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { DataState } from "@/components/DataState";
import { Badge } from "@/components/ui/badge";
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
import { canWriteBrandCatalog } from "@/lib/permissions";
import {
  createMenu,
  deleteMenu,
  listBrands,
  listMenus,
  listOutlets,
  updateMenu,
} from "@/lib/resourceService";
import type { Brand, MenuItem, Outlet } from "@/types/api";

const BRAND_LEVEL = "__brand__";

export default function CatalogPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");

  const menus = useApiList<MenuItem>(() => listMenus({ q: query }), [role, query]);
  const brands = useApiList<Brand>(
    () => (role === "outlet_manager" ? Promise.resolve({ data: [], meta: {} }) : listBrands()),
    [role],
  );
  const outlets = useApiList<Outlet>(() => listOutlets(), [role]);

  const [brandId, setBrandId] = useState("");
  const [scope, setScope] = useState<string>(BRAND_LEVEL);
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const mayWriteBrandRows = role ? canWriteBrandCatalog(role) : false;
  // An outlet manager has no brand list to choose from, so the brand comes from their outlet.
  const effectiveBrandId =
    role === "outlet_manager"
      ? (outlets.items.find((o) => o.id === scope)?.brand_id ?? "")
      : brandId;

  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    setPending(true);
    try {
      await createMenu({
        brand_id: effectiveBrandId,
        outlet_id: scope === BRAND_LEVEL ? null : scope,
        name,
        price,
      });
      setName("");
      setPrice("");
      menus.reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal menyimpan menu.");
    } finally {
      setPending(false);
    }
  }

  async function toggleAvailability(item: MenuItem) {
    try {
      await updateMenu(item.id, { is_available: !item.is_available });
      menus.reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal memperbarui menu.");
    }
  }

  async function onDelete(item: MenuItem) {
    try {
      await deleteMenu(item.id);
      menus.reload();
    } catch (cause) {
      setFormError(cause instanceof ApiError ? cause.message : "Gagal menghapus menu.");
    }
  }

  const outletName = (id: string | null) =>
    id === null ? null : (outlets.items.find((o) => o.id === id)?.name ?? id);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Katalog menu</h1>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(search);
        }}
        className="flex gap-2"
        role="search"
      >
        <Input
          aria-label="Cari menu"
          placeholder="Cari nama menu…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="max-w-xs"
        />
        <Button type="submit" variant="outline">
          Cari
        </Button>
      </form>

      <form onSubmit={onCreate} className="flex flex-wrap items-end gap-3 rounded-lg border p-4">
        {role !== "outlet_manager" ? (
          <div className="space-y-2">
            <Label htmlFor="menu-brand">Brand</Label>
            <select
              id="menu-brand"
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
        ) : null}

        <div className="space-y-2">
          <Label htmlFor="menu-scope">Berlaku untuk</Label>
          <select
            id="menu-scope"
            className="h-9 rounded-md border bg-transparent px-3 text-sm"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            {mayWriteBrandRows ? <option value={BRAND_LEVEL}>Semua outlet brand</option> : null}
            {outlets.items.map((outlet) => (
              <option key={outlet.id} value={outlet.id}>
                {outlet.name}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-2">
          <Label htmlFor="menu-name">Nama</Label>
          <Input id="menu-name" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="menu-price">Harga</Label>
          <Input
            id="menu-price"
            inputMode="decimal"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            required
          />
        </div>
        <Button type="submit" disabled={pending}>
          {pending ? "Menyimpan…" : "Tambah menu"}
        </Button>
        {formError ? (
          <p role="alert" className="w-full text-sm text-red-600">
            {formError}
          </p>
        ) : null}
      </form>

      <DataState
        loading={menus.loading}
        error={menus.error}
        empty={menus.items.length === 0}
        emptyLabel="Belum ada menu."
      />
      {!menus.loading && !menus.error && menus.items.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nama</TableHead>
              <TableHead>Berlaku untuk</TableHead>
              <TableHead>Harga</TableHead>
              <TableHead>Ketersediaan</TableHead>
              <TableHead className="sr-only">Aksi</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {menus.items.map((item) => (
              <TableRow key={item.id}>
                <TableCell>{item.name}</TableCell>
                <TableCell>
                  {item.outlet_id === null ? (
                    <Badge variant="secondary">Semua outlet</Badge>
                  ) : (
                    <Badge>{outletName(item.outlet_id)}</Badge>
                  )}
                </TableCell>
                <TableCell>
                  {item.currency} {item.price}
                </TableCell>
                <TableCell>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void toggleAvailability(item)}
                    aria-label={`Ubah ketersediaan ${item.name}`}
                  >
                    {item.is_available ? "Tersedia" : "Habis"}
                  </Button>
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void onDelete(item)}
                    aria-label={`Hapus ${item.name}`}
                  >
                    Hapus
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
