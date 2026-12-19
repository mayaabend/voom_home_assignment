import { type ReactNode, useId, useState } from "react";
import { useFetcher } from "react-router";

import type { AuthorInfo } from "../../shared/api/client";
import type { AuthorData } from "./authorLoader";

interface AuthorDetailsProps {
  /** The line the author's name belongs on, shown before it. */
  children: ReactNode;
  articleId: string;
  byline: string;
  publisher: string;
}

/** The article's details line ending with its author, and the panel that the name opens. */
export function AuthorDetails({
  children,
  articleId,
  byline,
  publisher,
}: AuthorDetailsProps) {
  const [isOpen, setIsOpen] = useState(false);
  const fetcher = useFetcher<AuthorData>();
  const panelId = useId();
  const creditedName = byline.replace(/^by\s+/i, "");
  const loadAuthor = () => void fetcher.load(`/articles/${articleId}/author`);

  return (
    <>
      <div className="card-details">
        {children}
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
          By {creditedName}
        </button>
      </div>
      <div
        id={panelId}
        className="author-panel"
        aria-live="polite"
        hidden={!isOpen}
      >
        {isOpen &&
          (fetcher.state === "loading" || !fetcher.data ? (
            <p>
              Looking up the author. The first time can take several seconds…
            </p>
          ) : (
            <AuthorPanel
              author={fetcher.data.author}
              creditedName={creditedName}
              publisher={publisher}
              onRetry={loadAuthor}
            />
          ))}
      </div>
    </>
  );
}

interface AuthorPanelProps {
  author: AuthorInfo | null;
  creditedName: string;
  publisher: string;
  onRetry: () => void;
}

function AuthorPanel({
  author,
  creditedName,
  publisher,
  onRetry,
}: AuthorPanelProps) {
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
  const isCreditedToPublisher =
    author.profile_status === "not_a_person" &&
    creditedName.toLowerCase() === publisher.toLowerCase();
  return (
    <>
      {isCreditedToPublisher ? (
        <p>{`Credited to ${publisher}, not to a named reporter`}</p>
      ) : (
        <AuthorProfile author={author} />
      )}
      {author.profile_status === "unavailable" && retryButton}
      <p>
        {`Published by ${publisher} · ${formatArticleCount(author.stored_article_count)}`}
      </p>
      {author.name && (
        <a
          href={buildWebSearchUrl(author.name, publisher)}
          target="_blank"
          rel="noopener noreferrer"
        >
          Search the web for {author.name}
        </a>
      )}
      {author.other_articles.length > 0 && (
        <>
          <h4>More stored articles with this byline</h4>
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

function formatArticleCount(count: number): string {
  return `${count} stored ${count === 1 ? "article" : "articles"}`;
}

function buildWebSearchUrl(name: string, publisher: string): string {
  const query = encodeURIComponent(`"${name}" ${publisher}`);
  return `https://www.google.com/search?q=${query}`;
}

function getSiteName(url: string): string {
  return new URL(url).hostname.replace(/^www\./, "");
}

/** Numbers repeated sites, so every link has its own name. */
function nameSource(urls: string[], index: number, url: string): string {
  const siteName = getSiteName(url);
  const earlierCount = urls
    .slice(0, index)
    .filter((earlierUrl) => getSiteName(earlierUrl) === siteName).length;
  return earlierCount === 0 ? siteName : `${siteName} (${earlierCount + 1})`;
}

const PROFILE_HEADINGS = {
  wikipedia: "Possible match from Wikipedia",
  web_search: "Possible match, found by AI web search",
};

const MISSING_PROFILE_MESSAGES = {
  no_match: "No reliable author profile found",
  not_a_person:
    "This byline isn't a reporter's full name, so no profile was looked up",
  unavailable: "Author profile is unavailable right now",
};

function AuthorProfile({ author }: { author: AuthorInfo }) {
  if (author.profile_status !== "found") {
    return <p>{MISSING_PROFILE_MESSAGES[author.profile_status]}</p>;
  }
  return (
    <>
      {author.profile_source && (
        <h4>{PROFILE_HEADINGS[author.profile_source]}</h4>
      )}
      <p>{author.summary}</p>
      <p className="author-sources">
        Sources:
        {author.source_urls.map((url, index) => (
          <a key={url} href={url} target="_blank" rel="noopener noreferrer">
            {nameSource(author.source_urls, index, url)}
          </a>
        ))}
      </p>
    </>
  );
}
