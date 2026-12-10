import { AIExplainerPanel } from "../components/AIExplainerDrawer";

interface Props {
  selectedFacilityId: string;
}

export function AIBriefPage({ selectedFacilityId }: Props) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">AI Decision Intelligence</h1>
        <p className="text-sm text-slate">
          Read-only Gemini explanations grounded strictly in deterministic calculations, with automatic deterministic fallback.
        </p>
      </div>
      <AIExplainerPanel module="executive_brief" facilityId={selectedFacilityId} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <AIExplainerPanel module="stockouts" facilityId={selectedFacilityId} />
        <AIExplainerPanel module="redistribution" facilityId={selectedFacilityId} />
      </div>
    </div>
  );
}
