import type { LoaderFunctionArgs } from "react-router";

import { apiClient, type AuthorInfo } from "../../shared/api/client";

export interface AuthorData {
  /** Null when the request failed. Throwing would replace the whole page with an error. */
  author: AuthorInfo | null;
}

export async function authorLoader({
  params,
}: LoaderFunctionArgs): Promise<AuthorData> {
  try {
    const { data: author = null } = await apiClient.GET(
      "/api/articles/{article_id}/author",
      {
        params: { path: { article_id: params.articleId ?? "" } },
      },
    );
    return { author };
  } catch {
    return { author: null };
  }
}
