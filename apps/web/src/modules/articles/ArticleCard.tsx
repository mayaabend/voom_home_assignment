import { useState } from "react";

import type { Article } from "../../shared/api/client";
import { AuthorDetails } from "./AuthorDetails";
import { TOPIC_LABELS } from "./searchParams";

export function ArticleCard({ article }: { article: Article }) {
  const [isImageBroken, setIsImageBroken] = useState(false);
  return (
    <article className="card">
      {article.image_url && !isImageBroken ? (
        <img
          src={article.image_url}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => {
            setIsImageBroken(true);
          }}
        />
      ) : (
        <div
          className="drone-picture"
          data-topic={article.topic}
          aria-hidden="true"
        />
      )}
      <div className="card-text">
        <div className="card-heading">
          <h3>{article.title}</h3>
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
        {article.description && (
          <p className="card-description">{article.description}</p>
        )}
        <p className="card-details">
          <span className="card-topic">{TOPIC_LABELS[article.topic]}</span>
          <span>{article.source_name}</span>
        </p>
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
