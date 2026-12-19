import { useEffect, useRef } from "react";
import { Form, Link, useLocation } from "react-router";

import {
  type ArticleSearch,
  buildSearch,
  MAX_QUERY_LENGTH,
  TOPIC_LABELS,
  TOPICS,
} from "./searchParams";

export function SearchControls({ search }: { search: ArticleSearch }) {
  const searchBox = useRef<HTMLInputElement>(null);
  const { key: navigationKey } = useLocation();
  // After every navigation, including the back button, the box shows what the results are for.
  // Replacing the input instead would lose keyboard focus.
  useEffect(() => {
    if (searchBox.current) searchBox.current.value = search.q;
  }, [search.q, navigationKey]);

  const topicOptions = [
    { topic: null, label: "All" },
    ...TOPICS.map((topic) => ({ topic, label: TOPIC_LABELS[topic] })),
  ];
  return (
    <>
      <Form role="search" className="search-form">
        <input
          ref={searchBox}
          type="search"
          name="q"
          defaultValue={search.q}
          maxLength={MAX_QUERY_LENGTH}
          placeholder="Search headlines, for example: FAA rule"
          aria-label="Search headlines"
        />
        {search.topic && (
          <input type="hidden" name="topic" value={search.topic} />
        )}
        <button type="submit">Search</button>
      </Form>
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
    </>
  );
}
