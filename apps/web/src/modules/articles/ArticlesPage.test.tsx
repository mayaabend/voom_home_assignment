import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { expect, test, vi } from "vitest";

import { routes } from "../../app/routes";
import { buildArticle, server, serveNews } from "../../test/server";

function openPage(url = "/") {
  const router = createMemoryRouter(routes, { initialEntries: [url] });
  render(<RouterProvider router={router} />);
  return router;
}

test("shows headlines with source and topic", async () => {
  serveNews({
    articles: [
      buildArticle({
        title: "Drone rule",
        description: "It is late.",
        topic: "safety",
      }),
    ],
  });
  openPage();
  const card = await screen.findByRole("article");
  expect(
    within(card).getByRole("heading", { name: "Drone rule" }),
  ).toBeVisible();
  expect(card).toHaveTextContent("Example News");
  expect(card).toHaveTextContent("Safety");
  expect(card).toHaveTextContent("It is late.");
});

test("opens the article in a new tab from the icon, not the headline", async () => {
  serveNews({
    articles: [
      buildArticle({ title: "Drone rule", url: "https://example.com/rule" }),
    ],
  });
  openPage();
  const articleLink = await screen.findByRole("link", {
    name: "Open article: Drone rule (new tab)",
  });
  expect(articleLink).toHaveAttribute("href", "https://example.com/rule");
  expect(articleLink).toHaveAttribute("target", "_blank");
  expect(articleLink).toHaveAttribute("rel", "noopener noreferrer");
  const headline = screen.getByRole("heading", { name: "Drone rule" });
  expect(within(headline).queryByRole("link")).not.toBeInTheDocument();
});

test("shows the article count, update time and delay", async () => {
  vi.useFakeTimers({ now: new Date("2026-12-19T12:00:00Z"), toFake: ["Date"] });
  serveNews({ articles: [buildArticle()], total: 143 });
  openPage();
  expect(await screen.findByText("Updated 12 minutes ago")).toBeVisible();
  expect(screen.getByText(/143 articles/)).toBeVisible();
  expect(
    screen.getByText(/News API delivers articles 24 hours late/),
  ).toBeVisible();
});

test("searching puts the words in the URL and returns to page 1", async () => {
  const searches = serveNews({ articles: [buildArticle()], total: 100 });
  const router = openPage("/?topic=safety&page=3");
  const searchBox = await screen.findByRole("searchbox", {
    name: "Search headlines",
  });
  await userEvent.type(searchBox, "faa rule{Enter}");
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?q=faa+rule&topic=safety");
  });
  expect(searches.at(-1)).toBe("?q=faa%20rule&topic=safety&page=1");
});

test("choosing a topic keeps the search and returns to page 1", async () => {
  serveNews({ articles: [buildArticle()], total: 100 });
  const router = openPage("/?q=faa&page=3");
  const topics = await screen.findByRole("navigation", { name: "Topics" });
  await userEvent.click(
    within(topics).getByRole("link", { name: "Regulation" }),
  );
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?q=faa&topic=regulation");
  });
  // The URL changes just before the page is redrawn.
  await vi.waitFor(() => {
    expect(
      within(topics).getByRole("link", { name: "Regulation" }),
    ).toHaveAttribute("aria-current", "true");
  });
});

test("the back button restores the previous search", async () => {
  serveNews({ articles: [buildArticle()] });
  const router = openPage("/?q=first");
  const searchBox = await screen.findByRole("searchbox");
  await userEvent.clear(searchBox);
  await userEvent.type(searchBox, "second{Enter}");
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?q=second");
  });
  await act(() => router.navigate(-1));
  expect(await screen.findByRole("searchbox")).toHaveValue("first");
});

test("previous is disabled on the first page", async () => {
  serveNews({ articles: [buildArticle()], total: 45 });
  openPage("/?q=faa");
  expect(await screen.findByText("Page 1 of 3")).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "Previous" }),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Next" })).toHaveAttribute(
    "href",
    "/?q=faa&page=2",
  );
});

