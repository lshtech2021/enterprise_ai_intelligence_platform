import type { Metadata } from "next";
import { DM_Sans, Source_Serif_4 } from "next/font/google";
import { DevAuthProvider } from "@/components/DevAuthProvider";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const dmSans = DM_Sans({
  subsets: ["latin"],
  variable: "--font-dm-sans",
  display: "swap",
});

const sourceSerif = Source_Serif_4({
  subsets: ["latin"],
  variable: "--font-source-serif",
  display: "swap",
});

export const metadata: Metadata = {
  title: "EAIP — Enterprise AI Intelligence Platform",
  description:
    "Multi-tenant document intelligence, hybrid RAG, and embedded BI.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${dmSans.variable} ${sourceSerif.variable}`}>
      <body className="antialiased font-sans">
        <DevAuthProvider>
          <AppShell>{children}</AppShell>
        </DevAuthProvider>
      </body>
    </html>
  );
}
