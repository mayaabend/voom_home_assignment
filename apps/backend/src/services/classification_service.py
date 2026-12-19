import aiosqlite
from anthropic import AsyncAnthropic

from src.clients import claude
from src.common.constants import CLASSIFIER_MODEL
from src.common.errors import ClassificationError
from src.common.logger import get_logger
from src.repositories import article_repository

# Small batches limit how many articles one refused or cut-off answer affects.
ARTICLES_PER_REQUEST = 25
MAX_ARTICLES_PER_PASS = 100
MAX_ATTEMPTS = 3

logger = get_logger(__name__)


async def classify_waiting_articles(client: AsyncAnthropic, db: aiosqlite.Connection) -> int:
    """Have Claude judge articles that only have rule labels, and return how many it labelled."""
    waiting_articles = await article_repository.list_waiting_articles(
        MAX_ATTEMPTS, MAX_ARTICLES_PER_PASS, db
    )
    if not waiting_articles:
        return 0
    labelled_count = 0
    for start in range(0, len(waiting_articles), ARTICLES_PER_REQUEST):
        batch = waiting_articles[start : start + ARTICLES_PER_REQUEST]
        try:
            answer = await claude.classify_articles(batch, CLASSIFIER_MODEL, client)
        except ClassificationError:
            # The client has logged it. The next batch would most likely fail the same way.
            break
        unanswered_ids = [article.id for article in batch if article.id not in answer.labels_by_id]
        await article_repository.save_claude_labels(answer.labels_by_id, unanswered_ids, db)
        labelled_count += len(answer.labels_by_id)
    logger.info(
        "classification.pass_completed",
        waiting_count=len(waiting_articles),
        labelled_count=labelled_count,
    )
    return labelled_count
