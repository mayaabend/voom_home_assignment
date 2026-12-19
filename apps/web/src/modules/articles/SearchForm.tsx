import { useEffect, useRef } from "react";
import { Form, useLocation } from "react-router";

import { type ArticleSearch, MAX_QUERY_LENGTH } from "./searchParams";

export function SearchForm({ search }: { search: ArticleSearch }) {
  const searchBox = useRef<HTMLInputElement>(null);
  const { key: navigationKey } = useLocation();
  // After every navigation, including the back button, the box shows what the results are for.
  // Replacing the input instead would lose keyboard focus.
  useEffect(() => {
    if (searchBox.current) searchBox.current.value = search.q;
  }, [search.q, navigationKey]);

  return (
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
  );
}
