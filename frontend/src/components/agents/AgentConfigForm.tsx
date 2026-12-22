"use client";

import { useState, useCallback } from "react";
import { Loader2 } from "lucide-react";
import type { AgentConfig } from "@/lib/types";
import type { Stage } from "@/lib/stages";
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
  stages: Stage[];
  onSave: (data: Partial<AgentConfig>) => void;
  onCancel: () => void;
}

export function AgentConfigForm({
  agent,
  stages,
  onSave,
  onCancel,
}: AgentConfigFormProps) {
  const [name, setName] = useState(agent?.name || "");
  const [role, setRole] = useState(agent?.role || "");
  const [perspective, setPerspective] = useState(agent?.perspective || "");
  const [systemPrompt, setSystemPrompt] = useState(agent?.system_prompt || "");
  const [stage, setStage] = useState(agent?.stage ?? 1);
  const [isCritic, setIsCritic] = useState(agent?.round === 2);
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
          stage,
          round: isCritic ? 2 : 1,
        });
      } finally {
        setSaving(false);
      }
    },
    [name, role, perspective, systemPrompt, stage, isCritic, onSave]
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
        <Label htmlFor="agent-stage">Stage</Label>
        <select
          id="agent-stage"
          value={stage}
          onChange={(e) => setStage(Number(e.target.value))}
          className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          {stages.map(({ num, name }) => (
            <option key={num} value={num}>
              {num}. {name}
            </option>
          ))}
        </select>
      </div>

      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={isCritic}
          onChange={(e) => setIsCritic(e.target.checked)}
          className="mt-0.5 size-4 accent-primary"
        />
        <span>
          Critic
          <span className="block text-muted-foreground">
            Runs after the stage&apos;s other agents and reads their work.
          </span>
        </span>
      </label>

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
