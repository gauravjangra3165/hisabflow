"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

const ENV_TEMPLATE = `# backend/.env
APP_NAME=HisabFlow API
APP_ENV=development
LOG_LEVEL=INFO
DATABASE_URL=postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/hisabflow
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# frontend/.env.local
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`;

export function EnvSnippetCard() {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(ENV_TEMPLATE);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle>Environment Variable Template</CardTitle>
          <CardDescription>
            Reference configuration only — no real credentials are stored in code.
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={() => void handleCopy()}>
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-positive" aria-hidden="true" />
              Copied
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              Copy template
            </>
          )}
        </Button>
      </CardHeader>
      <CardContent>
        <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-navy-950 p-4 text-xs leading-relaxed text-slate-200">
          <code>{ENV_TEMPLATE}</code>
        </pre>
      </CardContent>
    </Card>
  );
}
