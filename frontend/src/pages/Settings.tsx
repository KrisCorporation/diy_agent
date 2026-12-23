import { useEffect, useState } from "react";
import {
  Settings,
  Server,
  Cloud,
  CheckCircle,
  XCircle,
  Loader2,
  RefreshCw,
  Save,
  Eye,
  EyeOff,
} from "lucide-react";
import {
  api,
  type ModelsResponse,
  type Settings as SettingsType,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export function SettingsPage() {
  const [modelsData, setModelsData] = useState<ModelsResponse | null>(null);
  const [settings, setSettings] = useState<SettingsType | null>(null);
  const [health, setHealth] = useState<{
    status: string;
    provider: string;
    ollama: string;
    mistral_configured: boolean;
  } | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [showApiKey, setShowApiKey] = useState(false);

  // Form state
  const [formProvider, setFormProvider] = useState("ollama");
  const [formOllamaModel, setFormOllamaModel] = useState("");
  const [formOllamaEmbed, setFormOllamaEmbed] = useState("");
  const [formMistralModel, setFormMistralModel] = useState("");
  const [formMistralEmbed, setFormMistralEmbed] = useState("");
  const [formMistralKey, setFormMistralKey] = useState("");

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [models, settingsData, healthData] = await Promise.all([
        api.models.list(),
        api.settings.get(),
        api.health(),
      ]);
      setModelsData(models);
      setSettings(settingsData);
      setHealth(healthData);

      // Initialize form
      setFormProvider(settingsData.llm_provider);
      setFormOllamaModel(settingsData.ollama_model);
      setFormOllamaEmbed(settingsData.ollama_embed_model);
      setFormMistralModel(settingsData.mistral_model);
      setFormMistralEmbed(settingsData.mistral_embed_model);
      setFormMistralKey("");
    } catch (error) {
      console.error("Failed to load settings:", error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSave = async () => {
    setIsSaving(true);
    setSaveMessage(null);
    try {
      const update: Record<string, string> = {
        llm_provider: formProvider,
        ollama_model: formOllamaModel,
        ollama_embed_model: formOllamaEmbed,
        mistral_model: formMistralModel,
        mistral_embed_model: formMistralEmbed,
      };
      if (formMistralKey) {
        update.mistral_api_key = formMistralKey;
      }

      await api.settings.update(update);
      setSaveMessage("Settings saved successfully!");
      setFormMistralKey("");
      // Reload data
      await loadData();
    } catch (error) {
      setSaveMessage(
        `Error: ${error instanceof Error ? error.message : "Unknown error"}`
      );
    } finally {
      setIsSaving(false);
      setTimeout(() => setSaveMessage(null), 5000);
    }
  };

  if (isLoading) {
    return (
      <div className="h-full flex items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin" />
      </div>
    );
  }

  const ollamaProvider = modelsData?.providers.find((p) => p.name === "ollama");
  const mistralProvider = modelsData?.providers.find((p) => p.name === "mistral");

  return (
    <div className="p-6 h-full overflow-auto">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <Settings className="h-6 w-6" />
              Settings
            </h1>
            <p className="text-muted-foreground">
              Configure your LLM providers and models
            </p>
          </div>
          <Button variant="outline" onClick={loadData} className="gap-2">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
        </div>

        {/* Save message */}
        {saveMessage && (
          <div
            className={`mb-4 p-3 rounded-md ${
              saveMessage.startsWith("Error")
                ? "bg-destructive/10 text-destructive"
                : "bg-green-500/10 text-green-600"
            }`}
          >
            {saveMessage}
          </div>
        )}

        {/* Health Status */}
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-lg">System Status</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-4">
              <div className="flex items-center gap-2">
                {health?.status === "healthy" ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <XCircle className="h-5 w-5 text-destructive" />
                )}
                <span>API: {health?.status || "unknown"}</span>
              </div>
              <div className="flex items-center gap-2">
                {health?.ollama === "connected" ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <XCircle className="h-5 w-5 text-destructive" />
                )}
                <span>Ollama: {health?.ollama || "unknown"}</span>
              </div>
              <div className="flex items-center gap-2">
                {health?.mistral_configured ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <XCircle className="h-5 w-5 text-muted-foreground" />
                )}
                <span>
                  Mistral: {health?.mistral_configured ? "configured" : "not configured"}
                </span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Active Provider */}
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-lg">Active Provider</CardTitle>
            <CardDescription>
              Default provider used for new conversations
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Select value={formProvider} onValueChange={setFormProvider}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ollama">
                  <span className="flex items-center gap-2">
                    <Server className="h-4 w-4" />
                    Ollama (Local)
                  </span>
                </SelectItem>
                <SelectItem
                  value="mistral"
                  disabled={!settings?.mistral_configured && !formMistralKey}
                >
                  <span className="flex items-center gap-2">
                    <Cloud className="h-4 w-4" />
                    Mistral API
                    {!settings?.mistral_configured && !formMistralKey && (
                      <Badge variant="secondary" className="ml-2">
                        Needs API Key
                      </Badge>
                    )}
                  </span>
                </SelectItem>
              </SelectContent>
            </Select>
          </CardContent>
        </Card>

        {/* Ollama Configuration */}
        <Card className="mb-6">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Server className="h-5 w-5" />
                <CardTitle className="text-lg">Ollama (Local)</CardTitle>
              </div>
              {ollamaProvider?.configured ? (
                <Badge className="bg-green-500">Connected</Badge>
              ) : (
                <Badge variant="secondary">Disconnected</Badge>
              )}
            </div>
            <CardDescription>
              {ollamaProvider?.models.length || 0} models available
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label>Chat Model</Label>
                <Select value={formOllamaModel} onValueChange={setFormOllamaModel}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select model" />
                  </SelectTrigger>
                  <SelectContent>
                    {ollamaProvider?.models.map((model) => (
                      <SelectItem key={model.name} value={model.name}>
                        {model.name}
                        {model.size && (
                          <span className="text-muted-foreground ml-2">
                            ({(model.size / 1e9).toFixed(1)} GB)
                          </span>
                        )}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Embedding Model</Label>
                <Select value={formOllamaEmbed} onValueChange={setFormOllamaEmbed}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select model" />
                  </SelectTrigger>
                  <SelectContent>
                    {ollamaProvider?.models
                      .filter(
                        (m) =>
                          m.name.includes("embed") ||
                          m.name.includes("nomic") ||
                          m.name.includes("embedding")
                      )
                      .map((model) => (
                        <SelectItem key={model.name} value={model.name}>
                          {model.name}
                        </SelectItem>
                      ))}
                    <SelectItem value="nomic-embed-text">nomic-embed-text</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Mistral Configuration */}
        <Card className="mb-6">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Cloud className="h-5 w-5" />
                <CardTitle className="text-lg">Mistral API</CardTitle>
              </div>
              {settings?.mistral_configured ? (
                <Badge className="bg-green-500">Configured</Badge>
              ) : (
                <Badge variant="secondary">Not Configured</Badge>
              )}
            </div>
            <CardDescription>Cloud-based Mistral models</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label>API Key</Label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Input
                    type={showApiKey ? "text" : "password"}
                    value={formMistralKey}
                    onChange={(e) => setFormMistralKey(e.target.value)}
                    placeholder={
                      settings?.mistral_configured
                        ? "•••••••••••••••• (configured)"
                        : "Enter your Mistral API key"
                    }
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="absolute right-0 top-0"
                    onClick={() => setShowApiKey(!showApiKey)}
                  >
                    {showApiKey ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </Button>
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                Leave empty to keep existing key. Get one at{" "}
                <a
                  href="https://console.mistral.ai"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline"
                >
                  console.mistral.ai
                </a>
              </p>
            </div>

            <Separator />

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label>Chat Model</Label>
                <Select value={formMistralModel} onValueChange={setFormMistralModel}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select model" />
                  </SelectTrigger>
                  <SelectContent>
                    {mistralProvider?.models.map((model) => (
                      <SelectItem key={model.name} value={model.name}>
                        <div>
                          <p>{model.name}</p>
                          {model.description && (
                            <p className="text-xs text-muted-foreground">
                              {model.description}
                            </p>
                          )}
                        </div>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Embedding Model</Label>
                <Select value={formMistralEmbed} onValueChange={setFormMistralEmbed}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select model" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="mistral-embed">mistral-embed</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Save Button */}
        <div className="flex justify-end">
          <Button onClick={handleSave} disabled={isSaving} className="gap-2">
            {isSaving ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Save Settings
          </Button>
        </div>
      </div>
    </div>
  );
}
