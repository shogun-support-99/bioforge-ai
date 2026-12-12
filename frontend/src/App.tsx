import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { StudioShell } from "@/components/StudioShell";
import { LandingPage } from "@/pages/LandingPage";
import { HitToLeadPage } from "@/pages/HitToLeadPage";
import { DiseaseTriagePage } from "@/pages/DiseaseTriagePage";
import { MutationDockingPage } from "@/pages/MutationDockingPage";
import { DrugSafetyPage } from "@/pages/DrugSafetyPage";
import { LabBenchProvider } from "@/context/LabBenchContext";

export default function App() {
  return (
    <LabBenchProvider>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/studio" element={<StudioShell />}>
          <Route index element={<Navigate to="/studio/hit-to-lead" replace />} />
          <Route path="hit-to-lead" element={<HitToLeadPage />} />
          <Route path="disease-triage" element={<DiseaseTriagePage />} />
          <Route path="mutation-docking" element={<MutationDockingPage />} />
          <Route path="drug-safety" element={<DrugSafetyPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
    </LabBenchProvider>
  );
}
