import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StyleSetup } from "./components/profile/StyleSetup";
import { useProfile } from "./hooks/useProfile";
import { Navbar } from "./components/layout/Navbar";
import { ErrorBoundary } from "./components/ui/ErrorBoundary";
import { SwipePage } from "./pages/SwipePage";
import { BrowsePage } from "./pages/BrowsePage";
import { ForYouPage } from "./pages/ForYouPage";
import { BrandsPage } from "./pages/BrandsPage";
import { SavedPage } from "./pages/SavedPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      // Show stale data while revalidating in the background
      staleTime: 30_000,
    },
  },
});

/** First visit: choose a section before anything is ranked. */
function FirstVisit() {
  const { data: profile } = useProfile();
  return profile && !profile.shop_for ? <StyleSetup profile={profile} /> : null;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Navbar />
        <FirstVisit />
        <ErrorBoundary>
          <Routes>
            <Route path="/" element={<Navigate to="/swipe" replace />} />
            <Route path="/swipe" element={<ErrorBoundary><SwipePage /></ErrorBoundary>} />
            <Route path="/browse" element={<ErrorBoundary><BrowsePage /></ErrorBoundary>} />
            <Route path="/for-you" element={<ErrorBoundary><ForYouPage /></ErrorBoundary>} />
            <Route path="/brands" element={<ErrorBoundary><BrandsPage /></ErrorBoundary>} />
            <Route path="/saved" element={<ErrorBoundary><SavedPage /></ErrorBoundary>} />
          </Routes>
        </ErrorBoundary>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
