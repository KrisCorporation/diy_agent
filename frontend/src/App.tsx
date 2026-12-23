import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { WorkspaceProvider } from "@/lib/workspace-context";
import { ChatPage } from "@/pages/Chat";
import { AgentsPage } from "@/pages/Agents";
import { ToolsPage } from "@/pages/Tools";
import { MemoryPage } from "@/pages/Memory";
import { SettingsPage } from "@/pages/Settings";

function App() {
  return (
    <BrowserRouter>
      <WorkspaceProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<ChatPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/tools" element={<ToolsPage />} />
            <Route path="/memory" element={<MemoryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </WorkspaceProvider>
    </BrowserRouter>
  );
}

export default App;
