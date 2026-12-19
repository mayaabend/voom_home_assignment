import type { Article } from "../../shared/api/client";
import { formatDay } from "./formatTime";

export interface DayOfArticles {
  day: string;
  articles: Article[];
}

/** Group articles by the reader's local day, keeping the order they arrive in. */
export function groupByDay(articles: Article[]): DayOfArticles[] {
  const articlesByDay = new Map<string, Article[]>();
  for (const article of articles) {
    const day = formatDay(article.published_at);
    const sameDay = articlesByDay.get(day);
    if (sameDay) sameDay.push(article);
    else articlesByDay.set(day, [article]);
  }
  return Array.from(articlesByDay, ([day, dayArticles]) => ({
    day,
    articles: dayArticles,
  }));
}
