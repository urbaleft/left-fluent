import type { Metadata, Viewport } from "next";
import InstallBanner from "@/components/pwa/InstallBanner";
import "./globals.css";

export const metadata: Metadata = {
  title: "LEFT Fluent — Adaptive Cloud English Mastery (A1–C2)",
  description:
    "Plataforma adaptativa multiusuario 100% Cloud para dominio progresivo de inglés (A1 a C2) con FSRS, sesiones elásticas y Complejidad Oculta.",
  applicationName: "LEFT Fluent",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    title: "LEFT Fluent",
    statusBarStyle: "black-translucent",
  },
  icons: {
    icon: [
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { url: "/icons/icon.svg", type: "image/svg+xml" },
    ],
    apple: [
      { url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
    ],
  },
  other: {
    "mobile-web-app-capable": "yes",
    "apple-mobile-web-app-capable": "yes",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  userScalable: false,
  viewportFit: "cover",
  themeColor: "#090D16",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es" className="dark">
      <body className="min-h-dvh bg-obsidian-900 text-slate-100 antialiased selection:bg-fluent-emerald/30 selection:text-white">
        <InstallBanner />
        {children}
      </body>
    </html>
  );
}
