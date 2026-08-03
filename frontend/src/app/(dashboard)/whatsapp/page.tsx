"use client";

/**
 * E7-S4 — register a number, show its pairing QR, watch the status.
 *
 * "Real-time" here is polling, not a socket: the backend has no push channel, and a 10s poll
 * is enough to watch a QR being scanned. The interval only runs while a QR is on screen, so an
 * idle tab is not hammering the API.
 *
 * Registering, pairing, and deleting are SA/TA only — moving a number rewrites the
 * phone→tenant mapping (14 §4). Other roles get the list read-only.
 */

import Image from "next/image";
import { useEffect, useState } from "react";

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
import { canManageWhatsapp } from "@/lib/permissions";
import {
  deleteWhatsappInstance,
  listOutlets,
  listWhatsappInstances,
  pairWhatsappInstance,
  registerWhatsappInstance,
} from "@/lib/resourceService";
import type { Outlet, WhatsappInstance } from "@/types/api";

const POLL_MS = 10_000;

const STATUS_LABELS: Record<string, string> = {
  connected: "Tersambung",
  disconnected: "Terputus",
  pairing: "Menunggu scan",
};

export default function WhatsappPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const mayManage = role ? canManageWhatsapp(role) : false;

  const instances = useApiList<WhatsappInstance>(() => listWhatsappInstances(), [role]);
  const outlets = useApiList<Outlet>(() => listOutlets(), [role]);

  const [outletId, setOutletId] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [qr, setQr] = useState<{ instanceId: string; image: string } | null>(null);

  // Poll only while a QR is showing: that is the one moment the status actually changes
  // without the operator doing anything in this tab.
  useEffect(() => {
    if (!qr) return;
    const timer = setInterval(() => instances.reload(), POLL_MS);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qr]);

  async function onRegister(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      await registerWhatsappInstance({ outlet_id: outletId, phone_number: phone });
      setPhone("");
      instances.reload();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Gagal mendaftarkan nomor.");
    } finally {
      setPending(false);
    }
  }

  async function onPair(instance: WhatsappInstance) {
    setError(null);
    try {
      const { data } = await pairWhatsappInstance(instance.id);
      setQr({ instanceId: instance.id, image: data.qr_base64 });
      instances.reload();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Gagal meminta QR.");
    }
  }

  async function onDelete(instance: WhatsappInstance) {
    setError(null);
    try {
      await deleteWhatsappInstance(instance.id);
      if (qr?.instanceId === instance.id) setQr(null);
      instances.reload();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Gagal menghapus nomor.");
    }
  }

  const outletName = (id: string) => outlets.items.find((o) => o.id === id)?.name ?? id;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Nomor WhatsApp</h1>

      {mayManage ? (
        <form
          onSubmit={onRegister}
          className="flex flex-wrap items-end gap-3 rounded-lg border p-4"
        >
          <div className="space-y-2">
            <Label htmlFor="wa-outlet">Outlet</Label>
            <select
              id="wa-outlet"
              className="h-9 rounded-md border bg-transparent px-3 text-sm"
              value={outletId}
              onChange={(e) => setOutletId(e.target.value)}
              required
            >
              <option value="">Pilih outlet…</option>
              {outlets.items.map((outlet) => (
                <option key={outlet.id} value={outlet.id}>
                  {outlet.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="wa-phone">Nomor</Label>
            <Input
              id="wa-phone"
              inputMode="tel"
              placeholder="6281…"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
          </div>
          <Button type="submit" disabled={pending}>
            {pending ? "Mendaftarkan…" : "Daftarkan nomor"}
          </Button>
        </form>
      ) : null}

      {error ? (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      ) : null}

      {qr ? (
        <div className="space-y-2 rounded-lg border p-4">
          <p className="text-sm font-medium">Pindai QR ini dari WhatsApp outlet</p>
          <p className="text-sm text-muted-foreground">
            WhatsApp → Perangkat tertaut → Tautkan perangkat. Status di tabel akan berubah
            sendiri setelah terpindai.
          </p>
          <Image
            src={`data:image/png;base64,${qr.image}`}
            alt="Kode QR pairing WhatsApp"
            width={240}
            height={240}
            unoptimized
          />
        </div>
      ) : null}

      <DataState
        loading={instances.loading}
        error={instances.error}
        empty={instances.items.length === 0}
        emptyLabel="Belum ada nomor terdaftar."
      />
      {!instances.loading && !instances.error && instances.items.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Outlet</TableHead>
              <TableHead>Nomor</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="sr-only">Aksi</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {instances.items.map((instance) => (
              <TableRow key={instance.id}>
                <TableCell>{outletName(instance.outlet_id)}</TableCell>
                <TableCell className="text-muted-foreground">{instance.phone_number}</TableCell>
                <TableCell>
                  <Badge variant={instance.status === "connected" ? "default" : "secondary"}>
                    {STATUS_LABELS[instance.status] ?? instance.status}
                  </Badge>
                </TableCell>
                <TableCell className="space-x-2 text-right">
                  {mayManage ? (
                    <>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void onPair(instance)}
                        aria-label={`Tampilkan QR ${instance.phone_number}`}
                      >
                        Pairing
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void onDelete(instance)}
                        aria-label={`Hapus ${instance.phone_number}`}
                      >
                        Hapus
                      </Button>
                    </>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
