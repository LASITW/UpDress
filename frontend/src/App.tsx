import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navbar } from "./components/layout/Navbar";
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
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Navbar />
        <Routes>
          <Route path="/" element={<Navigate to="/swipe" replace />} />
          <Route path="/swipe" element={<SwipePage />} />
          <Route path="/browse" element={<BrowsePage />} />
          <Route path="/for-you" element={<ForYouPage />} />
          <Route path="/brands" element={<BrandsPage />} />
          <Route path="/saved" element={<SavedPage />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
