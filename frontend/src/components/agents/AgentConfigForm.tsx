"use client";

import { useState, useCallback } from "react";
import { Loader2 } from "lucide-react";
import type { AgentConfig } from "@/lib/types";
import { STAGE_NAMES } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface AgentConfigFormProps {
  agent: AgentConfig | null;
  onSave: (data: Partial<AgentConfig>) => void;
  onCancel: () => void;
}

export function AgentConfigForm({
  agent,
  onSave,
  onCancel,
}: AgentConfigFormProps) {
  const [name, setName] = useState(agent?.name || "");
  const [role, setRole] = useState(agent?.role || "");
  const [perspective, setPerspective] = useState(agent?.perspective || "");
  const [systemPrompt, setSystemPrompt] = useState(agent?.system_prompt || "");
  const [temperature, setTemperature] = useState(agent?.temperature ?? 0.7);
  const [stage, setStage] = useState(agent?.stage ?? 1);
  const [saving, setSaving] = useState(false);

  const isEditing = Boolean(agent && agent.id);

  const handleSubmit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (!name.trim() || !role.trim()) return;
      setSaving(true);
      try {
        await onSave({
          name: name.trim(),
          role: role.trim(),
          perspective: perspective.trim(),
          system_prompt: systemPrompt.trim(),
          temperature,
          stage,
        });
      } finally {
        setSaving(false);
      }
    },
    [name, role, perspective, systemPrompt, temperature, stage, onSave]
  );

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <DialogHeader>
        <DialogTitle>{isEditing ? "Edit Agent" : "Create Agent"}</DialogTitle>
        <DialogDescription>
          Configure the persona and prompt for this research agent.
        </DialogDescription>
      </DialogHeader>

      <div className="space-y-2">
        <Label htmlFor="agent-name">Name</Label>
        <Input
          id="agent-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g., Economic Analyst"
          required
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="agent-role">Role</Label>
        <Input
          id="agent-role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          placeholder="e.g., Analyzes economic impacts and trade-offs"
          required
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="agent-perspective">Perspective</Label>
        <Input
          id="agent-perspective"
          value={perspective}
          onChange={(e) => setPerspective(e.target.value)}
          placeholder="e.g., Market-driven, cost-benefit focused"
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="agent-prompt">System Prompt</Label>
        <Textarea
          id="agent-prompt"
          value={systemPrompt}
          onChange={(e) => setSystemPrompt(e.target.value)}
          placeholder="Instructions for the agent's behavior and output format…"
          rows={8}
          className="font-mono leading-relaxed"
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="agent-temp" className="flex items-baseline gap-1.5">
          Temperature:
          <span className="font-normal text-primary">{temperature.toFixed(1)}</span>
        </Label>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted-foreground">0.0</span>
          <input
            id="agent-temp"
            type="range"
            min="0"
            max="1"
            step="0.1"
            value={temperature}
            onChange={(e) => setTemperature(parseFloat(e.target.value))}
            className="flex-1 h-2 bg-muted rounded-full appearance-none cursor-pointer accent-primary"
          />
          <span className="text-xs text-muted-foreground">1.0</span>
        </div>
        <p className="text-xs text-muted-foreground">
          Lower = more focused, higher = more creative
        </p>
      </div>

      <div className="space-y-2">
        <Label htmlFor="agent-stage">Stage</Label>
        <select
          id="agent-stage"
          value={stage}
          onChange={(e) => setStage(Number(e.target.value))}
          className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          {[1, 2, 3, 4, 5, 6].map((s) => (
            <option key={s} value={s}>
              Stage {s}: {STAGE_NAMES[s]}
            </option>
          ))}
        </select>
      </div>

      <DialogFooter>
        <Button
          type="button"
          variant="ghost"
          size="lg"
          onClick={onCancel}
        >
          Cancel
        </Button>
        <Button
          type="submit"
          size="lg"
          disabled={saving || !name.trim() || !role.trim()}
        >
          {saving && <Loader2 className="animate-spin" />}
          {saving ? "Saving…" : isEditing ? "Update Agent" : "Create Agent"}
        </Button>
      </DialogFooter>
    </form>
  );
}
