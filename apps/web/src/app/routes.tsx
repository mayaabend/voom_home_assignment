import { Outlet, type RouteObject, ScrollRestoration } from "react-router";

import {
  articlesLoader,
  ArticlesPage,
  LoadErrorPage,
} from "../modules/articles";

function Layout() {
  return (
    <>
      <Outlet />
      <ScrollRestoration />
    </>
  );
}

function FirstLoad() {
  return (
    <p className="message" role="status">
      Loading news…
    </p>
  );
}

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    HydrateFallback: FirstLoad,
    children: [
      {
        path: "/",
        loader: articlesLoader,
        element: <ArticlesPage />,
        errorElement: <LoadErrorPage />,
      },
    ],
  },
];
