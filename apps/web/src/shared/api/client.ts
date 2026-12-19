import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type Article = components["schemas"]["ArticleResponse"];
export type AuthorInfo = components["schemas"]["AuthorResponse"];
export type CollectionStatus = components["schemas"]["CollectionStatus"];
export type Topic = components["schemas"]["Topic"];

export const apiClient = createClient<paths>({
  baseUrl: window.location.origin,
  // Looked up on each call, so tests can replace it.
  fetch: (request) => globalThis.fetch(request),
});
