import { useEffect, useState } from "react";
import { Wrench, Play, Loader2, CheckCircle, XCircle } from "lucide-react";
import { api, type Tool } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";

export function ToolsPage() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [selectedTool, setSelectedTool] = useState<Tool | null>(null);
  const [args, setArgs] = useState<Record<string, string>>({});
  const [result, setResult] = useState<unknown>(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadTools();
  }, []);

  const loadTools = async () => {
    try {
      const data = await api.tools.list();
      setTools(data.tools);
    } catch (error) {
      console.error("Failed to load tools:", error);
    }
  };

  const executeTool = async () => {
    if (!selectedTool) return;
    const confirmed =
      selectedTool.requires_approval &&
      confirm(`Exécuter « ${selectedTool.name} » avec ces arguments ?`);
    if (selectedTool.requires_approval && !confirmed) return;

    setIsExecuting(true);
    setError(null);
    setResult(null);

    try {
      // Parse args - try JSON parse for each value
      const parsedArgs: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(args)) {
        try {
          parsedArgs[key] = JSON.parse(value);
        } catch {
          parsedArgs[key] = value;
        }
      }

      const response = await api.tools.execute(selectedTool.name, parsedArgs, confirmed);
      if (response.success) {
        setResult(response.result);
      } else {
        setError(response.error || "Execution failed");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setIsExecuting(false);
    }
  };

  const selectTool = (tool: Tool) => {
    setSelectedTool(tool);
    setArgs({});
    setResult(null);
    setError(null);
  };

  // Extract properties from JSON schema
  const getSchemaProperties = (tool: Tool): Record<string, { type: string; description?: string }> => {
    if (!tool.schema) return {};
    const schema = tool.schema as Record<string, unknown>;
    const properties = schema.properties as Record<string, { type: string; description?: string }> | undefined;
    return properties || {};
  };

  return (
    <div className="flex h-full">
      {/* Tools list */}
      <div className="w-80 border-r bg-muted/20 flex flex-col min-h-0 overflow-hidden">
        <div className="p-4 border-b shrink-0">
          <h2 className="font-semibold flex items-center gap-2">
            <Wrench className="h-5 w-5" />
            Available Tools
          </h2>
          <p className="text-sm text-muted-foreground">{tools.length} tools</p>
        </div>
        <ScrollArea className="flex-1 min-h-0">
          <div className="p-2 space-y-1">
            {tools.map((tool) => (
              <div
                key={tool.name}
                className={`p-3 rounded-md cursor-pointer hover:bg-muted ${
                  selectedTool?.name === tool.name ? "bg-muted" : ""
                }`}
                onClick={() => selectTool(tool)}
              >
                <div className="flex items-center justify-between">
                  <span className="font-medium text-sm">{tool.name}</span>
                  <Badge variant={tool.source === "mcp" ? "default" : "secondary"}>
                    {tool.source}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                  {tool.description}
                </p>
              </div>
            ))}
          </div>
        </ScrollArea>
      </div>

      {/* Tool detail / tester */}
      <div className="flex-1 p-6 overflow-auto">
        {selectedTool ? (
          <div className="max-w-2xl mx-auto space-y-6">
            <div>
              <h1 className="text-2xl font-bold flex items-center gap-2">
                <Wrench className="h-6 w-6" />
                {selectedTool.name}
              </h1>
              <p className="text-muted-foreground mt-2">{selectedTool.description}</p>
              <Badge className="mt-2" variant={selectedTool.source === "mcp" ? "default" : "secondary"}>
                {selectedTool.source}
              </Badge>
            </div>

            {/* Arguments */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">Arguments</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                {Object.keys(getSchemaProperties(selectedTool)).length > 0 ? (
                  Object.entries(getSchemaProperties(selectedTool)).map(([key, prop]) => (
                    <div key={key} className="space-y-2">
                      <label className="text-sm font-medium">
                        {key}
                        <span className="text-muted-foreground ml-2">({prop.type})</span>
                      </label>
                      {prop.description && (
                        <p className="text-xs text-muted-foreground">{prop.description}</p>
                      )}
                      <Input
                        value={args[key] || ""}
                        onChange={(e) =>
                          setArgs({ ...args, [key]: e.target.value })
                        }
                        placeholder={`Enter ${key}...`}
                      />
                    </div>
                  ))
                ) : (
                  <div className="space-y-2">
                    <label className="text-sm font-medium">Arguments (JSON)</label>
                    <Input
                      value={args._raw || ""}
                      onChange={(e) => setArgs({ _raw: e.target.value })}
                      placeholder='{"key": "value"}'
                    />
                  </div>
                )}

                <Button
                  onClick={executeTool}
                  disabled={isExecuting}
                  className="w-full gap-2"
                >
                  {isExecuting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4" />
                  )}
                  Execute Tool
                </Button>
              </CardContent>
            </Card>

            {/* Result */}
            {(result !== null || error) && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg flex items-center gap-2">
                    {error ? (
                      <>
                        <XCircle className="h-5 w-5 text-destructive" />
                        Error
                      </>
                    ) : (
                      <>
                        <CheckCircle className="h-5 w-5 text-green-500" />
                        Result
                      </>
                    )}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <pre
                    className={`p-4 rounded-md text-sm overflow-auto ${
                      error
                        ? "bg-destructive/10 text-destructive"
                        : "bg-muted"
                    }`}
                  >
                    {error || JSON.stringify(result, null, 2)}
                  </pre>
                </CardContent>
              </Card>
            )}
          </div>
        ) : (
          <div className="h-full flex items-center justify-center text-muted-foreground">
            <div className="text-center">
              <Wrench className="h-12 w-12 mx-auto mb-4 opacity-50" />
              <p>Select a tool to view details and test it</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
