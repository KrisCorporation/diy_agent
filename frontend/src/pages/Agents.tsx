import { useEffect, useState } from "react";
import { Bot, Plus, Pencil, Trash2, Save, X, Copy, FolderOpen, Wrench } from "lucide-react";
import { api, type Agent, type AgentCreate, type Tool } from "@/lib/api";
import { FolderBrowser } from "@/components/folder-browser";
import { ToolsField } from "@/components/agents/tools-field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Slider } from "@/components/ui/slider";

const emptyAgent: AgentCreate = {
  name: "",
  description: "",
  system_prompt: "",
  provider: "ollama",
  model: "",
  temperature: null, // null = the model's own
  tools: null, // null = every tool (default for a new agent)
  workspace: "",
};

export function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [editingAgent, setEditingAgent] = useState<Agent | null>(null);
  const [formData, setFormData] = useState<AgentCreate>(emptyAgent);
  const [browseDialogOpen, setBrowseDialogOpen] = useState(false);
  const [availableTools, setAvailableTools] = useState<Tool[]>([]);

  useEffect(() => {
    loadAgents();
    api.tools.list().then((d) => setAvailableTools(d.tools)).catch(console.error);
  }, []);

  const loadAgents = async () => {
    try {
      const data = await api.agents.list();
      setAgents(data);
    } catch (error) {
      console.error("Failed to load agents:", error);
    }
  };

  const openCreateDialog = () => {
    setEditingAgent(null);
    setFormData(emptyAgent);
    setIsDialogOpen(true);
  };

  const openEditDialog = (agent: Agent) => {
    setEditingAgent(agent);
    setFormData({
      name: agent.name,
      description: agent.description,
      system_prompt: agent.system_prompt,
      provider: agent.provider,
      model: agent.model,
      temperature: agent.temperature,
      tools: agent.tools,
      workspace: agent.workspace,
    });
    setIsDialogOpen(true);
  };

  const handleDuplicate = async (id: number) => {
    try {
      await api.agents.duplicate(id);
      loadAgents();
    } catch (error) {
      console.error("Failed to duplicate agent:", error);
    }
  };

  const handleSubmit = async () => {
    try {
      if (editingAgent) {
        await api.agents.update(editingAgent.id, formData);
      } else {
        await api.agents.create(formData);
      }
      setIsDialogOpen(false);
      loadAgents();
    } catch (error) {
      console.error("Failed to save agent:", error);
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Are you sure you want to delete this agent?")) return;
    try {
      await api.agents.delete(id);
      loadAgents();
    } catch (error) {
      console.error("Failed to delete agent:", error);
    }
  };

  return (
    <div className="p-6 h-full overflow-auto">
      <div className="max-w-4xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold">Agents</h1>
            <p className="text-muted-foreground">
              Manage your AI agents and their configurations
            </p>
          </div>
          <Dialog open={isDialogOpen} onOpenChange={setIsDialogOpen}>
            <DialogTrigger asChild>
              <Button onClick={openCreateDialog} className="gap-2">
                <Plus className="h-4 w-4" />
                New Agent
              </Button>
            </DialogTrigger>
            <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
              <DialogHeader>
                <DialogTitle>
                  {editingAgent ? "Edit Agent" : "Create Agent"}
                </DialogTitle>
              </DialogHeader>
              <div className="space-y-4 py-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <label className="text-sm font-medium">Name</label>
                    <Input
                      value={formData.name}
                      onChange={(e) =>
                        setFormData({ ...formData, name: e.target.value })
                      }
                      placeholder="My Agent"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm font-medium">Provider</label>
                    <Select
                      value={formData.provider}
                      onValueChange={(value) =>
                        setFormData({ ...formData, provider: value })
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="ollama">Ollama (Local)</SelectItem>
                        <SelectItem value="mistral">Mistral API</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium">Description</label>
                  <Input
                    value={formData.description}
                    onChange={(e) =>
                      setFormData({ ...formData, description: e.target.value })
                    }
                    placeholder="What does this agent do?"
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium">Model</label>
                  <Input
                    value={formData.model}
                    onChange={(e) =>
                      setFormData({ ...formData, model: e.target.value })
                    }
                    placeholder="llama3.2 or mistral-small-latest"
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium">System Prompt</label>
                  <Textarea
                    value={formData.system_prompt}
                    onChange={(e) =>
                      setFormData({ ...formData, system_prompt: e.target.value })
                    }
                    placeholder="You are a helpful assistant..."
                    className="min-h-[120px]"
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium flex items-center gap-1.5">
                    <FolderOpen className="h-4 w-4" />
                    Workspace (dossier de travail)
                  </label>
                  <div className="flex gap-2">
                    <Input
                      value={formData.workspace}
                      onChange={(e) =>
                        setFormData({ ...formData, workspace: e.target.value })
                      }
                      placeholder="/home/user/projects/mon-projet (vide = config globale)"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      onClick={() => setBrowseDialogOpen(true)}
                      title="Parcourir les dossiers"
                    >
                      <FolderOpen className="h-4 w-4" />
                    </Button>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Les tools bash/fichiers de cet agent seront restreints à ce dossier.
                  </p>
                </div>

                <ToolsField
                  value={formData.tools ?? null}
                  onChange={(tools) => setFormData({ ...formData, tools })}
                  availableTools={availableTools}
                />

                <div className="space-y-2">
                  <label className="text-sm font-medium">
                    Temperature: {formData.temperature ?? "celle du modèle"}
                  </label>
                  <label className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={formData.temperature == null}
                      onCheckedChange={(checked) =>
                        setFormData({
                          ...formData,
                          temperature: checked ? null : 0.7,
                        })
                      }
                    />
                    Utiliser celle du modèle
                  </label>
                  <Slider
                    disabled={formData.temperature == null}
                    value={[formData.temperature ?? 0.7]}
                    onValueChange={([value]) =>
                      setFormData({ ...formData, temperature: value })
                    }
                    min={0}
                    max={1}
                    step={0.1}
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  variant="outline"
                  onClick={() => setIsDialogOpen(false)}
                >
                  <X className="h-4 w-4 mr-2" />
                  Cancel
                </Button>
                <Button onClick={handleSubmit}>
                  <Save className="h-4 w-4 mr-2" />
                  {editingAgent ? "Save Changes" : "Create Agent"}
                </Button>
              </div>
            </DialogContent>
          </Dialog>
        </div>

        {agents.length === 0 ? (
          <Card className="p-12 text-center">
            <Bot className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
            <h3 className="text-lg font-medium mb-2">No agents yet</h3>
            <p className="text-muted-foreground mb-4">
              Create your first agent to get started
            </p>
            <Button onClick={openCreateDialog}>Create Agent</Button>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {agents.map((agent) => (
              <Card key={agent.id}>
                <CardHeader className="flex flex-row items-start justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <Bot className="h-5 w-5" />
                      {agent.name}
                    </CardTitle>
                    <p className="text-sm text-muted-foreground mt-1">
                      {agent.description || "No description"}
                    </p>
                  </div>
                  <div className="flex gap-1">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleDuplicate(agent.id)}
                      title="Dupliquer cet agent"
                    >
                      <Copy className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => openEditDialog(agent)}
                    >
                      <Pencil className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleDelete(agent.id)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-wrap gap-2">
                    <Badge variant="secondary">{agent.provider}</Badge>
                    <Badge variant="outline">{agent.model || "default"}</Badge>
                    <Badge variant="outline">
                      temp: {agent.temperature ?? "modèle"}
                    </Badge>
                    {agent.workspace && (
                      <Badge variant="outline" className="gap-1 max-w-full">
                        <FolderOpen className="h-3 w-3 shrink-0" />
                        <span className="truncate">{agent.workspace}</span>
                      </Badge>
                    )}
                    <Badge variant="outline" className="gap-1">
                      <Wrench className="h-3 w-3" />
                      {agent.tools === null
                        ? "tous les outils"
                        : agent.tools.length === 0
                          ? "aucun outil"
                          : `${agent.tools.length} outil${agent.tools.length > 1 ? "s" : ""}`}
                    </Badge>
                  </div>
                  {agent.system_prompt && (
                    <p className="text-sm text-muted-foreground mt-3 line-clamp-2">
                      {agent.system_prompt}
                    </p>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Folder browser dialog */}
      <Dialog open={browseDialogOpen} onOpenChange={setBrowseDialogOpen}>
        <DialogContent className="w-[calc(100vw-2rem)] max-w-lg">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FolderOpen className="h-5 w-5" />
              Choisir le workspace
            </DialogTitle>
          </DialogHeader>
          <FolderBrowser
            onSelect={(path) => {
              setFormData({ ...formData, workspace: path });
              setBrowseDialogOpen(false);
            }}
          />
        </DialogContent>
      </Dialog>
    </div>
  );
}
