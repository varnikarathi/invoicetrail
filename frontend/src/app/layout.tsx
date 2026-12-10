import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "InvoiceTrail",
  description: "Track unpaid, partly paid, and overdue invoices.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="max-w-full overflow-x-hidden">
      <body className="min-h-screen w-full max-w-full overflow-x-hidden bg-[#FAFAFA] text-[#111827] antialiased">
        {children}
      </body>
    </html>
  );
}
