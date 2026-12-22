import type { Metadata } from "next";
import "./globals.css";
import { LayoutShell } from "@/components/ui/LayoutShell";
import { Geist } from "next/font/google";
import { RESEARCHER, SITE_NAME } from "@/lib/site";
import { cn } from "@/lib/utils";

const geist = Geist({subsets:['latin'],variable:'--font-sans'});

export const metadata: Metadata = {
  title: { default: `${SITE_NAME}, by ${RESEARCHER.name}`, template: `%s · ${SITE_NAME}` },
  description:
    "AI agents research a question from different angles and argue about what the evidence means. A human researcher decides what holds up.",
  openGraph: { siteName: SITE_NAME, type: "website" },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={cn("font-sans", geist.variable)}>
      <body className="font-sans antialiased">
        <LayoutShell>{children}</LayoutShell>
      </body>
    </html>
  );
}
