"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "About Me", emoji: "💻", active: (p: string) => p === "/" },
  {
    href: "/sports-analytics",
    label: "Sports Analytics",
    emoji: "🏀",
    active: (p: string) => p.startsWith("/sports-analytics"),
  },
];

export function Nav() {
  const pathname = usePathname();

  return (
    <nav className="flex gap-7">
      {LINKS.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className={`pb-3.5 px-0.5 font-medium transition-colors flex items-center border-b-2 ${
            l.active(pathname)
              ? "border-black dark:border-white text-black dark:text-white"
              : "border-transparent text-gray-600 dark:text-gray-400 hover:text-black dark:hover:text-white"
          }`}
        >
          <span className="mr-2">{l.label}</span>
          <span className="inline-block hover:scale-110 transition-transform">{l.emoji}</span>
        </Link>
      ))}
    </nav>
  );
}
