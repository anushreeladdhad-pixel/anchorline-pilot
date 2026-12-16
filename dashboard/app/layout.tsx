import { Inter } from "next/font/google";
const inter = Inter({ subsets: ["latin"], display: "swap" });
export const metadata = { title: "Anchorline Capital pilot", description: "Read-only pilot dashboard (Alpaca paper account)" };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en" className={inter.className}><body>{children}</body></html>);
}
