import { useState } from "react";

import type { Article } from "../../shared/api/client";
import { AuthorDetails } from "./AuthorDetails";
import { formatDate } from "./formatTime";
import { TOPIC_LABELS } from "./searchParams";

export function ArticleCard({ article }: { article: Article }) {
  const [isImageBroken, setIsImageBroken] = useState(false);
  return (
    <article className="card">
      {article.image_url && !isImageBroken && (
        <img
          src={article.image_url}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => {
            setIsImageBroken(true);
          }}
        />
      )}
      <div className="card-text">
        <div className="card-heading">
          <h2>{article.title}</h2>
          <a
            className="open-article"
            href={article.url}
            target="_blank"
            rel="noopener noreferrer"
            title="Open article in a new tab"
            aria-label={`Open article: ${article.title} (new tab)`}
          >
            ↗
          </a>
        </div>
        <p className="card-details">
          <span>{article.source_name}</span>
          <time dateTime={article.published_at}>
            {formatDate(article.published_at)}
          </time>
          <span className="topic-badge" data-topic={article.topic}>
            {TOPIC_LABELS[article.topic]}
          </span>
        </p>
        {article.description && (
          <p className="card-description">{article.description}</p>
        )}
        {article.author?.trim() && (
          <AuthorDetails
            articleId={article.id}
            byline={article.author.trim()}
            publisher={article.source_name}
          />
        )}
      </div>
    </article>
  );
}