test("next is disabled on the last page", async () => {
  serveNews({ articles: [buildArticle()], total: 45 });
  openPage("/?page=3");
  expect(await screen.findByText("Page 3 of 3")).toBeVisible();
  expect(screen.queryByRole("link", { name: "Next" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Previous" })).toHaveAttribute(
    "href",
    "/?page=2",
  );
});

test("an invalid page and topic in the link still show news", async () => {
  const searches = serveNews({
    articles: [buildArticle({ title: "Drone rule" })],
  });
  openPage("/?page=abc&topic=sport");
  expect(
    await screen.findByRole("heading", { name: "Drone rule" }),
  ).toBeVisible();
  expect(searches).toEqual(["?page=1"]);
});

test("a page past the end offers a way back", async () => {
  serveNews({ articles: [], total: 45 });
  openPage("/?q=faa&page=9");
  expect(await screen.findByText("No articles on this page")).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to page 1" })).toHaveAttribute(
    "href",
    "/?q=faa",
  );
});

test("explains that no news has been collected yet", async () => {
  serveNews({ status: { last_success_at: null } });
  openPage();
  expect(await screen.findByText("No news collected yet")).toBeVisible();
  serveNews({ articles: [buildArticle({ title: "First news" })] });
  await userEvent.click(screen.getByRole("button", { name: "Check again" }));
  expect(
    await screen.findByRole("heading", { name: "First news" }),
  ).toBeVisible();
});

test("explains that every collected article is hidden", async () => {
  serveNews({ status: { last_success_at: "2026-12-19T12:00:00Z" } });
  openPage();
  expect(await screen.findByText("No drone news to show")).toBeVisible();
  expect(screen.queryByText("No news collected yet")).not.toBeInTheDocument();
});

test("explains that a search has no results", async () => {
  serveNews();
  openPage("/?q=zeppelin");
  expect(
    await screen.findByText("No articles match your search"),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Clear search" })).toHaveAttribute(
    "href",
    "/",
  );
});

test("a server error can be retried", async () => {
  serveNews();
  server.use(
    http.get("*/api/articles", () => new HttpResponse(null, { status: 500 })),
  );
  openPage();
  expect(await screen.findByText("The news could not be loaded")).toBeVisible();
  serveNews({ articles: [buildArticle({ title: "Back again" })] });
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(
    await screen.findByRole("heading", { name: "Back again" }),
  ).toBeVisible();
});

test("says when the latest update failed", async () => {
  serveNews({
    articles: [buildArticle()],
    status: { is_latest_attempt_failed: true },
  });
  openPage();
  expect(
    await screen.findByText(
      "The latest update failed. Showing stored articles.",
    ),
  ).toBeVisible();
});

test("sample mode is labelled instead of showing an update time", async () => {
  serveNews({
    articles: [buildArticle()],
    status: { is_sample_mode: true, last_success_at: null },
  });
  openPage();
  expect(
    await screen.findByText("Sample articles, not real news"),
  ).toBeVisible();
  expect(screen.queryByText(/Updated|24 hours late/)).not.toBeInTheDocument();
});

test("groups articles under the day they were published", async () => {
  serveNews({
    articles: [
      buildArticle({ title: "Late", published_at: "2026-12-18T22:00:00Z" }),
      buildArticle({ title: "Early", published_at: "2026-12-18T01:00:00Z" }),
      buildArticle({ title: "Before", published_at: "2026-12-17T22:00:00Z" }),
    ],
  });
  openPage();
  const friday = await screen.findByRole("region", {
    name: /^Friday,? 18 December 2026$/,
  });
  expect(within(friday).getAllByRole("article")).toHaveLength(2);
  const thursday = screen.getByRole("region", {
    name: /^Thursday,? 17 December 2026$/,
  });
  expect(
    within(thursday).getByRole("heading", { name: "Before" }),
  ).toBeVisible();
});

test("an article without an image shows the drone picture", async () => {
  serveNews({ articles: [buildArticle({ image_url: null })] });
  openPage();
  const card = await screen.findByRole("article");
  expect(card.querySelector(".drone-picture")).toBeInTheDocument();
});

test("a broken image is replaced by the drone picture", async () => {
  serveNews({
    articles: [buildArticle({ image_url: "https://example.com/broken.jpg" })],
  });
  openPage();
  const card = await screen.findByRole("article");
  const image = card.querySelector("img");
  expect(image).toHaveAttribute("referrerpolicy", "no-referrer");
  expect(card.querySelector(".drone-picture")).toBeNull();
  if (image) fireEvent.error(image);
  expect(card.querySelector("img")).toBeNull();
  expect(card.querySelector(".drone-picture")).toBeInTheDocument();
});

test("a failed first update says what to check", async () => {
  serveNews({
    status: { last_success_at: null, is_latest_attempt_failed: true },
  });
  openPage();
  expect(await screen.findByText("The first update failed")).toBeVisible();
  expect(
    screen.getByText(/Check NEWS_API_KEY and the server log/),
  ).toBeVisible();
  expect(
    screen.queryByText(/stored articles|a few seconds/),
  ).not.toBeInTheDocument();
});

test("checking again shows that it is working", async () => {
  serveNews({ status: { last_success_at: null } });
  openPage();
  const button = await screen.findByRole("button", { name: "Check again" });
  server.use(
    http.get("*/api/articles", () => new Promise<never>(() => undefined)),
  );
  await userEvent.click(button);
  expect(button).toBeDisabled();
});

test("the search box keeps focus after searching", async () => {
  serveNews({ articles: [buildArticle()] });
  const router = openPage();
  const searchBox = await screen.findByRole("searchbox");
  await userEvent.type(searchBox, "faa{Enter}");
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?q=faa");
  });
  expect(screen.getByRole("searchbox")).toHaveFocus();
});

test("choosing a topic removes text that was not searched for", async () => {
  serveNews({ articles: [buildArticle()] });
  const router = openPage("/?q=faa");
  await userEvent.type(await screen.findByRole("searchbox"), " rule");
  await userEvent.click(screen.getByRole("link", { name: "Safety" }));
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?q=faa&topic=safety");
  });
  await vi.waitFor(() => {
    expect(screen.getByRole("searchbox")).toHaveValue("faa");
  });
});

test("clearing the search box shows all articles in the topic again", async () => {
  serveNews({ articles: [buildArticle()] });
  const router = openPage("/?q=gps&topic=safety&page=2");
  const searchBox = await screen.findByRole("searchbox");
  await userEvent.clear(searchBox);
  // The browser sends this event when the box's "x" is clicked.
  fireEvent(searchBox, new Event("search", { bubbles: true }));
  await vi.waitFor(() => {
    expect(router.state.location.search).toBe("?topic=safety");
  });
});
