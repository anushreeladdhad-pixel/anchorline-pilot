export const metadata = { title: "Anchorline Capital pilot", description: "Read-only pilot dashboard (Alpaca paper account)" };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><body>{children}</body></html>);
}
