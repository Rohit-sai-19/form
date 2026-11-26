import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "Universal Application Agent", description: "Founder and company knowledge workspace" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
