import {
  Link,
  useLoaderData,
  useNavigation,
  useRevalidator,
} from "react-router";

import type { CollectionStatus } from "../../shared/api/client";
import { ArticleCard } from "./ArticleCard";
import type { ArticlesPageData } from "./articlesLoader";
import { formatTimeAgo } from "./formatTime";
import { groupByDay } from "./groupByDay";
import { Pagination } from "./Pagination";
import { SearchForm } from "./SearchForm";
import { buildSearch } from "./searchParams";
import { TopicNav } from "./TopicNav";

export function ArticlesPage() {
  const pageData = useLoaderData<ArticlesPageData>();
  const isLoading = useNavigation().state !== "idle";
  const { search, articles, total, pageCount, status, loadedAt } = pageData;
  const isFirstUpdateFailed = hasFirstUpdateFailed(status);
  return (
    <>
      <header>
        <div className="header-content">
          <h1>
            <Link to="/">Drone news</Link>
          </h1>
          <SearchForm search={search} />
          <p>
            {status.is_sample_mode
              ? "Sample articles, not real news"
              : status.last_success_at &&
                `Updated ${formatTimeAgo(status.last_success_at, loadedAt)}`}
          </p>
        </div>
      </header>
      <main className="news" aria-busy={isLoading}>
        <div className="sidebar">
          <TopicNav search={search} />
          <p className="summary" aria-live="polite">
            {total === 1
              ? "1 article"
              : `${total.toLocaleString("en")} articles`}
            {!status.is_sample_mode &&
              " · News API delivers articles 24 hours late"}
          </p>
        </div>
        <div className="articles">
          {status.is_latest_attempt_failed && !isFirstUpdateFailed && (
            <p role="status" className="notice">
              The latest update failed. Showing stored articles.
            </p>
          )}
          {articles.length > 0 ? (
            <>
              {groupByDay(articles).map(({ day, articles: dayArticles }) => (
                <section key={day} aria-label={day} className="day">
                  <h2>{day}</h2>
                  {dayArticles.map((article) => (
                    <ArticleCard key={article.id} article={article} />
                  ))}
                </section>
              ))}
              <Pagination search={search} pageCount={pageCount} />
            </>
          ) : (
            <EmptyState pageData={pageData} />
          )}
        </div>
      </main>
    </>
  );
}

function hasFirstUpdateFailed(status: CollectionStatus): boolean {
  return status.is_latest_attempt_failed && !status.last_success_at;
}

function EmptyState({
  pageData: { search, total, status },
}: {
  pageData: ArticlesPageData;
}) {
  const revalidator = useRevalidator();
  if (hasFirstUpdateFailed(status)) {
    return (
      <div className="message" role="status">
        <h2>The first update failed</h2>
        <p>
          Check NEWS_API_KEY and the server log, then restart the app. It will
          also try again at the next scheduled update.
        </p>
      </div>
    );
  }
  if (total > 0) {
    return (
      <div className="message">
        <h2>No articles on this page</h2>
        <Link to={`/${buildSearch({ ...search, page: 1 })}`}>Go to page 1</Link>
      </div>
    );
  }
  if (search.q || search.topic) {
    return (
      <div className="message">
        <h2>No articles match your search</h2>
        <p>Articles must contain every word you enter.</p>
        <Link to="/">Clear search</Link>
      </div>
    );
  }
  if (status.last_success_at) {
    return (
      <div className="message">
        <h2>No drone news to show</h2>
        <p>Collected articles that are not about drones are hidden.</p>
      </div>
    );
  }
  return (
    <div className="message">
      <h2>No news collected yet</h2>
      <p>The first update usually takes a few seconds.</p>
      <button
        type="button"
        disabled={revalidator.state === "loading"}
        onClick={() => void revalidator.revalidate()}
      >
        Check again
      </button>
    </div>
  );
}
