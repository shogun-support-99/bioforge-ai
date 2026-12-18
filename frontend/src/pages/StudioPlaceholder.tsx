import { Construction } from "lucide-react";

export function StudioPlaceholder({ title, description }: { title: string; description: string }) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <div className="max-w-md text-center">
        <div className="mx-auto grid h-12 w-12 place-items-center rounded-xl border border-hairline bg-panel">
          <Construction className="h-5 w-5 text-accent-strong" />
        </div>
        <h1 className="mt-5 text-lg font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 text-xs leading-6 text-muted">{description}</p>
      </div>
    </div>
  );
}
