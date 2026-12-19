import type { LoaderFunctionArgs } from "react-router";

import {
  apiClient,
  type Article,
  type CollectionStatus,
} from "../../shared/api/client";
import { type ArticleSearch, parseSearchParams } from "./searchParams";

export interface ArticlesPageData {
  search: ArticleSearch;
  articles: Article[];
  total: number;
  pageCount: number;
  status: CollectionStatus;
  loadedAt: number;
}

export async function articlesLoader({
  request,
}: LoaderFunctionArgs): Promise<ArticlesPageData> {
  const search = parseSearchParams(new URL(request.url).searchParams);
  const [articles, status] = await Promise.all([
    apiClient.GET("/api/articles", {
      params: {
        query: {
          q: search.q || undefined,
          topic: search.topic ?? undefined,
          page: search.page,
        },
      },
    }),
    apiClient.GET("/api/status"),
  ]);
  if (!articles.data || !status.data)
    throw new Error("The API did not return the news");
  return {
    search,
    articles: articles.data.items,
    total: articles.data.total,
    pageCount: Math.ceil(articles.data.total / articles.data.page_size),
    status: status.data,
    loadedAt: Date.now(),
  };
}
