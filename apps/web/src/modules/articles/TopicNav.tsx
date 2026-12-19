import { Link } from "react-router";

import {
  type ArticleSearch,
  buildSearch,
  TOPIC_LABELS,
  TOPICS,
} from "./searchParams";

export function TopicNav({ search }: { search: ArticleSearch }) {
  const topicOptions = [
    { topic: null, label: "All" },
    ...TOPICS.map((topic) => ({ topic, label: TOPIC_LABELS[topic] })),
  ];
  return (
    <nav aria-label="Topics" className="topics">
      {topicOptions.map(({ topic, label }) => (
        <Link
          key={label}
          to={`/${buildSearch({ q: search.q, topic, page: 1 })}`}
          aria-current={topic === search.topic ? "true" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
