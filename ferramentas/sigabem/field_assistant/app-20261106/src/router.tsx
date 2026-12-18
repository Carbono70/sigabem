import { QueryClient } from "@tanstack/react-query";
import { createRouter } from "@tanstack/react-router";
import { routeTree } from "./routeTree.gen";

export const getRouter = () => {
  const queryClient = new QueryClient();

  const router = createRouter({
    routeTree,
    context: { queryClient },
    // Screen-top owns route and internal navigation, including back/forward.
    // A false predicate also skips TanStack's onRendered top/hash restoration.
    scrollRestoration: () => false,
    defaultPreloadStaleTime: 0,
  });

  return router;
};

