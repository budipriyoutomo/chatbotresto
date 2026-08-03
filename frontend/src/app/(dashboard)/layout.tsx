import { DashboardShell } from "@/components/DashboardShell";

/** Route group: every screen under it is signed-in-only and gets the role-filtered nav. */
export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <DashboardShell>{children}</DashboardShell>;
}
