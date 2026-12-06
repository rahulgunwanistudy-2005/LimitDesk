import type { Metadata } from "next";
import "@fontsource-variable/instrument-sans";
import "./workstation.css";

export const metadata: Metadata = {
  title: "LimitDesk · Daily exposure controls",
  description: "Reconcile independent credit exposure snapshots, inspect evidence and publish a daily control pack.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
