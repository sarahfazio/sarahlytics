import type { Metadata } from "next";
import Link from "next/link";
import Container from "@/app/_components/container";
import { NbaSentiment } from "./_components/nba-sentiment";

export const metadata: Metadata = {
  title: "How r/nba talks about NBA players · Sarah Fazio",
  description:
    "Every r/nba post this season, scored for how it feels about the player it's about, and compared with how that player is actually playing.",
};

export default function NbaSentimentPage() {
  return (
    <main className="mb-20">
      <Container>
        <nav aria-label="Breadcrumb" className="mb-1.5 text-sm text-gray-600 dark:text-gray-400">
          <Link href="/sports-analytics" className="text-gray-600 hover:text-black hover:underline dark:text-gray-400 dark:hover:text-white">
            Sports Analytics
          </Link>{" "}
          / r/nba sentiment
        </nav>
        <h1 className="mb-2 text-4xl font-bold tracking-tight text-black dark:text-white">
          How r/nba talks about NBA players
        </h1>
        <NbaSentiment />
      </Container>
    </main>
  );
}
