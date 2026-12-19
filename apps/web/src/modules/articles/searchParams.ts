import type { Topic } from "../../shared/api/client";

export const TOPIC_LABELS: Record<Topic, string> = {
  regulation: "Regulation",
  safety: "Safety",
  industry: "Industry",
  military: "Military",
  other: "Other",
};
export const TOPICS = Object.keys(TOPIC_LABELS) as Topic[];

// The API rejects anything beyond these limits.
export const MAX_QUERY_LENGTH = 200;
const MAX_PAGE = 1_000_000;

export interface ArticleSearch {
  q: string;
  topic: Topic | null;
  page: number;
}

/** Read the URL, replacing anything invalid with its default so old links keep working. */
export function parseSearchParams(params: URLSearchParams): ArticleSearch {
  const topic = params.get("topic");
  const page = Number(params.get("page"));
  return {
    q: (params.get("q") ?? "").trim().slice(0, MAX_QUERY_LENGTH),
    topic: TOPICS.find((knownTopic) => knownTopic === topic) ?? null,
    page: Number.isInteger(page) && page >= 1 && page <= MAX_PAGE ? page : 1,
  };
}

export function buildSearch({ q, topic, page }: ArticleSearch): string {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (topic) params.set("topic", topic);
  if (page > 1) params.set("page", String(page));
  return params.size > 0 ? `?${params}` : "";
}
