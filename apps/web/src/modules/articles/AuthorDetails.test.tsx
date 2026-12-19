import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { expect, test } from "vitest";

import { routes } from "../../app/routes";
import type { AuthorInfo } from "../../shared/api/client";
import { buildArticle, server, serveNews } from "../../test/server";

const noMatch: AuthorInfo = {
  name: "Jane Smith",
  profile_status: "no_match",
  summary: null,
  profile_url: null,
  other_articles: [],
};

function serveAuthor(author: Partial<AuthorInfo> = {}): string[] {
  const requestedPaths: string[] = [];
  server.use(
    http.get("*/api/articles/:articleId/author", ({ request }) => {
      requestedPaths.push(new URL(request.url).pathname);
      return HttpResponse.json({ ...noMatch, ...author });
    }),
  );
  return requestedPaths;
}

async function openPage(byline: string | null = "By Jane Smith") {
  serveNews({
    articles: [
      buildArticle({ id: "abc", title: "Drone rule", author: byline }),
    ],
  });
  render(<RouterProvider router={createMemoryRouter(routes)} />);
  await screen.findByRole("heading", { name: "Drone rule" });
}

async function openAuthor() {
  await openPage();
  await userEvent.click(screen.getByRole("button", { name: "By Jane Smith" }));
}

test("author details are requested only after the author is clicked", async () => {
  const requestedPaths = serveAuthor();
  await openPage();
  expect(requestedPaths).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "By Jane Smith" }));
  await screen.findByText("No reliable author profile found");
  expect(requestedPaths).toEqual(["/api/articles/abc/author"]);
});

test("the author button opens and closes with the keyboard", async () => {
  const requestedPaths = serveAuthor();
  await openPage();
  const button = screen.getByRole("button", { name: "By Jane Smith" });
  expect(button).toHaveAttribute("aria-expanded", "false");
  button.focus();
  await userEvent.keyboard("{Enter}");
  expect(button).toHaveAttribute("aria-expanded", "true");
  expect(
    await screen.findByText("No reliable author profile found"),
  ).toBeVisible();
  await userEvent.keyboard("{Enter}");
  expect(button).toHaveAttribute("aria-expanded", "false");
  expect(
    screen.queryByText("No reliable author profile found"),
  ).not.toBeInTheDocument();
  await userEvent.keyboard("{Enter}");
  expect(screen.getByText("No reliable author profile found")).toBeVisible();
  expect(requestedPaths).toHaveLength(1);
});

test("a found profile shows its summary, link and a caution", async () => {
  serveAuthor({
    profile_status: "found",
    summary: "Jane Smith is a journalist.",
    profile_url: "https://en.wikipedia.org/wiki/Jane_Smith",
  });
  await openAuthor();
  expect(
    await screen.findByText("Possible match from Wikipedia"),
  ).toBeVisible();
  expect(screen.getByText("Jane Smith is a journalist.")).toBeVisible();
  const profileLink = screen.getByRole("link", {
    name: "Read more on Wikipedia",
  });
  expect(profileLink).toHaveAttribute(
    "href",
    "https://en.wikipedia.org/wiki/Jane_Smith",
  );
  expect(profileLink).toHaveAttribute("rel", "noopener noreferrer");
});

test.each([
  ["no_match", "No reliable author profile found"],
  ["not_a_person", "This byline does not name a person"],
  ["unavailable", "Author profile is unavailable right now"],
] as const)(
  "%s is explained, and other articles are still listed",
  async (status, message) => {
    serveAuthor({
      profile_status: status,
      other_articles: [
        buildArticle({
          title: "Earlier story",
          url: "https://example.com/earlier",
        }),
      ],
    });
    await openAuthor();
    expect(await screen.findByText(message)).toBeVisible();
    expect(
      screen.getByText("More stored articles by this author"),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Earlier story" })).toHaveAttribute(
      "href",
      "https://example.com/earlier",
    );
  },
);

test("a failed request can be retried without losing the page", async () => {
  server.use(
    http.get(
      "*/api/articles/:articleId/author",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  await openAuthor();
  expect(
    await screen.findByText("Author details could not be loaded"),
  ).toBeVisible();
  expect(screen.getByRole("heading", { name: "Drone rule" })).toBeVisible();
  serveAuthor();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(
    await screen.findByText("No reliable author profile found"),
  ).toBeVisible();
});

test.each([null, "", "  "])(
  "an article with the author %j has no author button",
  async (byline) => {
    await openPage(byline);
    expect(
      screen.queryByRole("button", { name: /^By/ }),
    ).not.toBeInTheDocument();
  },
);
