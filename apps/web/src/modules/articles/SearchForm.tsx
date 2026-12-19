import { useEffect, useLayoutEffect, useRef } from "react";
import { Form, useLocation, useNavigate } from "react-router";

import {
  type ArticleSearch,
  buildSearch,
  MAX_QUERY_LENGTH,
} from "./searchParams";

export function SearchForm({ search }: { search: ArticleSearch }) {
  const searchBox = useRef<HTMLInputElement>(null);
  const { key: navigationKey } = useLocation();
  // After every navigation, including the back button, the box shows what the results are for.
  // Replacing the input instead would lose keyboard focus. A plain effect could run after the
  // reader starts typing, and undo it.
  useLayoutEffect(() => {
    if (searchBox.current) searchBox.current.value = search.q;
  }, [search.q, navigationKey]);

  const navigate = useNavigate();
  const { q, topic } = search;
  // The box's own "x" empties it without submitting the form. React has no prop for this event.
  useEffect(() => {
    const input = searchBox.current;
    const showAllWhenCleared = () => {
      if (q && input?.value === "")
        void navigate(`/${buildSearch({ q: "", topic, page: 1 })}`);
    };
    input?.addEventListener("search", showAllWhenCleared);
    return () => input?.removeEventListener("search", showAllWhenCleared);
  }, [q, topic, navigate]);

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
