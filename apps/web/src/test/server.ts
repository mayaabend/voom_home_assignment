import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import type { Article, CollectionStatus } from "../shared/api/client";

export const server = setupServer();

let articleNumber = 0;

export function buildArticle(overrides: Partial<Article> = {}): Article {
  articleNumber += 1;
  return {
    id: `article-${articleNumber}`,
    url: `https://example.com/${articleNumber}`,
    title: `Headline ${articleNumber}`,
    source_name: "Example News",
    description: null,
    content_snippet: null,
    author: null,
    image_url: null,
    published_at: "2026-12-18T10:00:00Z",
    topic: "other",
    ...overrides,
  };
}

/** Answer both page requests, and return the article searches that were made. */
export function serveNews({
  articles = [],
  total = articles.length,
  status = {},
}: {
  articles?: Article[];
  total?: number;
  status?: Partial<CollectionStatus>;
} = {}): string[] {
  const searches: string[] = [];
  server.use(
    http.get("*/api/articles", ({ request }) => {
      const url = new URL(request.url);
      searches.push(url.search);
      return HttpResponse.json({
        items: articles,
        total,
        page: Number(url.searchParams.get("page") ?? 1),
        page_size: 20,
      });
    }),
    http.get("*/api/status", () =>
      HttpResponse.json({
        last_success_at: "2026-12-19T11:48:00Z",
        is_latest_attempt_failed: false,
        is_sample_mode: false,
        ...status,
      }),
    ),
  );
  return searches;
}
