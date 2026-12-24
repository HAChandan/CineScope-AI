import { Navigate, Route, Routes } from "react-router";

import { useApplyTheme } from "@/hooks/useTheme";
import { ChatPage } from "@/pages/ChatPage";

export function App() {
  useApplyTheme();
  return (
    <Routes>
      <Route path="/" element={<ChatPage />} />
      <Route path="/t/:threadId" element={<ChatPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
