import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StyleSetup } from "./components/profile/StyleSetup";
import { useProfile } from "./hooks/useProfile";
import { Footer } from "./components/layout/Footer";
import { Navbar } from "./components/layout/Navbar";
import { ErrorBoundary } from "./components/ui/ErrorBoundary";
import { SwipePage } from "./pages/SwipePage";
import { BrowsePage } from "./pages/BrowsePage";
import { ForYouPage } from "./pages/ForYouPage";
import { BrandsPage } from "./pages/BrandsPage";
import { SavedPage } from "./pages/SavedPage";
import { SubmitBrandPage } from "./pages/SubmitBrandPage";
import { ReportPage } from "./pages/ReportPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 3,   // the API can take a few seconds to start after a quiet spell
      refetchOnWindowFocus: false,
      // Show stale data while revalidating in the background
      staleTime: 30_000,
    },
  },
});

/** First visit: choose a section before anything is ranked. */
function FirstVisit() {
  const { data: profile } = useProfile();
  // Brands following a link to a form aren't here to shop
  const { pathname } = useLocation();
  return profile && !profile.shop_for && !["/submit-brand", "/report"].includes(pathname) ? <StyleSetup profile={profile} /> : null;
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
            <Route path="/submit-brand" element={<ErrorBoundary><SubmitBrandPage /></ErrorBoundary>} />
            <Route path="/report" element={<ErrorBoundary><ReportPage /></ErrorBoundary>} />
            <Route path="/saved" element={<ErrorBoundary><SavedPage /></ErrorBoundary>} />
          </Routes>
        </ErrorBoundary>
        <Footer />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
