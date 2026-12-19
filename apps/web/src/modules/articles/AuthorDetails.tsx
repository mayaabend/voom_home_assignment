import { useId, useState } from "react";
import { useFetcher } from "react-router";

import type { AuthorInfo } from "../../shared/api/client";
import type { AuthorData } from "./authorLoader";

interface AuthorDetailsProps {
  articleId: string;
  byline: string;
}

export function AuthorDetails({ articleId, byline }: AuthorDetailsProps) {
  const [isOpen, setIsOpen] = useState(false);
  const fetcher = useFetcher<AuthorData>();
  const panelId = useId();
  const loadAuthor = () => void fetcher.load(`/articles/${articleId}/author`);

  return (
    <div className="author">
      <button
        type="button"
        className="author-button"
        aria-expanded={isOpen}
        aria-controls={panelId}
        onClick={() => {
          if (!isOpen && !fetcher.data) loadAuthor();
          setIsOpen(!isOpen);
        }}
      >
        By {byline.replace(/^by\s+/i, "")}
      </button>
      <div
        id={panelId}
        className="author-panel"
        aria-live="polite"
        hidden={!isOpen}
      >
        {isOpen &&
          (fetcher.state === "loading" || !fetcher.data ? (
            <p>Loading author details…</p>
          ) : (
            <AuthorPanel author={fetcher.data.author} onRetry={loadAuthor} />
          ))}
      </div>
    </div>
  );
}

interface AuthorPanelProps {
  author: AuthorInfo | null;
  onRetry: () => void;
}

function AuthorPanel({ author, onRetry }: AuthorPanelProps) {
  const retryButton = (
    <button type="button" onClick={onRetry}>
      Try again
    </button>
  );
  if (!author) {
    return (
      <>
        <p>Author details could not be loaded</p>
        {retryButton}
      </>
    );
  }
  return (
    <>
      <AuthorProfile author={author} />
      {author.profile_status === "unavailable" && retryButton}
      {author.other_articles.length > 0 && (
        <>
          <h3>More stored articles by this author</h3>
          <ul>
            {author.other_articles.map((article) => (
              <li key={article.id}>
                <a href={article.url} target="_blank" rel="noopener noreferrer">
                  {article.title}
                </a>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

const MISSING_PROFILE_MESSAGES = {
  no_match: "No reliable author profile found",
  not_a_person: "This byline does not name a person",
  unavailable: "Author profile is unavailable right now",
};

function AuthorProfile({ author }: { author: AuthorInfo }) {
  if (author.profile_status !== "found") {
    return <p>{MISSING_PROFILE_MESSAGES[author.profile_status]}</p>;
  }
  return (
    <>
      <h3>Possible match from Wikipedia</h3>
      <p>{author.summary}</p>
      {author.profile_url && (
        <a href={author.profile_url} target="_blank" rel="noopener noreferrer">
          Read more on Wikipedia
        </a>
      )}
    </>
  );
}
