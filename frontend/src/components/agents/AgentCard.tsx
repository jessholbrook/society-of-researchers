"use client";

import { useAccess } from "@/lib/access";
import { Pencil, Trash2 } from "lucide-react";
import type { AgentConfig } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface AgentCardProps {
  agent: AgentConfig;
  onToggle: (id: string) => void;
  onEdit: (agent: AgentConfig) => void;
  onDelete: (id: string) => void;
}

function Toggle({
  enabled,
  onClick,
  label,
}: {
  enabled: boolean;
  onClick: () => void;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      role="switch"
      aria-checked={enabled}
      aria-label={label}
      className={cn(
        "relative inline-flex h-5 w-9 items-center rounded-full transition-colors flex-shrink-0",
        enabled ? "bg-primary" : "bg-muted"
      )}
    >
      <span
        className={cn(
          "inline-block size-3.5 rounded-full bg-white shadow transition-transform",
          enabled ? "translate-x-4.5" : "translate-x-0.5"
        )}
      />
    </button>
  );
}

export function AgentCard({ agent, onToggle, onEdit, onDelete }: AgentCardProps) {
  const { canEdit } = useAccess();
  return (
    <Card className={cn("transition-opacity", !agent.enabled && "opacity-60")}>
      <CardContent className="space-y-3 py-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-0.5 flex-wrap">
              <h3 className="text-sm font-semibold truncate">{agent.name}</h3>
              {agent.round === 2 && (
                <Badge variant="secondary" className="text-[10px]">
                  Critic
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground truncate">{agent.role}</p>
          </div>
          {canEdit ? (
            <Toggle
              enabled={agent.enabled}
              onClick={() => onToggle(agent.id)}
              label={agent.enabled ? "Disable agent" : "Enable agent"}
            />
          ) : (
            !agent.enabled && <span className="text-xs text-muted-foreground">Off</span>
          )}
        </div>

        {agent.perspective && (
          <p className="text-xs text-muted-foreground line-clamp-2 italic">
            &quot;{agent.perspective}&quot;
          </p>
        )}

        {canEdit && <div className="flex items-center gap-1 pt-2 border-t">
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => onEdit(agent)}
          >
            <Pencil />
            Edit
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => onDelete(agent.id)}
            className="text-muted-foreground hover:text-destructive"
          >
            <Trash2 />
            Delete
          </Button>
        </div>}
      </CardContent>
    </Card>
  );
}
