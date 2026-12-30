import { SystemStatusCard } from "@/components/health/system-status-card";
import { BusinessSettingsCard } from "@/components/settings/business-settings-card";
import { EnvSnippetCard } from "@/components/settings/env-snippet-card";
import { PasswordSettingsCard } from "@/components/settings/password-settings-card";
import { ProfileSettingsCard } from "@/components/settings/profile-settings-card";

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <ProfileSettingsCard />
      <BusinessSettingsCard />
      <PasswordSettingsCard />
      <SystemStatusCard />
      <EnvSnippetCard />
    </div>
  );
}
