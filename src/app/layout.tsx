import Footer from "@/app/_components/footer";
import { Nav } from "@/app/_components/nav";
import { CMS_NAME, HOME_OG_IMAGE_URL } from "@/lib/constants";
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import cn from "classnames";
import Link from "next/link";
import { ThemeSwitcher } from "./_components/theme-switcher";

import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: `Sarah Fazio`,
  description: `A statically generated blog example using Next.js and ${CMS_NAME}.`,
  openGraph: {
    images: [HOME_OG_IMAGE_URL],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link
          rel="apple-touch-icon"
          sizes="180x180"
          href="/favicon/apple-touch-icon.png"
        />
        <link
          rel="icon"
          type="image/png"
          sizes="32x32"
          href="/favicon/favicon-32x32.png"
        />
        <link
          rel="icon"
          type="image/png"
          sizes="16x16"
          href="/favicon/favicon-16x16.png"
        />
        <link rel="manifest" href="/favicon/site.webmanifest" />
        <link
          rel="mask-icon"
          href="/favicon/favicon-16x16.png"
          color="#000000"
        />
        <link rel="shortcut icon" href="/favicon/favicon.ico" />
        <meta name="msapplication-TileColor" content="#000000" />
        <meta
          name="msapplication-config"
          content="/favicon/browserconfig.xml"
        />
        <meta name="theme-color" content="#000" />
        <link rel="alternate" type="application/rss+xml" href="/feed.xml" />
      </head>
      <body
        className={cn(inter.className, "dark:bg-slate-900 dark:text-slate-400")}
      >
        <header className="container mx-auto px-5 pt-6 mb-8">
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-gray-200 dark:border-gray-700">
            <Link
              href="/"
              className="text-2xl font-bold tracking-tight pb-3 text-black dark:text-white"
            >
              Sarah Fazio
            </Link>
            <div className="flex items-end gap-6">
              <Nav />
              <div className="pb-3">
                <ThemeSwitcher />
              </div>
            </div>
          </div>
        </header>
        <div className="min-h-screen">{children}</div>
        <Footer />
      </body>
    </html>
  );
}
