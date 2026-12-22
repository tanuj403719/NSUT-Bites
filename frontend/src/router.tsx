import { createBrowserRouter } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { GuestRoute, OperatorRoute, ProtectedRoute } from "@/components/layout/RouteGuards";
import { LoginPage } from "@/pages/LoginPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { RegisterPage } from "@/pages/RegisterPage";

// Every route. Signed-in pages share the AppShell; operator pages also need the operator role.
// Pages after login are loaded on demand (code splitting), so the first download stays small.
export const router = createBrowserRouter([
  { path: "/login", element: <GuestRoute><LoginPage /></GuestRoute> },
  { path: "/register", element: <GuestRoute><RegisterPage /></GuestRoute> },
  {
    element: <ProtectedRoute><AppShell /></ProtectedRoute>,
    children: [
      { index: true, lazy: async () => ({ Component: (await import("@/pages/HomePage")).HomePage }) },
      { path: "finds", lazy: async () => ({ Component: (await import("@/pages/CampusFindsPage")).CampusFindsPage }) },
      { path: "finds/new", lazy: async () => ({ Component: (await import("@/pages/CreateFindPage")).CreateFindPage }) },
      { path: "finds/:findId", lazy: async () => ({ Component: (await import("@/pages/FindDetailPage")).FindDetailPage }) },
      { path: "drops", lazy: async () => ({ Component: (await import("@/pages/CampusDropsPage")).CampusDropsPage }) },
      { path: "drops/:dropId", lazy: async () => ({ Component: (await import("@/pages/DropDetailPage")).DropDetailPage }) },
      { path: "drops/:dropId/basket", lazy: async () => ({ Component: (await import("@/pages/BasketPage")).BasketPage }) },
      { path: "activity", lazy: async () => ({ Component: (await import("@/pages/ActivityPage")).ActivityPage }) },
      { path: "orders", lazy: async () => ({ Component: (await import("@/pages/OrdersPage")).OrdersPage }) },
      { path: "restaurants", lazy: async () => ({ Component: (await import("@/pages/RestaurantsPage")).RestaurantsPage }) },
      { path: "restaurants/:restaurantId", lazy: async () => ({ Component: (await import("@/pages/RestaurantMenuPage")).RestaurantMenuPage }) },
      { path: "swiggy", lazy: async () => ({ Component: (await import("@/pages/SwiggyPage")).SwiggyPage }) },
      { path: "profile", lazy: async () => ({ Component: (await import("@/pages/ProfilePage")).ProfilePage }) },
      {
        path: "operator",
        lazy: async () => {
          const { OperatorDashboardPage } = await import("@/pages/OperatorDashboardPage");
          return { Component: () => <OperatorRoute><OperatorDashboardPage /></OperatorRoute> };
        },
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
