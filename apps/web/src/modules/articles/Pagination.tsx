import { Link } from "react-router";

import { type ArticleSearch, buildSearch } from "./searchParams";

interface PaginationProps {
  search: ArticleSearch;
  pageCount: number;
}

export function Pagination({ search, pageCount }: PaginationProps) {
  const { page } = search;
  return (
    <nav aria-label="Pages" className="pagination">
      <PageLink
        label="Previous"
        search={{ ...search, page: page - 1 }}
        isEnabled={page > 1}
      />
      <span>
        Page {page} of {pageCount}
      </span>
      <PageLink
        label="Next"
        search={{ ...search, page: page + 1 }}
        isEnabled={page < pageCount}
      />
    </nav>
  );
}

interface PageLinkProps {
  label: string;
  search: ArticleSearch;
  isEnabled: boolean;
}

function PageLink({ label, search, isEnabled }: PageLinkProps) {
  return isEnabled ? (
    <Link to={`/${buildSearch(search)}`}>{label}</Link>
  ) : (
    <span className="disabled">{label}</span>
  );
}
